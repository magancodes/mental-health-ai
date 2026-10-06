"""Deterministic adaptive routing for the live clinical interview.

The model may phrase a selected question, but it never chooses clinical
content. Every clinical decision here resolves to an approved question ID from
``questions.BY_ID`` or to a non-question conversational move (STAY/CLOSE).
"""

from __future__ import annotations

import time
import logging
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

from karma.questions import (
    BY_ID,
    CORE_REQUIRED,
    GATES,
    important_opened,
    opened_pathway_gates,
    optional_opened,
    safety_required_now,
)

if TYPE_CHECKING:
    from karma.session import Session


SPINE_ORDER = ("OPEN", "M03", "F07", "D18")
MAX_OPTIONAL_FOLLOWUPS = 2
GATE_PRIORITY = (
    "D18", "VR01", "B17", "P01", "B22", "SR10",
    "D09", "D04", "D03", "B01", "MX01",
    "D01", "D02", "M00",
)
LOGGER = logging.getLogger("karma.routing")


@dataclass(frozen=True)
class RoutingDecision:
    question_id: str | None
    reason_code: str
    priority: str
    pathway: str | None = None
    candidates: tuple[str, ...] = ()
    unresolved: tuple[str, ...] = ()
    should_close: bool = False

    @property
    def question_text(self) -> str | None:
        question = BY_ID.get(self.question_id or "")
        return question.text if question else None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["question_text"] = self.question_text
        return data


def _empty(session: Session, qid: str) -> bool:
    answer = session.answers.get(qid)
    return not answer or answer.get("value") in (None, "", "unknown")


def _first_unresolved(session: Session, ids: list[str] | tuple[str, ...]) -> str | None:
    return next((qid for qid in ids if qid in BY_ID and _empty(session, qid)), None)


def _pathway_for(question_id: str, answers: dict) -> str | None:
    for gate in opened_pathway_gates(answers):
        if question_id in GATES.get(gate, ()):
            return gate
    return None


def _urgent_safety(session: Session, urgent_safety: bool) -> bool:
    return urgent_safety or bool(session.safety_flags) or any(
        qid != "D18" for qid in safety_required_now(session.answers, session.safety_flags)
    )


def choose_next_question(
    session: Session,
    *,
    needs_stay: bool = False,
    urgent_safety: bool = False,
    newly_opened: tuple[str, ...] | list[str] = (),
) -> RoutingDecision:
    """Choose the next approved clinical question, or STAY/CLOSE.

    A newly opened pathway may take one immediate high-value discriminator
    before routine duration/function questions. This is what makes a statement
    such as "three hours of sleep and not tired" branch clinically instead of
    continuing a rigid TIME -> IMPACT sequence.
    """
    required = session.required_ids()
    unresolved = tuple(qid for qid in required if _empty(session, qid))

    if _urgent_safety(session, urgent_safety):
        safety = ["D18"] if _empty(session, "D18") else []
        safety += [
            qid
            for qid in safety_required_now(session.answers, session.safety_flags)
            if _empty(session, qid) and qid not in safety
        ]
        qid = _first_unresolved(session, safety)
        if qid:
            return RoutingDecision(
                qid,
                "safety_unresolved",
                "safety",
                _pathway_for(qid, session.answers),
                tuple(safety),
                unresolved,
            )

    # Preserve one humane follow-on after the presenting problem unless a
    # safety signal has already taken control.
    if needs_stay:
        return RoutingDecision(
            None,
            "stay_with_presenting_problem",
            "opening",
            candidates=(),
            unresolved=unresolved,
        )

    # A pathway opened by this response gets one immediate discriminator.
    new_candidates: list[str] = []
    gate_rank = {gate: i for i, gate in enumerate(GATE_PRIORITY)}
    ordered_new = sorted(newly_opened, key=lambda gate: gate_rank.get(gate, len(gate_rank)))
    for gate in ordered_new:
        if gate not in opened_pathway_gates(session.answers):
            continue
        allowed = set(GATES.get(gate, ()))
        new_candidates.extend(
            qid for qid in important_opened(session.answers)
            if qid in allowed and qid not in new_candidates and _empty(session, qid)
        )
    qid = _first_unresolved(session, new_candidates)
    if qid:
        return RoutingDecision(
            qid,
            "new_pathway_discriminator",
            "important_pathway",
            _pathway_for(qid, session.answers),
            tuple(new_candidates),
            unresolved,
        )

    core_candidates = [qid for qid in SPINE_ORDER if qid in CORE_REQUIRED and _empty(session, qid)]
    qid = _first_unresolved(session, core_candidates)
    if qid:
        return RoutingDecision(
            qid,
            "core_unresolved",
            "core",
            candidates=tuple(core_candidates),
            unresolved=unresolved,
        )

    pathway_candidates = [qid for qid in important_opened(session.answers) if _empty(session, qid)]
    qid = _first_unresolved(session, pathway_candidates)
    if qid:
        return RoutingDecision(
            qid,
            "active_pathway_unresolved",
            "important_pathway",
            _pathway_for(qid, session.answers),
            tuple(pathway_candidates),
            unresolved,
        )

    optional_asked = sum(
        1 for row in session.routing_log if row.get("reason_code") == "optional_pathway_followup"
    )
    if optional_asked < MAX_OPTIONAL_FOLLOWUPS:
        asked = {row.get("question_id") for row in session.routing_log}
        optional = [qid for qid in optional_opened(session.answers) if _empty(session, qid) and qid not in asked]
        qid = optional[0] if optional else None
        if qid:
            return RoutingDecision(
                qid,
                "optional_pathway_followup",
                "optional",
                _pathway_for(qid, session.answers),
                tuple(optional),
                unresolved,
            )

    return RoutingDecision(
        None,
        "assessment_sufficient",
        "close",
        candidates=(),
        unresolved=unresolved,
        should_close=True,
    )


def record_routing_decision(session: Session, decision: RoutingDecision) -> dict[str, Any]:
    """Append a compact, clinician-auditable routing event to the session."""
    row = {
        "ts": time.time(),
        "after_user_turn": sum(1 for turn in session.turns if turn.role == "user"),
        **decision.to_dict(),
    }
    session.routing_log.append(row)
    session.last_question_id = decision.question_id
    LOGGER.info(
        "routing_decision session=%s question_id=%s reason=%s priority=%s pathway=%s candidates=%s",
        session.id,
        decision.question_id,
        decision.reason_code,
        decision.priority,
        decision.pathway,
        list(decision.candidates),
    )
    return row
