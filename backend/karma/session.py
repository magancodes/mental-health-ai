from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from karma.questions import BY_ID, CORE_REQUIRED, QUESTIONS, opened_pathways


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
    language_code: str = "hi-IN"
    assigned_to: str | None = None  # clinician user id
    # Demographics the patient app collects before the call. All optional — the
    # console falls back to the session id so an anonymous intake still renders.
    patient_name: str | None = None
    patient_age: int | None = None
    patient_sex: str | None = None
    appointment: str | None = None


    def unanswered(self, ids: list[str] | None = None) -> list[str]:
        want = ids or [q.id for q in QUESTIONS]
        out = []
        for qid in want:
            a = self.answers.get(qid)
            if not a or a.get("value") in (None, "", "unknown"):
                out.append(qid)
        return out

    def core_gaps(self) -> list[str]:
        """The spine, plus whatever pathways the patient's own answers opened.

        Safety pathway items are capped to the ones that actually change
        management — a pre-consult should not run a full 13-item risk battery
        down the phone, it should surface the risk and hand over.
        """
        gaps = self.unanswered(CORE_REQUIRED)

        opened = opened_pathways(self.answers)
        if opened:
            priority = [q for q in opened if BY_ID.get(q) and BY_ID[q].safety][:4]
            rest = [q for q in opened if q not in priority][:6]
            for qid in priority + rest:
                a = self.answers.get(qid)
                if (not a or a.get("value") in (None, "", "unknown")) and qid not in gaps:
                    gaps.append(qid)
        return gaps

    def coverage_pct(self) -> float:
        need = [g for g in self.core_gaps() if g in CORE_REQUIRED]
        filled = len(CORE_REQUIRED) - len(need)
        return round(100.0 * filled / max(len(CORE_REQUIRED), 1), 1)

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
            "complete": self.complete,
            "coverage_pct": self.coverage_pct(),
            "gaps": self.core_gaps(),
        }


SESSIONS: dict[str, Session] = {}


def get_or_create(session_id: str | None) -> Session:
    if session_id and session_id in SESSIONS:
        return SESSIONS[session_id]
    s = Session()
    SESSIONS[s.id] = s
    return s
