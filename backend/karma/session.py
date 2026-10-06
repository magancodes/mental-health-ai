from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from karma.questions import QUESTIONS, required_now, safety_gate_open, safety_required_now


@dataclass
class Turn:
    role: str
    text: str
    ts: float = field(default_factory=time.time)
    source: str = "text"


@dataclass
class Session:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: float = field(default_factory=time.time)
    turns: list[Turn] = field(default_factory=list)
    answers: dict[str, Any] = field(default_factory=dict)
    safety_flags: list[str] = field(default_factory=list)
    pathway: list[str] = field(default_factory=list)
    complete: bool = False
    doctor_packet: dict[str, Any] | None = None
    language_code: str = "en-IN"
    assigned_to: str | None = None  # clinician user id
    assigned_name: str | None = None
    patient_user_id: str | None = None
    # Demographics the patient app collects before the call. All optional — the
    # console falls back to the session id so an anonymous intake still renders.
    patient_name: str | None = None
    patient_age: int | None = None
    patient_sex: str | None = None
    appointment: str | None = None
    note: str = ""
    prior_notes: list[dict[str, Any]] = field(default_factory=list)
    prior_memory: dict[str, Any] = field(default_factory=dict)
    current_qid: str | None = None


    def unanswered(self, ids: list[str] | None = None) -> list[str]:
        want = ids or [q.id for q in QUESTIONS]
        out = []
        for qid in want:
            a = self.answers.get(qid)
            if not a or a.get("value") in (None, "", "unknown"):
                out.append(qid)
        return out

    def required_ids(self) -> list[str]:
        out = required_now(self.answers)
        out.extend(
            qid
            for qid in safety_required_now(self.answers, self.safety_flags)
            if qid not in out
        )
        return out

    def core_gaps(self) -> list[str]:
        """Unanswered core and sufficient-resolution active-pathway items."""
        return self.unanswered(self.required_ids())

    def safety_open(self) -> bool:
        return safety_gate_open(self.answers, self.safety_flags)

    def coverage_pct(self) -> float:
        need = self.required_ids()
        filled = len(need) - len(self.unanswered(need))
        return round(100.0 * filled / max(len(need), 1), 1)

    def to_patient(self) -> dict[str, Any]:
        """Public payload for the call UI — no clinician packet / raw bank."""
        last_assistant = next((t.text for t in reversed(self.turns) if t.role == "assistant"), "")
        return {
            "id": self.id,
            "complete": self.complete,
            "coverage_pct": self.coverage_pct(),
            "safety_flags": self.safety_flags,
            "last_assistant": last_assistant,
            "turn_count": len(self.turns),
            "answered_count": len(self.answers),
            "language_code": self.language_code,
            "assigned_to": self.assigned_to,
            "assigned_name": self.assigned_name,
            "note": self.note,
        }

    def to_public(self) -> dict[str, Any]:
        # Kept for internal/debug; patient UI uses to_patient()
        return {
            "id": self.id,
            "created_at": self.created_at,
            "turns": [asdict(t) for t in self.turns],
            "answers": self.answers,
            "safety_flags": self.safety_flags,
            "pathway": self.pathway,
            "routing_log": self.routing_log,
            "last_question_id": self.last_question_id,
            "complete": self.complete,
            "coverage_pct": self.coverage_pct(),
            "gaps": self.core_gaps(),
        }


SESSIONS: dict[str, Session] = {}


def get_or_create(session_id: str | None) -> Session:
    """Reuse the client's session id. Never mint a new id for an existing one.

    Railway restarts wipe SESSIONS. If we ignored the posted id, every turn
    became a blank intake — same bank question, 0% coverage.
    """
    sid = (session_id or "").strip()
    if sid:
        live = SESSIONS.get(sid)
        if live:
            return live
        try:
            from karma.notes import resolve_session

            found = resolve_session(sid)
            if found:
                return found
        except Exception:
            pass
        s = Session(id=sid)
        SESSIONS[s.id] = s
        return s
    s = Session()
    SESSIONS[s.id] = s
    return s
