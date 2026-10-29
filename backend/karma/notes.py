"""Dated notes, per-patient memory, and intake rows.

Supabase Postgres is the store when DATABASE_URL is set (intakes /
patient_memory / sign_offs). The local JSON file is only used when no
database is configured.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from karma.mood_mvp_questions import (
    BIPOLAR_ORDER,
    MVP_QUESTIONS,
    is_answered,
    mvp_required_ids,
    mvp_route,
    mvp_safety_route,
    next_mvp_question,
    opens_bipolar_block,
    opens_safety_block,
)
from karma.session import Session

# Patient-facing module map (home bento + intake). Order matches interview route.
_PATIENT_MODULES: list[dict[str, Any]] = [
    {
        "id": "start",
        "title": "Getting started",
        "blurb": (
            "We’d like to understand how you’ve been feeling and how long these "
            "changes have been happening."
        ),
        "demy": (
            "We’d like to understand how you’ve been feeling and how long these "
            "changes have been happening."
        ),
        "points": 15,
        "size": "wide",
        "qids": ["M00", "M03"],
    },
    {
        "id": "mood_thoughts",
        "title": "Mood and thoughts",
        "blurb": (
            "These questions help us understand how your mood has affected your "
            "enjoyment, thoughts and concentration."
        ),
        "demy": (
            "These questions help us understand how your mood has affected your "
            "enjoyment, thoughts and concentration."
        ),
        "points": 25,
        "size": "square",
        "qids": ["D01", "D02", "D14", "D12"],
    },
    {
        "id": "physical",
        "title": "Physical wellbeing",
        "blurb": (
            "How you feel can affect your sleep, appetite, energy and movement. "
            "We’ll ask about changes you’ve noticed."
        ),
        "demy": (
            "How you feel can affect your sleep, appetite, energy and movement. "
            "We’ll ask about changes you’ve noticed."
        ),
        "points": 25,
        "size": "square",
        "qids": ["D03", "D04", "D10", "D11", "D16", "D17"],
    },
    {
        "id": "safety",
        "title": "Safety and support",
        "blurb": (
            "We ask these questions to understand how safe you feel and what "
            "support you may need right now."
        ),
        "demy": (
            "We ask these questions to understand how safe you feel and what "
            "support you may need right now."
        ),
        "points": 35,
        "size": "wide",
        "qids": [
            "D18",
            "SR02",
            "SR03",
            "SR04",
            "SR05",
            "SR06",
            "SR07",
            "SR08",
            "SR10",
            "SR11",
            "SR12",
            "SR13",
        ],
    },
    {
        "id": "daily",
        "title": "Daily life",
        "blurb": (
            "Understanding when these changes happened together and how they "
            "affected your routine helps us see their impact on your life."
        ),
        "demy": (
            "Understanding when these changes happened together and how they "
            "affected your routine helps us see their impact on your life."
        ),
        "points": 15,
        "size": "square",
        "qids": ["D19", "D20", "F07"],
    },
    {
        "id": "past",
        "title": "Past changes",
        "blurb": (
            "Looking back at periods when you felt different from usual helps us "
            "understand your experiences over time."
        ),
        "demy": (
            "Looking back at periods when you felt different from usual helps us "
            "understand your experiences over time."
        ),
        "points": 20,
        "size": "square",
        "qids": ["B01", "B03", "B04"],
    },
    {
        "id": "energy",
        "title": "Mood and energy",
        "blurb": (
            "We’ll explore changes in your mood, sleep, energy and thoughts to "
            "understand what that same period was like for you."
        ),
        "demy": (
            "We’ll explore changes in your mood, sleep, energy and thoughts to "
            "understand what that same period was like for you."
        ),
        "points": 30,
        "size": "square",
        "qids": ["B05", "B16", "B06", "B02", "B07", "B12", "B08", "B09", "B11"],
    },
    {
        "id": "behaviour",
        "title": "Behaviour and experiences",
        "blurb": (
            "These questions help us understand how that period affected your "
            "choices, experiences and the things that matter to you."
        ),
        "demy": (
            "These questions help us understand how that period affected your "
            "choices, experiences and the things that matter to you."
        ),
        "points": 25,
        "size": "square",
        "qids": ["B13", "B20", "B21", "B22"],
    },
    {
        "id": "health",
        "title": "Health background",
        "blurb": (
            "Medicines, alcohol, other substances and physical health can affect "
            "how you feel. These questions help us understand what else may be "
            "contributing."
        ),
        "demy": (
            "Medicines, alcohol, other substances and physical health can affect "
            "how you feel. These questions help us understand what else may be "
            "contributing."
        ),
        "points": 20,
        "size": "wide",
        "qids": ["SUB01", "MED01", "MEDC01"],
    },
]


def module_spec_for_qid(qid: str | None) -> dict[str, Any] | None:
    """Return the patient-facing module that owns this question id."""
    key = (qid or "").strip()
    if not key:
        return None
    for spec in _PATIENT_MODULES:
        if key in spec["qids"]:
            return spec
    return None


def module_intro_text(qid: str | None) -> str:
    """Patient-facing explanation shown when a module starts."""
    spec = module_spec_for_qid(qid)
    if not spec:
        return ""
    return str(spec.get("demy") or spec.get("blurb") or "").strip()


def is_module_start_qid(
    qid: str | None,
    answers: dict[str, Any],
    *,
    last_module_id: str | None = None,
) -> bool:
    """True when presenting ``qid`` enters a patient module not yet introduced."""
    key = (qid or "").strip()
    spec = module_spec_for_qid(key)
    if not spec or not key:
        return False
    mid = str(spec.get("id") or "")
    if mid and last_module_id and mid == last_module_id:
        return False
    # First on-module question that is still open (prior module items answered).
    for item in spec["qids"]:
        if item == key:
            return True
        if not is_answered(answers, item):
            # An earlier module item is still pending — not a fresh module start.
            return False
    return False


def _patient_answer_display(payload: dict[str, Any] | None) -> str:
    if not isinstance(payload, dict):
        return ""
    raw = str(payload.get("raw") or "").strip()
    if raw:
        return raw[:400]
    evidence = str(payload.get("evidence") or "").strip()
    if evidence:
        return evidence[:400]
    value = payload.get("value")
    if value in _EMPTY:
        return ""
    return str(value)


def _patient_question_display(qid: str, payload: dict[str, Any] | None) -> str:
    from karma.mood_mvp_questions import patient_facing_text

    if isinstance(payload, dict):
        asked = str(payload.get("asked") or "").strip()
        if asked and not asked.lower().startswith("skipped"):
            return asked[:400]
    try:
        return patient_facing_text(qid) or _label(qid)
    except Exception:
        return _label(qid)


def _why_module_added(spec: dict[str, Any], gates: list[dict[str, Any]]) -> str:
    """Patient-facing reason this module is on their path."""
    mid = str(spec.get("id") or "")
    demy = str(spec.get("demy") or spec.get("blurb") or "").strip()
    gate_by_id = {str(g.get("id") or ""): g for g in gates}
    if mid == "safety" and "safety" in gate_by_id:
        return str(gate_by_id["safety"].get("why") or demy)
    if mid in {"energy", "behaviour", "past"} and "bipolar" in gate_by_id:
        # Past starts with B01 (always); energy/behaviour follow the bipolar gate.
        if mid in {"energy", "behaviour"}:
            return str(gate_by_id["bipolar"].get("why") or demy)
    return demy


def _module_items(session: Session, on_route: list[str]) -> list[dict[str, Any]]:
    """Answered Q&A rows for patient review inside a module."""
    items: list[dict[str, Any]] = []
    for qid in on_route:
        payload = session.answers.get(qid) if isinstance(session.answers.get(qid), dict) else None
        if not _answered(session, qid):
            # Keep interrupt placeholders visible when the patient spoke.
            if not (
                isinstance(payload, dict)
                and (
                    payload.get("safety_interrupt")
                    or str(payload.get("source") or "") == "safety_interrupt_trigger"
                )
                and str(payload.get("raw") or "").strip()
            ):
                continue
        items.append(
            {
                "question_id": qid,
                "label": _label(qid),
                "question": _patient_question_display(qid, payload),
                "answer": _patient_answer_display(payload) or "—",
                "value": None if not payload else payload.get("value"),
            }
        )
    return items


def _module_rows(session: Session) -> tuple[list[dict[str, Any]], int, int, str | None]:
    """Build patient module cards from the live MVP route."""
    required = _required(session)
    required_set = set(required)
    answered = {qid for qid in required_set if _answered(session, qid)}
    current = None if session.complete else next_mvp_question(session.answers)
    route = list(mvp_route(session.answers))
    order = {qid: i for i, qid in enumerate(route)}
    cur_i = order[current] if current in order else (len(route) if session.complete else 0)
    gates = open_gates(session)

    def reached(qid: str) -> bool:
        if qid in answered:
            return True
        if qid not in order:
            return False
        return order[qid] <= cur_i

    # These stay hidden until the interview reaches them (gates / late blocks).
    appear_when_reached = {"safety", "daily", "past", "energy", "behaviour", "health"}

    modules: list[dict[str, Any]] = []
    points_earned = 0
    points_total = 0

    for spec in _PATIENT_MODULES:
        qids = list(spec["qids"])
        on_route = [q for q in qids if q in required_set]
        if not on_route:
            continue
        if spec["id"] in appear_when_reached and not any(reached(q) for q in on_route):
            continue
        done_n = sum(1 for q in on_route if q in answered)
        total_n = len(on_route)
        complete = done_n >= total_n and total_n > 0
        is_current = bool(current and current in qids)
        locked = (not is_current) and done_n == 0 and not complete and (
            min(order.get(q, 999) for q in on_route) > cur_i
        )
        if complete:
            status = "done"
        elif locked:
            status = "locked"
        elif is_current or done_n > 0:
            status = "active" if is_current else "progress"
        else:
            status = "ready"
        pts = int(spec["points"])
        points_total += pts
        earned = pts if complete else int(round(pts * (done_n / total_n))) if total_n else 0
        points_earned += earned
        items = _module_items(session, on_route)
        # Navigable once the patient has entered the module (answered or current).
        navigable = status != "locked" and (done_n > 0 or is_current or complete or status == "progress")
        modules.append(
            {
                "id": spec["id"],
                "title": spec["title"],
                "blurb": spec["blurb"],
                "demy": spec["demy"],
                "why_added": _why_module_added(spec, gates),
                "points": pts,
                "points_earned": earned,
                "size": spec["size"],
                "status": status,
                "done": done_n,
                "total": total_n,
                "current": is_current,
                "navigable": navigable,
                "items": items,
            }
        )

    return modules, points_earned, points_total, current

STORE = Path(__file__).resolve().parent.parent / "data" / "notes.json"


def _use_file_store() -> bool:
    """Local JSON only when no Postgres URI is configured."""
    from karma.config import get_settings

    s = get_settings()
    return not bool(s.database_url or s.database_pooler_url)

SHORT = {
    "OPEN": "What's going on",
    "M00": "Mood right now",
    "M01": "Mood vs usual",
    "M03": "How long",
    "D01": "Low mood",
    "D02": "Interest",
    "D04": "Sleep",
    "D18": "Safety",
    "SR02": "Active ideation",
    "SR03": "Plan",
    "SR04": "Intent",
    "SR05": "Means",
    "SR06": "Preparatory steps",
    "SR07": "Recent attempt",
    "SR08": "Past attempt",
    "SR10": "Command voices",
    "SR11": "Substances today",
    "SR12": "Support now",
    "SR13": "Keep self safe",
    "B01": "High energy spells",
    "F07": "Daily life",
}

_EMPTY = (None, "", "unknown")

# MVP gate-style ids used for progress summaries.
_MVP_GATE_IDS = {"B01", "D18", "SR03", "SR04", "SR13", "SUB01", "MED01", "MEDC01", "F07"}


def _label(qid: str) -> str:
    if qid in SHORT:
        return SHORT[qid]
    spec = MVP_QUESTIONS.get(qid)
    if spec:
        return spec.feature.replace("_", " ")
    return qid


def _answered(session: Session, qid: str) -> bool:
    a = session.answers.get(qid)
    return bool(a) and a.get("value") not in _EMPTY


def _required(session: Session) -> list[str]:
    """Mood MVP route only — not the legacy questions.py spine."""
    return mvp_required_ids(session.answers)


def _compact_answers(session: Session) -> dict[str, Any]:
    """Persist structured answers with clinician-audit fields (evidence / raw)."""
    out: dict[str, Any] = {}
    for qid, a in session.answers.items():
        if not isinstance(a, dict):
            continue
        val = a.get("value")
        if val in _EMPTY:
            continue
        row: dict[str, Any] = {"value": val}
        if a.get("confidence") is not None:
            row["confidence"] = a.get("confidence")
        if a.get("feature"):
            row["feature"] = a.get("feature")
        if a.get("asked"):
            row["asked"] = str(a.get("asked"))[:400]
        if a.get("evidence"):
            row["evidence"] = str(a.get("evidence"))[:400]
        if a.get("raw"):
            row["raw"] = str(a.get("raw"))[:400]
        if a.get("source"):
            row["source"] = a.get("source")
        out[qid] = row
    return out


def _recent_utterances(session: Session, n: int = 4) -> list[str]:
    texts = [t.text.strip() for t in session.turns if t.role == "user" and (t.text or "").strip()]
    return [t[:240] for t in texts[-n:]]


def _answer_token(session: Session, qid: str) -> str | None:
    a = session.answers.get(qid)
    if not isinstance(a, dict):
        return None
    val = a.get("value")
    if val in _EMPTY:
        return None
    return str(val).strip().upper()


def open_gates(session: Session) -> list[dict[str, Any]]:
    """Gates that spliced extra questions onto the live Mood MVP route.

    The patient app uses this to tell Demy how many questions just increased.
    """
    answers = session.answers
    gates: list[dict[str, Any]] = []
    safety_ids = list(mvp_safety_route(answers, force=bool(session.safety_only)))
    if not safety_ids and opens_safety_block(_answer_token(session, "D18")):
        safety_ids = list(mvp_safety_route(answers))
    if safety_ids:
        gates.append(
            {
                "id": "safety",
                "label": "Safety check",
                "why": (
                    "Your last answer opened a safety gate, so we can make sure you are safe."
                ),
                "question_ids": safety_ids,
                "questions_added": len(safety_ids),
            }
        )
    if opens_bipolar_block(_answer_token(session, "B01")):
        bipolar_ids = list(BIPOLAR_ORDER)
        gates.append(
            {
                "id": "bipolar",
                "label": "High-energy history",
                "why": (
                    "Your answer about unusually high energy opened a new gate."
                ),
                "question_ids": bipolar_ids,
                "questions_added": len(bipolar_ids),
            }
        )
    return gates


def _gate_lists(session: Session) -> tuple[list[str], list[str]]:
    covered: list[str] = []
    left: list[str] = []
    for qid in _required(session):
        if _answered(session, qid):
            covered.append(qid)
        else:
            left.append(qid)
    return covered, left


def progress_payload(session: Session) -> dict[str, Any]:
    covered: list[dict[str, str]] = []
    left: list[dict[str, str]] = []
    required = _required(session)
    for qid in required:
        row = {"id": qid, "label": _label(qid)}
        a = session.answers.get(qid)
        if a and a.get("value") not in _EMPTY:
            covered.append({**row, "value": str(a.get("value"))[:80]})
        else:
            left.append(row)
    extra = [
        qid
        for qid, a in session.answers.items()
        if qid not in required and a.get("value") not in _EMPTY
    ]
    for qid in extra[:6]:
        covered.append({"id": qid, "label": _label(qid), "value": str(session.answers[qid].get("value"))[:80]})
    modules, points_earned, points_total, current_qid = _module_rows(session)
    active_module = next((m["id"] for m in modules if m.get("current")), None)
    if not active_module and modules and not session.complete:
        active_module = next((m["id"] for m in modules if m["status"] != "done"), modules[0]["id"])
    return {
        "covered": covered,
        "left": left,
        "gates_covered": [r for r in covered if r["id"] in _MVP_GATE_IDS],
        "gates_left": [r for r in left if r["id"] in _MVP_GATE_IDS],
        "answered_count": len([r for r in covered if r["id"] in set(required)]),
        "remaining_count": len(left),
        "coverage_pct": session.coverage_pct(),
        "complete": session.complete,
        "note": session.note or "",
        "session_id": session.id,
        "modules": modules,
        "points_earned": points_earned,
        "points_total": points_total,
        "current_qid": current_qid,
        "active_module": active_module,
        "route_ids": required,
        "route_count": len(required),
        "open_gates": open_gates(session),
    }


def build_note(session: Session) -> str:
    bits: list[str] = []
    if session.safety_flags:
        bits.append("Safety: " + ", ".join(session.safety_flags))
    # Prefer a short MVP summary spine for the note line.
    for qid in ("M00", "M03", "D01", "D02", "B01", "F07", "D18"):
        a = session.answers.get(qid)
        if not a or a.get("value") in _EMPTY:
            continue
        bits.append(f"{_label(qid)}: {a.get('value')}")
    if not bits:
        said = next((t.text for t in session.turns if t.role == "user"), "")
        if said:
            return f"Patient started talking: {said[:220]}"
        return "Intake opened; nothing useful captured yet."
    left = [qid for qid in _required(session) if not _answered(session, qid)]
    if left:
        bits.append("Still open: " + ", ".join(_label(q) for q in left[:4]))
    return "; ".join(bits)[:480]


_VALUE_PLAIN = {
    "PRESENT": "yes",
    "ABSENT": "no",
    "UNSURE": "not sure",
    "YES": "yes",
    "NO": "no",
    "CLEAR_BUT_MANAGEABLE": "noticeable but manageable",
    "MAJOR_DISRUPTION": "like a major disruption",
    "NONE_OR_MINIMAL": "minimal",
    "MAJOR": "like a major disruption",
    "MINIMAL": "barely getting in the way",
    "low": "low",
    "ok": "okay",
    "high": "high",
}

_JOURNAL_SPINE = (
    "M00",
    "M03",
    "D01",
    "D02",
    "D03",
    "D04",
    "D10",
    "D12",
    "D14",
    "D16",
    "D17",
    "D18",
    "F07",
    "B01",
    "B02",
    "SUB01",
    "MED01",
)


def _plain_value(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        days = int(raw)
        if days >= 60:
            return f"about {days // 30} months"
        if days >= 14:
            weeks = days // 7
            return f"about {weeks} week{'s' if weeks != 1 else ''}"
        return f"about {days} day{'s' if days != 1 else ''}"
    text = str(raw).strip()
    upper = text.upper().replace(" ", "_")
    if upper in _VALUE_PLAIN:
        return _VALUE_PLAIN[upper]
    if text in _VALUE_PLAIN:
        return _VALUE_PLAIN[text]
    return text.replace("_", " ").strip().lower()


def _yes(fact: dict[str, str] | None) -> bool:
    return bool(fact) and str(fact.get("value") or "").strip().lower() in {"yes", "present"}


def _no(fact: dict[str, str] | None) -> bool:
    return bool(fact) and str(fact.get("value") or "").strip().lower() in {"no", "absent"}


def _join_natural(parts: list[str]) -> str:
    """Join with commas and a final 'and' — grammatically clean for 1–3 items."""
    clean = [p for p in parts if p]
    if not clean:
        return ""
    if len(clean) == 1:
        return clean[0]
    if len(clean) == 2:
        return f"{clean[0]} and {clean[1]}"
    return ", ".join(clean[:-1]) + f", and {clean[-1]}"


# Bare "I" must not match the I in "It's" / "I'd" handled separately.
_FIRST_PERSON_RE = re.compile(
    r"(?i)\b(?:I'm|I've|I'd|I'll|me|my|myself|mine)\b|(?<![A-Za-z])I(?![A-Za-z'])"
)


def _to_second_person(text: str) -> str:
    """Rewrite a short patient utterance into second person for summary prose."""
    t = (text or "").strip()
    if not t:
        return ""
    swaps = [
        (r"(?i)\bmyself\b", "yourself"),
        (r"(?i)\bI'm\b", "you're"),
        (r"(?i)\bI am\b", "you are"),
        (r"(?i)\bI've\b", "you've"),
        (r"(?i)\bI have\b", "you have"),
        (r"(?i)\bI'd\b", "you'd"),
        (r"(?i)\bI'll\b", "you'll"),
        (r"(?<![A-Za-z])I(?![A-Za-z'])", "you"),
        (r"(?i)\bme\b", "you"),
        (r"(?i)\bmy\b", "your"),
        (r"(?i)\bmine\b", "yours"),
    ]
    for pat, rep in swaps:
        t = re.sub(pat, rep, t)
    t = re.sub(r"\s+", " ", t).strip().rstrip(" .,;:")
    return t


def _has_first_person(text: str) -> bool:
    return bool(_FIRST_PERSON_RE.search(text or ""))


def _opening_learned_sentence(concern: str, duration: str | None) -> list[str]:
    """
    Build second-person opening line(s). Never paste raw first-person quotes.
    Duration is always its own sentence so it cannot glue onto garbled text.
    """
    out: list[str] = []
    raw = (concern or "").strip()
    if not raw:
        out.append(
            "From this intake, we learned about how your mood and day-to-day functioning have been lately."
        )
    else:
        converted = _to_second_person(raw)
        # Keep only the first clause/sentence to avoid dumping a long monologue.
        first = re.split(r"[.!?]", converted)[0].strip()
        if len(first) > 140:
            first = first[:137].rstrip() + "…"
        clause = (first[:1].lower() + first[1:]) if first else ""
        if not clause:
            out.append(
                "From this intake, we learned about how your mood has been lately."
            )
        elif re.search(r"\byou\b|\byour\b", clause, re.I) or len(clause.split()) >= 8:
            # Already a second-person clause after pronoun rewrite.
            out.append(f"From this intake, we learned that {clause}.")
        elif re.match(r"^(in|with|like|about)\b", clause, re.I):
            out.append(
                f"From this intake, we learned that you have been feeling {clause}."
            )
        else:
            out.append(
                f"From this intake, we learned that you have been dealing with {clause}."
            )
    if duration:
        out.append(f"These changes have been going on for {duration}.")
    return out


def _patient_provisional(session: Session) -> dict[str, str]:
    """
    Patient-safe provisional impression from the Mood MVP result.

    Returns short_label (for topic/cards) and impression_sentence (full clause).
    """
    from karma.mood_rules import _DIRECTION_LABELS, build_diagnosis_report

    key = (session.diagnosis or "").strip()
    report = session.diagnosis_report if isinstance(session.diagnosis_report, dict) else None
    if (not key or key == "None") and session.answers:
        try:
            report = report or build_diagnosis_report(session.answers)
            key = str((report or {}).get("primary") or (report or {}).get("engine_key") or "").strip()
        except Exception:
            key = ""

    if session.safety_disposition == "urgent_stop" or key == "Safety urgent":
        return {
            "key": "Safety urgent",
            "short_label": "Safety follow-up needed",
            "impression_sentence": (
                "Based on what you shared about safety, we believe urgent clinician "
                "follow-up is needed so you are not left to manage this alone."
            ),
        }
    if session.safety_triggered or key == "Safety triggered":
        return {
            "key": "Safety triggered",
            "short_label": "Safety review needed",
            "impression_sentence": (
                "Based on what you shared about safety, we believe your clinician should "
                "review this carefully at the start of your visit."
            ),
        }

    mapping = {
        "MDD": (
            "Depressive symptoms",
            "Based on what you shared, our provisional clinical impression is major depressive disorder.",
        ),
        "Bipolar I": (
            "Bipolar I screening",
            "Based on what you shared, our provisional clinical impression is bipolar I disorder.",
        ),
        "Bipolar I longitudinal": (
            "Bipolar history review",
            "Based on what you shared, our provisional clinical impression favours bipolar I disorder "
            "when your longer history is taken into account.",
        ),
        "Bipolar II": (
            "Bipolar II screening",
            "Based on what you shared, our provisional clinical impression is bipolar II disorder.",
        ),
        "Longitudinal review": (
            "Needs further review",
            "Based on what you shared, bipolar II disorder is not clearly established yet, and we "
            "believe further longitudinal review with your clinician is needed.",
        ),
        "Complete bipolar assessment": (
            "Bipolar assessment needed",
            "Based on what you shared, depressive symptoms are present, and we believe a fuller "
            "bipolar assessment is needed before any depressive diagnosis is finalised.",
        ),
        "Causality hold": (
            "Clinician review needed",
            "Based on what you shared, we believe your clinician should review possible medical "
            "or substance-related factors before settling on a mood diagnosis.",
        ),
        "Criteria not established": (
            "Criteria not met",
            "Based on what you shared, this screening did not meet criteria for a clear mood "
            "episode at this time.",
        ),
        "Evaluate mania": (
            "Mania assessment needed",
            "Based on what you shared, we believe your clinician should carefully assess for a "
            "manic episode.",
        ),
        "Incomplete assessment": (
            "Incomplete screening",
            "Based on this screening, we do not yet have enough information to suggest a clear "
            "mood diagnosis.",
        ),
        "None": (
            "No clear mood episode",
            "Based on what you shared, this screening did not point to an established mood episode.",
        ),
    }
    if key in mapping:
        short, sentence = mapping[key]
        return {"key": key, "short_label": short, "impression_sentence": sentence}

    # Unknown engine label — use the clinician direction wording gently.
    label = _DIRECTION_LABELS.get(key, key) if key else ""
    if label:
        return {
            "key": key,
            "short_label": "Mood screening",
            "impression_sentence": (
                f"Based on what you shared, our provisional clinical impression is: {label}."
            ),
        }
    return {
        "key": "",
        "short_label": "Mood check-in",
        "impression_sentence": (
            "Based on what you shared, we have prepared a screening summary for your clinician "
            "to review with you."
        ),
    }


def _journal_facts(session: Session) -> list[dict[str, str]]:
    facts: list[dict[str, str]] = []
    for qid in _JOURNAL_SPINE:
        a = session.answers.get(qid)
        if not a or a.get("value") in _EMPTY:
            continue
        evidence = str(a.get("evidence") or a.get("raw") or "").strip()[:160]
        value = _plain_value(a.get("value"))
        # For free-text entry (M00), prefer the patient's own words as the value.
        if qid == "M00" and evidence and (not value or value.lower() in {"yes", "no", "present", "absent"}):
            value = evidence[:120]
        row = {
            "id": qid,
            "label": _label(qid),
            "value": value,
        }
        if evidence and evidence.lower() != str(value).lower():
            row["patient_said"] = evidence
        facts.append(row)
    return facts


def build_patient_journal_fallback(session: Session) -> tuple[str, str]:
    """Deterministic patient-facing topic + summary with provisional impression."""
    facts = {f["id"]: f for f in _journal_facts(session)}
    provisional = _patient_provisional(session)
    topic = provisional["short_label"]

    sentences: list[str] = []
    m00 = facts.get("M00")
    dur = facts.get("M03")
    concern = ""
    if m00:
        concern = str(m00.get("patient_said") or m00.get("value") or "").strip()
    duration = (dur or {}).get("value") if dur else None
    duration_text = str(duration).strip() if duration else None
    sentences.extend(_opening_learned_sentence(concern, duration_text))

    bits: list[str] = []
    if _yes(facts.get("D01")):
        bits.append("low mood")
    if _yes(facts.get("D02")):
        bits.append("reduced interest in things you usually enjoy")
    if _yes(facts.get("D03")):
        bits.append("low energy")
    if bits:
        sentences.append(f"You also described {_join_natural(bits)}.")

    sleep = facts.get("D04")
    if _yes(sleep):
        said = str((sleep or {}).get("patient_said") or "").lower()
        if "more" in said:
            sentences.append("Your sleep has been heavier or longer than usual.")
        elif "less" in said:
            sentences.append("Your sleep has been shorter or more broken than usual.")
        else:
            sentences.append("Your sleep has changed from what is normal for you.")

    if _yes(facts.get("D10")):
        sentences.append("Your appetite has changed as well.")

    daily = facts.get("F07")
    if daily and daily.get("value"):
        sentences.append(f"Day to day, the impact has felt {daily['value']}.")

    if _yes(facts.get("B01")):
        sentences.append(
            "You also mentioned periods when your energy or mood felt unusually high."
        )

    safety = facts.get("D18")
    if _no(safety) and provisional["key"] not in {"Safety triggered", "Safety urgent"}:
        sentences.append("You said you have been feeling safe with yourself.")
    elif _yes(safety) and provisional["key"] not in {"Safety triggered", "Safety urgent"}:
        sentences.append(
            "You also shared safety concerns that your clinician should review carefully."
        )

    sentences.append(provisional["impression_sentence"])

    doctor = (session.assigned_name or "").strip()
    if doctor:
        sentences.append(
            f"This is a screening summary to help {doctor} prepare for your visit — "
            "it is not a final diagnosis."
        )
    else:
        sentences.append(
            "This is a screening summary to help your clinician prepare for your visit — "
            "it is not a final diagnosis."
        )
    return topic[:80], " ".join(sentences)[:900]


_JOURNAL_PROMPT = """You write the short journal card a patient sees on their home screen after a Karma mood pre-consult.

Return JSON only:
{{"topic":"...","summary":"..."}}

VOICE (critical):
- Write ONLY in second person about the patient: "you", "your"
- NEVER use first person: I, I'm, I've, I'd, me, my, myself, mine
- patient_said quotes are SOURCE MATERIAL only — paraphrase them into second person
- Do NOT paste patient quotes verbatim into the summary

topic:
- Prefer this short label when sensible: "{short_label}"
- Otherwise 2–5 plain words naming the check-in (no ALL-CAPS clinical tokens)

summary (4–7 short sentences, calm professional tone):
1. Open with what we learned, paraphrased in second person (e.g. "From this intake, we learned that you have been waking up already tired of the day.")
2. Put duration in its own sentence when present (e.g. "These changes have been going on for about 3 weeks.")
3. Mention sleep, energy, appetite, daily impact, or high-energy spells ONLY when present in Facts
4. Include this provisional impression sentence almost verbatim (light grammar polish only — do not change meaning):
   "{impression_sentence}"
5. Close by saying this is a screening summary to help their clinician prepare — not a final diagnosis
6. If safety is concerning: never describe methods or graphic detail

Hard rules:
- Use ONLY the Facts JSON plus the fixed provisional impression above
- Do not invent symptoms, timelines, people, or a different diagnosis
- Never write PRESENT, ABSENT, UNCERTAIN, CLEAR_BUT_MANAGEABLE, or ICD codes
- Do not suggest medication or treatment
- No questions at the end
- Correct grammar and natural professional English throughout

{clinician_line}

Provisional result key: {provisional_key}
Facts (JSON):
{facts}
"""


async def write_patient_journal(client: Any, session: Session) -> tuple[str, str]:
    """AI patient journal blurb; falls back to plain-English template."""
    topic, summary = build_patient_journal_fallback(session)
    facts = _journal_facts(session)
    provisional = _patient_provisional(session)
    if not facts and not provisional.get("impression_sentence"):
        session.patient_topic = topic
        session.patient_summary = summary
        return topic, summary
    doctor = (session.assigned_name or "").strip()
    clinician_line = (
        f'If you name the clinician, use exactly "{doctor}".'
        if doctor
        else "Refer to their clinician without inventing a name."
    )
    try:
        data = await client.chat_json(
            [
                {
                    "role": "system",
                    "content": (
                        "You write clear, professional patient-facing screening summaries for a "
                        "mental-health pre-consult app. JSON only. Everyday Indian English. "
                        "Always address the patient as you/your — never I/me/my. "
                        "Paraphrase patient quotes; never paste first-person speech. "
                        "State the given provisional clinical impression carefully; never invent "
                        "a different diagnosis."
                    ),
                },
                {
                    "role": "user",
                    "content": _JOURNAL_PROMPT.format(
                        facts=json.dumps(facts, ensure_ascii=False)[:2200],
                        clinician_line=clinician_line,
                        short_label=provisional.get("short_label") or "Mood check-in",
                        impression_sentence=provisional.get("impression_sentence") or "",
                        provisional_key=provisional.get("key") or "unknown",
                    ),
                },
            ],
            temperature=0.25,
            max_tokens=420,
        )
        if isinstance(data, dict):
            t = str(data.get("topic") or "").strip()
            s = str(data.get("summary") or "").strip()
            banned = ("PRESENT", "ABSENT", "UNCERTAIN", "CLEAR_BUT_MANAGEABLE")
            # Reject leaked first-person patient speech — keep the safe template instead.
            if s and _has_first_person(s):
                s = ""
            if t and not any(tok in t.upper() for tok in banned):
                topic = t[:80]
            if s and not any(tok in s.upper() for tok in banned):
                # Keep the fixed impression if the model dropped it.
                impress = provisional.get("impression_sentence") or ""
                if impress and impress.split(",")[0][:24].lower() not in s.lower():
                    s = f"{s.rstrip('. ')}. {impress}"
                summary = s[:900]
    except Exception as exc:  # noqa: BLE001
        print(f"write_patient_journal failed: {exc}")
    session.patient_topic = topic
    session.patient_summary = summary
    return topic, summary


_CDS_RATIONALE_SCHEMA = 2

_CDS_RATIONALE_PROMPT = """You are writing a clinician-facing rationale for a Mood MVP provisional screening result.

The diagnostic LABEL itself was produced by a deterministic rule engine — you must EXPLAIN that result, not invent a different one.

Return JSON only:
{{
  "headline": "Why <direction> — short, plain title (e.g. Why Major Depressive Disorder)",
  "lead": "1–2 sentence opening: what the engine concluded and the one-line why",
  "sections": [
    {{
      "title": "short section heading",
      "body": "2–4 clear sentences for that topic only"
    }}
  ],
  "key_factors": ["3–6 short decisive bullets"],
  "still_missing": ["0–6 concrete gaps that still block finalization"],
  "caveats": ["1–3 clinical caveats"]
}}

Section plan (use only what applies; omit empty topics):
1. Depressive episode — domains, core symptoms, duration, same-period, impairment
2. Patient reports — short paraphrases with brief quoted phrases when available
3. Bipolar / activation — gate open/closed; mania/hypomania met or not
4. Exclusions — substance / medication / medical
5. Safety — clear vs flagged (no graphic detail)
6. Completeness — only if route is incomplete or a hold/review label

Hard rules:
- Stay faithful to engine_result, primary, statuses, and criteria in the context
- Write in calm clinical English: short sentences, no packed parenthetical lists
- Prefer "seven of nine domains" over "7/9"; "about three weeks" over "~21 days"
- Do NOT invent symptoms, diagnoses, or ICD/DSM codes beyond the engine label
- Do NOT soften or upgrade the engine result
- No emojis; no marketing tone
- If safety signals exist, note them for clinician attention without graphic detail
- End caveats by reminding this is provisional screening, not a diagnosis
- For incomplete / hold / review results (Incomplete assessment, Complete bipolar assessment,
  Criteria not established, Causality hold, Longitudinal review, Evaluate mania, None,
  Safety triggered), still_missing MUST list the concrete gaps that block a primary mood label.
  Prefer the provided still_missing_hints and unresolved lists when present.
- Do NOT repeat still_missing content inside sections (no "What is still missing" /
  "What still blocks" section). Gaps belong only in the still_missing array.
- Deduplicate: one bullet per clinical gap (do not paraphrase the same F07 / MEDC01 / MDE gap twice).
- For finalized MDD / Bipolar I / Bipolar II, still_missing may be an empty list.

Context (JSON):
{context}
"""

# Engine primaries where a "What is still missing?" list is clinically useful.
_INCOMPLETE_RATIONALE_PRIMARIES = frozenset(
    {
        "Incomplete assessment",
        "Complete bipolar assessment",
        "Criteria not established",
        "Causality hold",
        "Longitudinal review",
        "Evaluate mania",
        "None",
        "Safety triggered",
    }
)


_STILL_MISSING_TOPIC_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"\bsub01\b|substance\s+(causality|contribution|contributor|screen|use)",
            re.I,
        ),
        "excl_substance",
    ),
    (
        re.compile(
            r"\bmed01\b|medication\s+(causality|contribution|contributor|screen)",
            re.I,
        ),
        "excl_medication",
    ),
    (
        re.compile(
            r"\bmedc01\b|medical\s*/?\s*neurolog|medical\s+(causality|contribution|contributor|screen)",
            re.I,
        ),
        "excl_medical",
    ),
    (re.compile(r"major exclusions|exclusions (answered|not cleared)", re.I), "excl_generic"),
    (
        re.compile(
            r"hold primary mood label|pending clinician causality|causality review required",
            re.I,
        ),
        "excl_generic",
    ),
    (re.compile(r"\bf07\b|functional (impact|impairment)", re.I), "f07"),
    (re.compile(r"subthreshold|full episode criteria not met", re.I), "mde_subthreshold"),
    (re.compile(r"depressed mood or anhedonia|core depressive", re.I), "mde_core"),
    (re.compile(r"fewer than 5|depressive domains", re.I), "mde_domains"),
    (re.compile(r"\bd19\b|same[- ]period", re.I), "d19"),
    (re.compile(r"\bd20\b|duration|two weeks|2 weeks", re.I), "d20"),
    (re.compile(r"provisional direction|criteria incomplete", re.I), "provisional"),
    (re.compile(r"bipolar|activation assessment incomplete|do not finalize mdd", re.I), "bipolar"),
    (re.compile(r"\bb03\b|activation duration", re.I), "b03"),
    (re.compile(r"\bb04\b|baseline change", re.I), "b04"),
    (re.compile(r"evaluate mania|psychosis during", re.I), "evaluate_mania"),
    (re.compile(r"longitudinal|bipolar ii", re.I), "longitudinal"),
    (re.compile(r"safety interrupt|mood route abandoned", re.I), "safety"),
)


def _still_missing_topic(text: str) -> str:
    """Stable topic key for near-duplicate still_missing bullets."""
    raw = (text or "").strip()
    if not raw:
        return ""
    for pattern, key in _STILL_MISSING_TOPIC_PATTERNS:
        if pattern.search(raw):
            return key
    # Fallback: normalized alphanumeric stem
    stem = re.sub(r"[^a-z0-9]+", " ", raw.lower()).strip()
    words = [w for w in stem.split() if len(w) > 2][:6]
    return " ".join(words)


def _still_missing_specificity(text: str) -> int:
    """Prefer bullets that name question ids / concrete screens."""
    t = text or ""
    score = 0
    if re.search(r"\b(SUB01|MED01|MEDC01|F07|D19|D20|B01|B03|B04)\b", t):
        score += 3
    if ":" in t:
        score += 1
    if len(t) > 40:
        score += 1
    return score


def _dedupe_still_missing(items: list[str], *, limit: int = 8) -> list[str]:
    """
    One bullet per clinical gap. Near-paraphrases collapse to the more specific line.
    """
    best_by_topic: dict[str, str] = {}
    order: list[str] = []
    for raw in items:
        text = str(raw or "").strip()
        if not text:
            continue
        # Drop generic provisional boilerplate from unresolved / LLM.
        if text.lower().startswith("provisional direction not established"):
            continue
        topic = _still_missing_topic(text) or text.lower()
        # Generic exclusion summary is redundant once a specific screen is listed.
        if topic == "excl_generic" and any(
            k.startswith("excl_") and k != "excl_generic" for k in best_by_topic
        ):
            continue
        prior = best_by_topic.get(topic)
        if prior is None:
            best_by_topic[topic] = text
            order.append(topic)
            continue
        if _still_missing_specificity(text) > _still_missing_specificity(prior):
            best_by_topic[topic] = text
        # else keep prior (first / more specific)

    # If we later added a specific exclusion, drop the generic one.
    if any(k.startswith("excl_") and k != "excl_generic" for k in best_by_topic):
        order = [t for t in order if t != "excl_generic"]
        best_by_topic.pop("excl_generic", None)

    out = [best_by_topic[t] for t in order if t in best_by_topic]
    return out[:limit]


def _still_missing_items(ctx: dict[str, Any]) -> list[str]:
    """
    Deterministic 'what is still missing' bullets from CDS / engine context.

    Used for incomplete / hold / review results so the clinician UI always has
    concrete gaps even if the LLM omits them.
    """
    primary = str(ctx.get("primary") or ctx.get("engine_key") or "")
    if primary not in _INCOMPLETE_RATIONALE_PRIMARIES and primary not in {
        "Bipolar I longitudinal",
    }:
        # Finalized mood labels: no missing checklist required.
        if primary in {"MDD", "Bipolar I", "Bipolar II"}:
            return []

    out: list[str] = []

    def _add(text: str) -> None:
        t = (text or "").strip()
        if t:
            out.append(t)

    statuses = ctx.get("statuses") or {}
    criteria = ctx.get("criteria") or {}
    mde_c = criteria.get("major_depressive_episode") or {}
    mania_c = criteria.get("manic_episode") or {}
    hypo_c = criteria.get("hypomanic_episode") or {}
    excl_c = criteria.get("exclusions") or {}
    rule_outs = ctx.get("rule_outs") or {}
    mde = ctx.get("mde") or {}

    # --- Exclusions ---
    excl_status = statuses.get("exclusions") or excl_c.get("status")
    specific_excl = False
    if excl_status in {"unknown", "unsure"}:
        for feature, label in (
            ("substance", "Substance causality screen (SUB01)"),
            ("medication", "Medication causality screen (MED01)"),
            ("medical", "Medical / neurological causality screen (MEDC01)"),
        ):
            line = str(rule_outs.get(feature) or "").lower()
            raw = excl_c.get(feature)
            if raw == "UNSURE" or "uncertain" in line:
                _add(f"{label}: still UNSURE — clarify before finalizing a primary mood label")
                specific_excl = True
            elif raw is None or "not asked" in line or "not established" in line:
                _add(f"{label}: not answered / not established")
                specific_excl = True
        if not specific_excl:
            if excl_status == "unsure":
                _add(
                    "Major exclusions answered UNSURE — primary mood label held for clinician review"
                )
            else:
                _add(
                    "Major exclusions not cleared (unanswered) — "
                    "blocks MDD finalization"
                )
    elif excl_status == "possible_causal":
        for feature, label in (
            ("substance", "Substance contribution (SUB01)"),
            ("medication", "Medication contribution (MED01)"),
            ("medical", "Medical / neurological contribution (MEDC01)"),
        ):
            if excl_c.get(feature) == "YES" or "possible" in str(
                rule_outs.get(feature) or ""
            ).lower():
                _add(f"{label}: endorsed YES — clinician causality review required")
                specific_excl = True
        if not specific_excl:
            _add("Possible causal substance / medication / medical factor — hold primary label")

    # --- MDE gaps ---
    mde_status = statuses.get("mde") or mde.get("status") or mde_c.get("status")
    if mde_status in {"unknown_incomplete", "subthreshold"} or primary in {
        "Incomplete assessment",
        "Criteria not established",
        "Longitudinal review",
    }:
        if not mde_c.get("depressed_mood_or_anhedonia") and not mde.get(
            "symptom_met"
        ):
            if mde.get("domain_count", mde_c.get("domain_count", 0)) < 1:
                _add("Core depressive symptom (depressed mood or anhedonia) not established")
        domain_count = int(mde.get("domain_count") or mde_c.get("domain_count") or 0)
        if domain_count < 5 and primary != "Longitudinal review":
            _add(f"Fewer than 5 depressive domains established ({domain_count}/9)")
        if not mde_c.get("same_period"):
            _add("Same-period clustering (D19) not established as YES")
        if not mde_c.get("duration_two_weeks"):
            _add("Episode duration ≥2 weeks (D20 / M03) not established")
        if not mde_c.get("impairment"):
            # F07 gap is the concrete blocker; skip a second "subthreshold" paraphrase.
            _add("Clinically significant functional impairment (F07) not established")
        elif mde_status == "subthreshold":
            _add("MDE remains subthreshold — full episode criteria not met")

    # --- Bipolar / activation gaps ---
    mania_status = statuses.get("mania") or (ctx.get("activation") or {}).get(
        "mania_status"
    )
    hypo_status = statuses.get("hypomania") or (ctx.get("activation") or {}).get(
        "hypomania_status"
    )
    if (
        mania_status == "unknown_incomplete"
        or hypo_status == "unknown_incomplete"
        or primary == "Complete bipolar assessment"
    ):
        _add("Bipolar / activation assessment incomplete — do not finalize MDD yet")
        if not mania_c.get("core") and not hypo_c.get("core"):
            _add(
                "Activation core (elevated/irritable mood + increased energy) "
                "not fully established"
            )
        if not (mania_c.get("duration_days") or hypo_c.get("duration_days")):
            _add("Historical activation duration (B03) not established")
        if hypo_c.get("observable_change") is False or (
            hypo_status == "unknown_incomplete"
            and not hypo_c.get("observable_change")
        ):
            # Only nudge if bipolar block was in play.
            snap = ctx.get("snapshot") or {}
            if snap.get("bipolar_gate") == "open" or primary == "Complete bipolar assessment":
                _add("Observable baseline change (B04) not confirmed as YES")
        severity_asked = any(
            k in (mania_c or {})
            for k in ("severity", "psychosis")
        )
        if primary == "Complete bipolar assessment" and severity_asked:
            if not mania_c.get("severity") and hypo_status == "unknown_incomplete":
                _add(
                    "Mark impairment / hospitalization / psychosis items "
                    "needed to separate mania vs hypomania"
                )

    if primary == "Evaluate mania":
        _add(
            "Psychosis during activated episode — complete mania evaluation "
            "(duration, impairment, hospitalization); hypomania is rejected"
        )
        if not mania_c.get("duration_or_hospitalization"):
            _add("Mania duration ≥7 days or hospitalization not yet established")

    if primary == "Longitudinal review":
        _add(
            "Hypomania present without a concurrent MDE — "
            "needs longitudinal history for Bipolar II"
        )
        _add("Prior major depressive episode history not captured in this MVP route")

    if primary == "Safety triggered":
        _add("Mood route abandoned after safety interrupt — full mood assessment incomplete")

    # Prefer engine unresolved hints (already clinician-worded).
    for tip in ctx.get("unresolved") or []:
        tip_s = str(tip).strip()
        if tip_s.startswith("Provisional direction not established"):
            continue
        _add(tip_s)

    return _dedupe_still_missing(out, limit=8)


def _cds_rationale_context(session: Session) -> dict[str, Any]:
    """Rich structured context for the clinician AI rationale."""
    from karma.mood_rules import build_clinician_cds, build_diagnosis_report

    report = session.diagnosis_report or build_diagnosis_report(session.answers)
    cds = build_clinician_cds(
        session.answers,
        safety_trigger={
            "qid": getattr(session, "safety_trigger_qid", "") or "",
            "question": getattr(session, "safety_trigger_question", "") or "",
            "response": getattr(session, "safety_trigger_response", "") or "",
            "evidence": getattr(session, "safety_trigger_evidence", "") or "",
            "reason": getattr(session, "safety_trigger_reason", "") or "",
        },
        asked_order=list(getattr(session, "asked_order", None) or []),
        current_qid=session.current_qid,
        turns=session.turns,
    )
    if session.diagnosis:
        from karma.mood_rules import _DIRECTION_LABELS, _ENGINE_RESULTS

        cds["primary"] = session.diagnosis
        engine_key = (report or {}).get("engine_key") or session.diagnosis
        cds["engine_key"] = engine_key
        cds["engine_result"] = (report or {}).get("engine_result") or _ENGINE_RESULTS.get(
            engine_key, cds.get("engine_result")
        )
        cds["direction"] = _DIRECTION_LABELS.get(
            engine_key, _DIRECTION_LABELS.get(session.diagnosis, session.diagnosis)
        )

    evidence = []
    for e in (cds.get("evidence") or [])[:12]:
        evidence.append(
            {
                "question_id": e.get("question_id"),
                "label": e.get("label"),
                "value": e.get("value"),
                "quote": (e.get("quote") or "")[:180],
            }
        )

    mde_domains = []
    for d in ((cds.get("mde") or {}).get("domains") or []):
        mde_domains.append(
            {
                "id": d.get("id"),
                "label": d.get("label"),
                "status": d.get("status"),
                "quotes": (d.get("quotes") or [])[:1],
            }
        )

    transcript_bits: list[str] = []
    for t in session.turns[-12:]:
        text = (t.text or "").strip()
        if text:
            transcript_bits.append(f"{t.role}: {text[:160]}")

    return {
        "primary": cds.get("primary") or session.diagnosis,
        "direction": cds.get("direction"),
        "engine_result": cds.get("engine_result") or (report or {}).get("engine_result"),
        "engine_key": cds.get("engine_key") or (report or {}).get("engine_key"),
        "current_state": cds.get("current_state"),
        "confidence": cds.get("confidence"),
        "completeness_pct": cds.get("completeness_pct"),
        "answered_count": cds.get("answered_count"),
        "required_count": cds.get("required_count"),
        "statuses": cds.get("statuses") or (report or {}).get("statuses"),
        "rule_result": cds.get("rule_result"),
        "criteria": (report or {}).get("criteria") or cds.get("criteria"),
        "mde": {
            "met": (cds.get("mde") or {}).get("met"),
            "symptom_met": (cds.get("mde") or {}).get("symptom_met"),
            "status": (cds.get("mde") or {}).get("status"),
            "domain_count": (cds.get("mde") or {}).get("domain_count"),
            "domains": mde_domains,
            "items": [
                {"ok": i.get("ok"), "text": i.get("text")}
                for i in ((cds.get("mde") or {}).get("items") or [])
            ],
        },
        "activation": {
            "shown": (cds.get("activation") or {}).get("shown"),
            "mania_status": (cds.get("activation") or {}).get("mania_status"),
            "hypomania_status": (cds.get("activation") or {}).get("hypomania_status"),
            "items": [
                {"ok": i.get("ok"), "text": i.get("text")}
                for i in ((cds.get("activation") or {}).get("items") or [])
                if i.get("ok")
            ][:10],
        },
        "safety": cds.get("safety"),
        "rule_outs": cds.get("rule_outs"),
        "unresolved": cds.get("unresolved") or [],
        "evidence": evidence,
        "safety_triggered": bool(session.safety_triggered),
        "snapshot": cds.get("snapshot"),
        "recent_transcript": transcript_bits,
    }


def _enrich_rationale_context(ctx: dict[str, Any]) -> dict[str, Any]:
    """Attach deterministic still_missing hints for the LLM / fallback."""
    missing = _still_missing_items(ctx)
    ctx = dict(ctx)
    ctx["still_missing_hints"] = missing
    return ctx


def _days_phrase(days: Any) -> str:
    try:
        n = int(float(days))
    except (TypeError, ValueError):
        return ""
    if n <= 0:
        return ""
    if n < 10:
        return f"about {n} days"
    if n < 20:
        return "about two weeks"
    if n < 35:
        return "about three weeks"
    if n < 50:
        return "about a month"
    if n < 80:
        return "about two months"
    return f"about {n} days"


def _domain_count_phrase(count: Any) -> str:
    try:
        n = int(count)
    except (TypeError, ValueError):
        return ""
    words = {
        0: "none",
        1: "one",
        2: "two",
        3: "three",
        4: "four",
        5: "five",
        6: "six",
        7: "seven",
        8: "eight",
        9: "nine",
    }
    word = words.get(n, str(n))
    return f"{word} of nine symptom domains"


def _quote_list(evidence: list[dict[str, Any]], limit: int = 4) -> list[str]:
    out: list[str] = []
    for e in evidence or []:
        quote = str(e.get("quote") or "").strip()
        if not quote:
            continue
        label = str(e.get("label") or e.get("question_id") or "Report").strip()
        out.append(f"{label}: “{quote}”")
        if len(out) >= limit:
            break
    return out


def _compose_summary(lead: str, sections: list[dict[str, str]]) -> str:
    """Flat summary for packet/search; UI prefers sections."""
    parts: list[str] = []
    lead_s = (lead or "").strip()
    if lead_s:
        parts.append(lead_s)
    for sec in sections or []:
        title = str(sec.get("title") or "").strip()
        body = str(sec.get("body") or "").strip()
        if not body:
            continue
        parts.append(f"{title}. {body}" if title else body)
    return "\n\n".join(parts)[:2400]


def build_cds_ai_rationale_fallback(session: Session) -> dict[str, Any]:
    """Deterministic clinician rationale when the LLM is unavailable."""
    ctx = _enrich_rationale_context(_cds_rationale_context(session))
    primary = ctx.get("primary") or "None"
    direction = ctx.get("direction") or primary
    engine_result = ctx.get("engine_result") or direction
    statuses = ctx.get("statuses") or {}
    mde = ctx.get("mde") or {}
    criteria = ctx.get("criteria") or {}
    mde_c = criteria.get("major_depressive_episode") or {}
    rule = ctx.get("rule_result") or {}
    safety = ctx.get("safety") or {}
    snap = ctx.get("snapshot") or {}
    still_missing = list(ctx.get("still_missing_hints") or [])
    evidence = list(ctx.get("evidence") or [])

    domain_count = mde.get("domain_count")
    if domain_count is None:
        domain_count = mde_c.get("domain_count")
    domain_phrase = _domain_count_phrase(domain_count)
    features = {}
    try:
        features = dict(session.features or {})
    except Exception:
        features = {}
    duration_days = features.get("current_mood_duration_days")
    duration_phrase = _days_phrase(duration_days)

    headline = f"Why {direction}" if direction and direction != "None" else "Provisional screening rationale"

    lead = (
        f"The Mood MVP rule engine supports a provisional result of {direction}. "
        f"That label comes from fixed episode and exclusion rules — not free-form AI diagnosis."
    )

    sections: list[dict[str, str]] = []

    # Depressive episode
    dep_bits: list[str] = []
    mde_status = statuses.get("mde") or mde.get("status") or mde_c.get("status")
    if mde_c.get("met") or mde.get("met") or str(rule.get("current_mde") or "").upper() == "MET":
        dep_bits.append("A current major depressive episode meets screening criteria.")
    elif mde_status:
        dep_bits.append(f"The depressive pathway is currently marked “{mde_status}”.")
    if domain_phrase:
        dep_bits.append(f"The interview endorsed {domain_phrase}.")
    core = []
    if mde_c.get("depressed_mood_or_anhedonia") or mde.get("symptom_met"):
        core.append("core low mood and/or anhedonia")
    if mde_c.get("same_period"):
        core.append("same-period clustering")
    if mde_c.get("duration_two_weeks"):
        if duration_phrase:
            core.append(f"duration of {duration_phrase}")
        else:
            core.append("duration of at least two weeks")
    if mde_c.get("impairment"):
        core.append("clinically significant functional impairment")
    if core:
        dep_bits.append("Supporting gates include " + ", ".join(core) + ".")
    if dep_bits:
        sections.append({"title": "Depressive episode", "body": " ".join(dep_bits)})

    quotes = _quote_list(evidence, limit=4)
    if quotes:
        sections.append(
            {
                "title": "Patient reports",
                "body": "Key reports from this intake include "
                + "; ".join(quotes)
                + ".",
            }
        )

    # Bipolar / activation
    act_bits: list[str] = []
    gate = snap.get("bipolar_gate") or (
        "open" if ctx.get("bipolar_block_open") else "closed"
    )
    if gate == "closed":
        act_bits.append("The lifetime activation gate is closed, so the bipolar block was not opened.")
    else:
        act_bits.append("The lifetime activation gate is open, so bipolar features were reviewed.")
    mania_s = statuses.get("mania")
    hypo_s = statuses.get("hypomania")
    if mania_s:
        act_bits.append(f"Mania screening status: {mania_s}.")
    if hypo_s:
        act_bits.append(f"Hypomania screening status: {hypo_s}.")
    if rule.get("lifetime_mania"):
        act_bits.append(f"Lifetime mania is recorded as {rule.get('lifetime_mania')}.")
    if act_bits:
        sections.append({"title": "Bipolar / activation", "body": " ".join(act_bits)})

    # Exclusions
    excl_status = statuses.get("exclusions")
    ro = ctx.get("rule_outs") or {}
    excl_bits: list[str] = []
    if excl_status == "cleared" or (
        isinstance(ro, dict)
        and all(
            "no " in str(ro.get(k) or "").lower()
            or str(ro.get(k) or "").lower() in {"no", "none", "negative", "cleared"}
            for k in ("substance", "medication", "medical")
            if ro.get(k)
        )
    ):
        excl_bits.append(
            "Substance, medication, and medical causality screens do not currently "
            "suggest a primary non-mood cause."
        )
    elif excl_status:
        excl_bits.append(f"Major exclusion status is “{excl_status}”.")
    if isinstance(ro, dict) and any(ro.get(k) for k in ("substance", "medication", "medical")):
        excl_bits.append(
            f"Screens — substance: {ro.get('substance') or 'not established'}; "
            f"medication: {ro.get('medication') or 'not established'}; "
            f"medical: {ro.get('medical') or 'not established'}."
        )
    if excl_bits:
        sections.append({"title": "Exclusions", "body": " ".join(excl_bits)})

    # Safety
    level = str(safety.get("level") or "clear").lower()
    if level == "clear":
        sections.append(
            {
                "title": "Safety",
                "body": (
                    "The safety screen is clear on this intake. "
                    f"Ideation: {safety.get('ideation') or 'not flagged'}; "
                    f"escalation: {safety.get('escalation') or 'not triggered'}."
                ),
            }
        )
    else:
        sections.append(
            {
                "title": "Safety",
                "body": (
                    f"Safety needs clinician attention"
                    f"{(': ' + safety.get('headline')) if safety.get('headline') else ''}. "
                    f"Ideation: {safety.get('ideation') or 'review'}; "
                    f"escalation: {safety.get('escalation') or 'review'}."
                ),
            }
        )

    # Completeness only — gap bullets live solely in still_missing (UI list),
    # not also as a section body (that duplicated "What is still missing").
    pct = ctx.get("completeness_pct")
    answered = ctx.get("answered_count")
    required = ctx.get("required_count")
    if not still_missing and pct is not None and required:
        sections.append(
            {
                "title": "Completeness",
                "body": (
                    f"The Mood MVP route is complete "
                    f"({answered or required} of {required} required items answered"
                    f"{f', {pct}% covered' if pct is not None else ''})."
                ),
            }
        )

    key_factors: list[str] = []
    if domain_phrase and (mde_c.get("met") or mde.get("met")):
        key_factors.append(
            f"Major depressive episode met ({domain_phrase}"
            + (f", {duration_phrase}" if duration_phrase else "")
            + ")"
        )
    for item in (mde.get("items") or []):
        if item.get("ok") and item.get("text"):
            key_factors.append(str(item["text"]))
    for item in ((ctx.get("activation") or {}).get("items") or []):
        if item.get("ok") and item.get("text"):
            key_factors.append(str(item["text"]))
    if gate == "closed":
        key_factors.append("Lifetime activation gate closed — bipolar block not opened")
    if excl_status == "cleared" or (
        isinstance(ro, dict)
        and "no" in str(ro.get("substance") or "").lower()
    ):
        key_factors.append("Causality exclusions cleared")
    if level == "clear":
        key_factors.append("Safety screen clear")
    # Deduplicate while preserving order
    seen_f: set[str] = set()
    uniq_factors: list[str] = []
    for f in key_factors:
        k = f.lower()
        if k in seen_f:
            continue
        seen_f.add(k)
        uniq_factors.append(f)

    still_missing = _dedupe_still_missing(still_missing, limit=8)
    missing_topics = {_still_missing_topic(x) for x in still_missing}
    caveats = []
    for u in ctx.get("unresolved") or []:
        tip = str(u).strip()
        if not tip or tip.lower().startswith("provisional direction not established"):
            continue
        topic = _still_missing_topic(tip)
        if topic and topic in missing_topics:
            continue
        if tip in still_missing:
            continue
        caveats.append(tip)
        if len(caveats) >= 2:
            break
    caveats.append(
        "Provisional screening result from the Mood MVP rule engine — clinician verification required."
    )

    return {
        "schema_version": _CDS_RATIONALE_SCHEMA,
        "headline": headline[:120],
        "lead": lead,
        "sections": sections,
        "summary": _compose_summary(lead, sections),
        "key_factors": uniq_factors[:6],
        "still_missing": still_missing[:8],
        "caveats": caveats[:4],
        "source": "fallback",
        "primary": primary,
        "engine_result": engine_result,
    }


def _normalize_rationale_sections(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()[:80]
        body = str(item.get("body") or "").strip()[:900]
        if not body:
            continue
        out.append({"title": title or "Notes", "body": body})
        if len(out) >= 8:
            break
    return out


def _merge_still_missing(
    deterministic: list[str],
    from_llm: Any,
    *,
    primary: str,
) -> list[str]:
    """
    Merge LLM + deterministic gaps with topic-level dedupe.

    Prefer the more specific line (usually the deterministic one with question ids).
    """
    llm_items: list[str] = []
    if isinstance(from_llm, list):
        llm_items = [str(x).strip()[:220] for x in from_llm if str(x).strip()][:8]

    if primary not in _INCOMPLETE_RATIONALE_PRIMARIES:
        return _dedupe_still_missing(llm_items, limit=8)

    # Deterministic first so specific F07 / MEDC01 lines win over LLM paraphrases.
    return _dedupe_still_missing(list(deterministic) + llm_items, limit=8)


_STILL_MISSING_SECTION_TITLES = re.compile(
    r"still\s+(missing|blocks)|what\s+is\s+still|gaps?\s+remaining|unresolved\s+criteria",
    re.I,
)


def _strip_still_missing_sections(sections: list[dict[str, str]]) -> list[dict[str, str]]:
    """Drop narrative sections that restate the still_missing bullet list."""
    out: list[dict[str, str]] = []
    for sec in sections or []:
        title = str(sec.get("title") or "")
        if _STILL_MISSING_SECTION_TITLES.search(title):
            continue
        out.append(sec)
    return out


def _rationale_needs_refresh(payload: dict[str, Any] | None) -> bool:
    """True when stored rationale is missing the structured v2 layout."""
    if not isinstance(payload, dict) or not payload.get("summary"):
        return True
    if int(payload.get("schema_version") or 0) < _CDS_RATIONALE_SCHEMA:
        return True
    if not payload.get("sections") and not payload.get("lead"):
        return True
    return False


async def write_cds_ai_rationale(
    client: Any,
    session: Session,
    *,
    force: bool = False,
) -> dict[str, Any] | None:
    """
    Clinician-facing AI explanation of why the rule engine showed this result.

    Generated once when the Mood MVP route is complete, then stored on the
    session and persisted in clinician_meta so clinician reloads reuse it.
    """
    if session.cds_ai_rationale and not force and not _rationale_needs_refresh(
        session.cds_ai_rationale
    ):
        return session.cds_ai_rationale

    # AI clinical rationale only after every Mood MVP route item is answered.
    # Do not trust session.complete alone — coverage_pct() short-circuits to 100
    # when complete=True even if required questions remain.
    if not session.mvp_complete():
        return None

    rationale = build_cds_ai_rationale_fallback(session)
    ctx = _enrich_rationale_context(_cds_rationale_context(session))
    try:
        data = await client.chat_json(
            [
                {
                    "role": "system",
                    "content": (
                        "You write clear, structured clinician-facing rationales for a "
                        "deterministic mood screening engine. Prefer short sentences and "
                        "separate sections. JSON only. English only."
                    ),
                },
                {
                    "role": "user",
                    "content": _CDS_RATIONALE_PROMPT.format(
                        context=json.dumps(ctx, ensure_ascii=False, default=str)[:7000]
                    ),
                },
            ],
            temperature=0.2,
            max_tokens=900,
        )
        if isinstance(data, dict):
            headline = str(data.get("headline") or "").strip() or rationale["headline"]
            lead = str(data.get("lead") or data.get("summary") or "").strip()
            sections = _normalize_rationale_sections(data.get("sections"))
            # If the model returned only a dense summary, split on blank lines.
            if not sections:
                blob = str(data.get("summary") or lead or "").strip()
                paras = [p.strip() for p in blob.split("\n\n") if p.strip()]
                if len(paras) >= 2:
                    lead = paras[0]
                    sections = [
                        {"title": f"Note {i}", "body": p}
                        for i, p in enumerate(paras[1:], start=1)
                    ]
            factors = data.get("key_factors")
            caveats = data.get("caveats")
            still_missing = _merge_still_missing(
                list(rationale.get("still_missing") or []),
                data.get("still_missing"),
                primary=str(rationale.get("primary") or ""),
            )
            if lead or sections:
                if not sections:
                    sections = list(rationale.get("sections") or [])
                if not lead:
                    lead = str(rationale.get("lead") or "")
                sections = _strip_still_missing_sections(
                    sections or rationale.get("sections") or []
                )
                missing_topics = {_still_missing_topic(x) for x in still_missing}
                if isinstance(caveats, list):
                    filtered_caveats: list[str] = []
                    for c in caveats:
                        tip = str(c).strip()[:220]
                        if not tip:
                            continue
                        topic = _still_missing_topic(tip)
                        if topic and topic in missing_topics:
                            continue
                        if tip in still_missing:
                            continue
                        filtered_caveats.append(tip)
                        if len(filtered_caveats) >= 4:
                            break
                else:
                    filtered_caveats = list(rationale.get("caveats") or [])
                rationale = {
                    "schema_version": _CDS_RATIONALE_SCHEMA,
                    "headline": headline[:120],
                    "lead": lead[:600],
                    "sections": sections,
                    "summary": _compose_summary(lead, sections),
                    "key_factors": (
                        [str(x).strip()[:220] for x in factors if str(x).strip()][:6]
                        if isinstance(factors, list)
                        else rationale["key_factors"]
                    ),
                    "still_missing": still_missing,
                    "caveats": filtered_caveats,
                    "source": "ai",
                    "primary": rationale.get("primary"),
                    "engine_result": rationale.get("engine_result"),
                }
    except Exception as exc:  # noqa: BLE001
        print(f"write_cds_ai_rationale failed: {exc}")

    session.cds_ai_rationale = rationale
    return rationale


def _summary_has_provisional(text: str) -> bool:
    low = (text or "").lower()
    return (
        "based on what you shared" in low
        or "provisional clinical impression" in low
        or "screening summary" in low
        or "not yet have enough information" in low
    )


def _incomplete_patient_card(coverage_pct: float | int | None) -> tuple[str, str]:
    """No provisional impression until the intake is fully complete."""
    try:
        pct = int(round(float(coverage_pct or 0)))
    except (TypeError, ValueError):
        pct = 0
    pct = max(0, min(100, pct))
    return (
        "Intake in progress",
        f"This assessment is {pct}% complete. Please continue so we can finish it properly "
        "before sharing a screening summary or provisional clinical impression.",
    )


def patient_journal_fields(session: Session | None = None, row: dict[str, Any] | None = None) -> tuple[str, str]:
    """Topic + body for the patient home / journal UI."""
    if session is not None:
        # Incomplete intakes: progress only — never a provisional diagnosis.
        if not session.complete:
            return _incomplete_patient_card(session.coverage_pct())
        summary = (session.patient_summary or "").strip()
        topic = (session.patient_topic or "").strip()
        # Rebuild older cards that never stated the provisional impression.
        if summary and _summary_has_provisional(summary):
            return (topic or "Mood check-in")[:80], summary[:900]
        if session.answers:
            t, s = build_patient_journal_fallback(session)
            # Persist rebuild onto the live session so later saves keep it.
            session.patient_topic = t
            session.patient_summary = s
            return t, s
        note = (session.note or "").strip()
        return ("Mood check-in", note[:480] if note else "")

    row = row or {}
    if not bool(row.get("complete")):
        return _incomplete_patient_card(row.get("coverage_pct"))
    topic = str(row.get("patient_topic") or "").strip()
    summary = str(row.get("patient_summary") or "").strip()
    if summary and _summary_has_provisional(summary):
        return (topic or "Mood check-in")[:80], summary[:900]
    answers = row.get("answers") or {}
    if answers:
        try:
            return build_patient_journal_fallback(session_from_record(row))
        except Exception:
            pass
    if summary:
        return (topic or "Mood check-in")[:80], summary[:900]
    note = str(row.get("note") or "").strip()
    # Hide raw clinical dumps in the patient UI.
    if any(tok in note for tok in ("PRESENT", "ABSENT", "CLEAR_BUT_MANAGEABLE", "UNSURE")):
        return (
            "Mood check-in",
            "You completed a check-in about your mood. The details are ready for your clinician to review with you.",
        )
    first = note.split(";")[0].strip()[:80] if note else "Mood check-in"
    return first or "Mood check-in", note[:480]


def prior_brief(row: dict[str, Any] | None) -> str:
    """One line the next opening can speak — note first, else a couple of known facts."""
    if not row:
        return ""
    note = (row.get("note") or "").strip()
    if note:
        return note.split(";")[0].strip()[:90]
    answers = row.get("answers") or {}
    bits: list[str] = []
    for qid in ("OPEN", "M00", "M03", "D01", "F07"):
        a = answers.get(qid)
        val = a.get("value") if isinstance(a, dict) else a
        if val not in _EMPTY:
            bits.append(f"{_label(qid)}: {val}")
    return "; ".join(bits)[:90]


def prior_known(row: dict[str, Any] | None) -> dict[str, Any]:
    """qid → value from a saved context row."""
    if not row:
        return {}
    raw = row.get("answers") or {}
    out: dict[str, Any] = {}
    for qid, a in raw.items():
        val = a.get("value") if isinstance(a, dict) else a
        if val not in _EMPTY:
            out[qid] = val
    return out


def _load() -> dict[str, Any]:
    if not STORE.exists():
        return {"by_patient": {}, "by_session": {}, "memory": {}, "sign_offs": {}}
    try:
        data = json.loads(STORE.read_text(encoding="utf-8"))
    except Exception:
        return {"by_patient": {}, "by_session": {}, "memory": {}, "sign_offs": {}}
    data.setdefault("by_patient", {})
    data.setdefault("by_session", {})
    data.setdefault("memory", {})
    data.setdefault("sign_offs", {})
    return data


def _save(data: dict[str, Any]) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def is_useful(session: Session | None = None, rec: dict[str, Any] | None = None) -> bool:
    """A call with no user turns and no answers is dropped, not kept on a profile."""
    if session is not None:
        if any(t.role == "user" and (t.text or "").strip() for t in session.turns):
            return True
        return any(
            isinstance(a, dict) and a.get("value") not in _EMPTY for a in session.answers.values()
        )
    rec = rec or {}
    if rec.get("dropped"):
        return False
    if rec.get("recent_utterances"):
        return True
    answers = rec.get("answers") or {}
    return any(
        (v.get("value") if isinstance(v, dict) else v) not in _EMPTY for v in answers.values()
    )


def _follow_ups(quotes: list[str]) -> list[str]:
    out: list[str] = []
    skip = {"yes", "no", "ok", "okay", "haan", "nahi", "theek", "hmm", "yeah"}
    for q in quotes:
        s = (q or "").strip()
        if len(s) < 18 or s.lower() in skip:
            continue
        out.append(s[:140])
    return out[:3]


def build_memory(session: Session) -> dict[str, Any]:
    _covered, left = _gate_lists(session)
    quotes = _recent_utterances(session)
    return {
        "patient_id": session.patient_user_id,
        "clinician_id": session.assigned_to,
        "patient_name": session.patient_name,
        "last_note": session.note or build_note(session),
        "not_asked": [{"id": qid, "label": _label(qid)} for qid in left[:12]],
        "follow_ups": _follow_ups(quotes),
        "last_quotes": quotes,
        "known_answers": _compact_answers(session),
    }


def _file_write_record(rec: dict[str, Any], *, dropped: bool = False) -> None:
    if not _use_file_store():
        return
    data = _load()
    previous = data["by_session"].get(rec["session_id"]) or {}
    previous_meta = dict(previous.get("clinician_meta") or {})
    previous_meta.update(rec.get("clinician_meta") or {})
    rec["clinician_meta"] = previous_meta
    rec = {**rec, "dropped": dropped}
    data["by_session"][rec["session_id"]] = rec
    key = rec.get("patient_user_id")
    if key:
        rows = [r for r in data["by_patient"].get(key, []) if r.get("session_id") != rec["session_id"]]
        if not dropped:
            rows.append(rec)
        rows.sort(key=lambda r: r.get("created_at") or 0, reverse=True)
        data["by_patient"][key] = [r for r in rows if not r.get("dropped")][:40]
    _save(data)


def _file_write_memory(patient_id: str, mem: dict[str, Any]) -> None:
    if not _use_file_store():
        return
    data = _load()
    data["memory"][patient_id] = {**mem, "patient_id": patient_id, "updated_at": time.time()}
    _save(data)


def clear_patient_memory(patient_id: str | None) -> None:
    """Wipe return-visit memory so a fresh intake does not open with 'Last time…'."""
    if not patient_id:
        return
    try:
        from karma.db import clear_memory, db_available

        if db_available():
            clear_memory(patient_id)
            return
    except Exception:
        if not _use_file_store():
            return
    if not _use_file_store():
        return
    data = _load()
    if patient_id in data.get("memory", {}):
        del data["memory"][patient_id]
        _save(data)


def refresh_patient_memory(patient_id: str | None) -> None:
    """
    After a discard: rebuild memory from the newest remaining useful intake,
    or clear it entirely when nothing is left.
    """
    if not patient_id:
        return
    remaining = for_patient(patient_id, useful_only=True)
    if not remaining:
        clear_patient_memory(patient_id)
        return
    latest = remaining[0]
    sid = latest.get("session_id")
    live = None
    try:
        from karma.session import SESSIONS

        live = SESSIONS.get(sid) if sid else None
    except Exception:
        live = None
    if live is None and sid:
        try:
            live = session_from_record(latest)
        except Exception:
            live = None
    if live is None:
        clear_patient_memory(patient_id)
        return
    mem = build_memory(live)
    try:
        from karma.db import db_available, upsert_memory

        if db_available():
            upsert_memory(patient_id, mem)
            return
    except Exception:
        if not _use_file_store():
            return
    _file_write_memory(patient_id, mem)


def _record(session: Session) -> dict[str, Any]:
    covered, left = _gate_lists(session)
    from karma.clinical import simple_impression

    dx, findings = simple_impression(session)
    # Prefer Mood MVP rule-engine label when the interview has finalized.
    if session.diagnosis:
        dx = session.diagnosis
    return {
        "session_id": session.id,
        "created_at": session.created_at,
        "updated_at": time.time(),
        "note": session.note or build_note(session),
        "patient_topic": session.patient_topic or "",
        "patient_summary": session.patient_summary or "",
        "cds_ai_rationale": session.cds_ai_rationale,
        "complete": session.complete,
        "assigned_to": session.assigned_to,
        "assigned_name": session.assigned_name,
        "patient_user_id": session.patient_user_id,
        "patient_name": session.patient_name,
        "language_code": session.language_code,
        "safety_flags": list(session.safety_flags),
        "answers": _compact_answers(session),
        "covered_gates": covered,
        "left_gates": left,
        "recent_utterances": _recent_utterances(session),
        "transcript": [
            {
                "role": t.role,
                "text": t.text,
                "ts": getattr(t, "ts", None),
                "source": getattr(t, "source", None) or "text",
                "qid": getattr(t, "qid", None),
            }
            for t in session.turns[-80:]
            if (t.text or "").strip()
        ],
        "asked_order": list(getattr(session, "asked_order", None) or []),
        "last_module_id": getattr(session, "last_module_id", None),
        "current_qid": session.current_qid,
        "coverage_pct": session.coverage_pct(),
        "answered_count": len(session.answers),
        "impression": dx,
        "findings": findings,
        "diagnosis": session.diagnosis,
        "diagnosis_report": session.diagnosis_report,
        "bipolar_block_open": session.bipolar_block_open,
        "safety_block_open": session.safety_block_open,
        "safety_triggered": session.safety_triggered,
        "safety_only": session.safety_only,
        "safety_disposition": session.safety_disposition,
        "safety_sr13_detail": session.safety_sr13_detail,
        "safety_trigger_evidence": session.safety_trigger_evidence,
        "safety_trigger_reason": session.safety_trigger_reason,
        "safety_trigger_qid": session.safety_trigger_qid,
        "safety_trigger_question": session.safety_trigger_question,
        "safety_trigger_response": session.safety_trigger_response,
        "features": dict(session.features),
        "pathway": list(session.pathway),
        "clinician_meta": {
            "current_qid": session.current_qid,
            "asked_order": list(getattr(session, "asked_order", None) or []),
            "last_module_id": getattr(session, "last_module_id", None),
            "safety_triggered": session.safety_triggered,
            "safety_only": session.safety_only,
            "safety_disposition": session.safety_disposition,
            "safety_sr13_detail": session.safety_sr13_detail,
            "safety_trigger_evidence": session.safety_trigger_evidence,
            "safety_trigger_reason": session.safety_trigger_reason,
            "safety_trigger_qid": session.safety_trigger_qid,
            "safety_trigger_question": session.safety_trigger_question,
            "safety_trigger_response": session.safety_trigger_response,
            "diagnosis": session.diagnosis,
            "diagnosis_report": session.diagnosis_report,
            "impression": dx,
            "cds_ai_rationale": session.cds_ai_rationale,
        },
    }


def refresh_and_save(session: Session) -> dict[str, Any]:
    session.note = build_note(session)
    rec = _record(session)
    useful = is_useful(session)
    rec["dropped"] = not useful
    if not useful:
        drop_session(session.id)
        return rec
    try:
        from karma.db import db_available, upsert_intake, upsert_memory

        if db_available():
            upsert_intake(rec)
            if session.patient_user_id:
                upsert_memory(session.patient_user_id, build_memory(session))
            return rec
    except Exception:
        if not _use_file_store():
            return rec
    _file_write_record(rec, dropped=False)
    if session.patient_user_id:
        _file_write_memory(session.patient_user_id, build_memory(session))
    return rec


def drop_session(session_id: str | None) -> None:
    if not session_id:
        return
    try:
        from karma.db import db_available, mark_intake_dropped

        if db_available():
            mark_intake_dropped(session_id)
            return
    except Exception:
        if not _use_file_store():
            return
    if not _use_file_store():
        return
    data = _load()
    rec = data["by_session"].get(session_id)
    if rec:
        rec["dropped"] = True
        data["by_session"][session_id] = rec
        key = rec.get("patient_user_id")
        if key:
            data["by_patient"][key] = [
                r for r in data["by_patient"].get(key, []) if r.get("session_id") != session_id
            ]
        _save(data)


def discard_patient_session(patient_id: str | None, session_id: str | None) -> bool:
    """Patient-initiated discard: hide the intake from journal + clinician caseload."""
    from karma.session import SESSIONS

    if not patient_id or not session_id:
        return False
    sid = str(session_id).strip()
    if not sid:
        return False

    live = SESSIONS.get(sid)
    if live is not None:
        if live.patient_user_id and live.patient_user_id != patient_id:
            return False
        if not live.patient_user_id:
            # Anonymous / unowned live session — only allow if nothing else claims it.
            row = for_session(sid)
            if row and row.get("patient_user_id") and row.get("patient_user_id") != patient_id:
                return False
        SESSIONS.pop(sid, None)
        drop_session(sid)
        refresh_patient_memory(patient_id)
        return True

    row = for_session(sid)
    if not row:
        # Already gone — still scrub stale return-visit memory.
        refresh_patient_memory(patient_id)
        return True
    owner = row.get("patient_user_id") or row.get("patient_id")
    if owner and owner != patient_id:
        return False
    drop_session(sid)
    refresh_patient_memory(patient_id)
    return True


def drop_empty_for_patient(patient_id: str | None) -> None:
    if not patient_id:
        return
    for row in for_patient(patient_id, useful_only=False, exclude=None):
        if not is_useful(rec=row):
            drop_session(row.get("session_id"))


def for_patient(
    patient_id: str | None,
    *,
    exclude: str | None = None,
    useful_only: bool = True,
) -> list[dict[str, Any]]:
    if not patient_id:
        return []
    rows: list[dict[str, Any]] = []
    try:
        from karma.db import db_available, intakes_for_patient

        if db_available():
            rows = intakes_for_patient(patient_id, include_dropped=not useful_only)
        elif not _use_file_store():
            rows = []
    except Exception:
        rows = []
        if not _use_file_store():
            return []
    if not rows and _use_file_store():
        rows = list(_load()["by_patient"].get(patient_id, []))
        rows.extend(
            r
            for r in _load()["by_session"].values()
            if r.get("patient_user_id") == patient_id
            and r.get("session_id") not in {x.get("session_id") for x in rows}
        )
    if exclude:
        rows = [r for r in rows if r.get("session_id") != exclude]
    if useful_only:
        rows = [r for r in rows if is_useful(rec=r)]
    rows.sort(key=lambda r: r.get("created_at") or 0, reverse=True)
    return rows


def for_session(session_id: str | None) -> dict[str, Any] | None:
    if not session_id:
        return None
    try:
        from karma.db import db_available, get_intake

        if db_available():
            return get_intake(session_id)
        if not _use_file_store():
            return None
    except Exception:
        if not _use_file_store():
            return None
    return _load()["by_session"].get(session_id)


def memory_for(patient_id: str | None) -> dict[str, Any]:
    if not patient_id:
        return {}
    try:
        from karma.db import db_available, get_memory

        if db_available():
            return get_memory(patient_id) or {}
        if not _use_file_store():
            return {}
    except Exception:
        if not _use_file_store():
            return {}
    return dict(_load()["memory"].get(patient_id) or {})


def list_useful_intakes(*, clinician_id: str | None = None, staff: bool = False) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        from karma.db import db_available, list_intakes

        if db_available():
            rows = list_intakes(
                clinician_id=None if staff else clinician_id,
                include_dropped=False,
            )
        elif not _use_file_store():
            return []
    except Exception:
        rows = []
        if not _use_file_store():
            return []
    if not rows and _use_file_store():
        rows = [r for r in _load()["by_session"].values() if is_useful(rec=r)]
        if clinician_id and not staff:
            rows = [r for r in rows if r.get("assigned_to") == clinician_id]
    return [r for r in rows if is_useful(rec=r)]


def group_patient_profiles(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        sid = rec.get("session_id") or rec.get("id")
        key = rec.get("patient_user_id") or sid
        if not key:
            continue
        rec = {**rec, "session_id": sid, "id": sid}
        buckets.setdefault(key, []).append(rec)
    profiles: list[dict[str, Any]] = []
    for key, rows in buckets.items():
        rows.sort(key=lambda r: r.get("created_at") or 0, reverse=True)
        latest = rows[0]
        triggered_rows = [
            r
            for r in rows
            if r.get("safety_triggered")
            or r.get("safetyLabel") == "Safety triggered"
            or "safety_triggered" in {str(x).lower() for x in (r.get("safety_flags") or [])}
        ]
        if triggered_rows:
            # Open the newest safety-triggered intake; keep them pinned red.
            pick = triggered_rows[0]
            latest = {
                **latest,
                **pick,
                "safety": "red",
                "safetyLabel": "Safety triggered",
                "safety_triggered": True,
                "immediate_attention": True,
                "impression": pick.get("impression") or "Safety triggered",
                "direction": pick.get("direction") or "Safety triggered",
            }
        elif any(r.get("immediate_attention") or r.get("safety") == "red" for r in rows):
            latest = {**latest, "safety": "red", "immediate_attention": True}
            if not latest.get("safetyLabel") or latest.get("safetyLabel") == "Clear":
                latest["safetyLabel"] = "Flagged"
        latest_id = latest.get("session_id") or latest.get("id")
        calls = [
            {
                "session_id": r.get("session_id") or r.get("id"),
                "when": r.get("created_at"),
                "note": r.get("note") or r.get("intakeNote") or r.get("latest_note") or "",
                "complete": bool(r.get("complete")),
                "coverage_pct": r.get("coverage_pct") or 0,
                "impression": r.get("impression") or r.get("direction") or "",
            }
            for r in rows
        ]
        profiles.append(
            {
                **latest,
                "id": latest_id,
                "session_id": latest_id,
                "patient_user_id": latest.get("patient_user_id") or key,
                "call_count": len(rows),
                "calls": calls,
                "latest_note": latest.get("note") or latest.get("intakeNote") or "",
                "name": latest.get("name")
                or latest.get("patient_name")
                or f"Intake {(latest_id or key)[:6]}",
            }
        )
    # Safety-triggered patients first, then newest.
    profiles.sort(
        key=lambda r: (
            0 if (r.get("safety_triggered") or r.get("safetyLabel") == "Safety triggered") else 1,
            0 if r.get("immediate_attention") or r.get("safety") == "red" else 1,
            -(r.get("created_at") or 0),
        )
    )
    return profiles

def save_signoff(payload: dict[str, Any]) -> dict[str, Any]:
    final_dx = (payload.get("final_diagnosis") or "").strip()
    comment = payload.get("comment") or ""
    if final_dx and "Final diagnosis:" not in comment:
        comment = f"{comment}\nFinal diagnosis: {final_dx}".strip() if comment else f"Final diagnosis: {final_dx}"
    rec = {
        "session_id": payload["session_id"],
        "clinician_id": payload.get("clinician_id"),
        "clinician_name": payload.get("clinician_name"),
        "decision": payload.get("decision"),
        "comment": comment,
        "final_diagnosis": final_dx,
        "checklist": payload.get("checklist") or [],
        "signed_at": time.time(),
    }
    db_payload = {**payload, "comment": comment}
    try:
        from karma.db import db_available, upsert_signoff

        if db_available():
            stored = upsert_signoff(db_payload)
            stored["final_diagnosis"] = final_dx
            rec = {**rec, **{k: stored.get(k, rec.get(k)) for k in rec}}
            return rec
    except Exception:
        if not _use_file_store():
            return rec
    if not _use_file_store():
        return rec
    data = _load()
    data["sign_offs"][rec["session_id"]] = rec
    _save(data)
    return rec


def signoff_for(session_id: str | None) -> dict[str, Any] | None:
    if not session_id:
        return None
    try:
        from karma.db import db_available, get_signoff

        if db_available():
            return get_signoff(session_id)
        if not _use_file_store():
            return None
    except Exception:
        if not _use_file_store():
            return None
    return _load()["sign_offs"].get(session_id)


def save_annotation(session_id: str, meta: dict[str, Any]) -> dict[str, Any]:
    merged = dict(meta)
    try:
        from karma.db import db_available, patch_intake_meta

        if db_available():
            row = patch_intake_meta(session_id, meta)
            if row:
                return row.get("clinician_meta") or merged
            return merged
    except Exception:
        if not _use_file_store():
            return merged
    if not _use_file_store():
        return merged
    data = _load()
    rec = data["by_session"].get(session_id) or {"session_id": session_id}
    current = dict(rec.get("clinician_meta") or {})
    current.update(merged)
    rec["clinician_meta"] = current
    data["by_session"][session_id] = rec
    _save(data)
    return current


def session_from_record(row: dict[str, Any]) -> Session:
    from karma.session import Turn

    s = Session()
    s.id = str(row.get("session_id") or row.get("id") or s.id)
    s.created_at = float(row.get("created_at") or time.time())
    raw = row.get("answers") or {}
    s.answers = {k: (v if isinstance(v, dict) else {"value": v}) for k, v in raw.items()}
    s.safety_flags = list(row.get("safety_flags") or [])
    s.note = row.get("note") or ""
    s.patient_topic = str(row.get("patient_topic") or "")
    s.patient_summary = str(row.get("patient_summary") or "")
    raw_rationale = row.get("cds_ai_rationale")
    if not isinstance(raw_rationale, dict):
        meta0 = row.get("clinician_meta") if isinstance(row.get("clinician_meta"), dict) else {}
        raw_rationale = meta0.get("cds_ai_rationale")
    s.cds_ai_rationale = raw_rationale if isinstance(raw_rationale, dict) else None
    s.complete = bool(row.get("complete"))
    s.language_code = row.get("language_code") or "hi-IN"
    s.assigned_to = row.get("assigned_to")
    s.assigned_name = row.get("assigned_name")
    s.patient_user_id = row.get("patient_user_id")
    s.patient_name = row.get("patient_name")
    s.current_qid = row.get("current_qid")
    meta = row.get("clinician_meta") if isinstance(row.get("clinician_meta"), dict) else {}
    raw_asked = row.get("asked_order") or meta.get("asked_order") or []
    if isinstance(raw_asked, list):
        s.asked_order = [str(q) for q in raw_asked if str(q or "").strip()]
    s.last_module_id = row.get("last_module_id") or meta.get("last_module_id") or None
    if s.last_module_id is not None:
        s.last_module_id = str(s.last_module_id)
    s.diagnosis = row.get("diagnosis") or meta.get("diagnosis")
    s.diagnosis_report = row.get("diagnosis_report") or meta.get("diagnosis_report")
    s.bipolar_block_open = bool(row.get("bipolar_block_open"))
    s.features = dict(row.get("features") or {})
    s.pathway = list(row.get("pathway") or [])
    s.safety_triggered = bool(
        row.get("safety_triggered")
        or meta.get("safety_triggered")
        or "safety_triggered" in {str(x).lower() for x in (row.get("safety_flags") or [])}
    )
    s.safety_disposition = (
        row.get("safety_disposition")
        or meta.get("safety_disposition")
        or None
    )
    s.safety_sr13_detail = (
        row.get("safety_sr13_detail")
        or meta.get("safety_sr13_detail")
        or None
    )
    # Do NOT force safety_only from safety_triggered — SR13 PRESENT clears
    # safety_only so the mood route can resume after an interrupt.
    s.safety_only = bool(row.get("safety_only") or meta.get("safety_only"))
    if s.safety_disposition == "urgent_stop":
        s.safety_only = True
    s.safety_trigger_evidence = str(
        row.get("safety_trigger_evidence") or meta.get("safety_trigger_evidence") or ""
    )
    s.safety_trigger_reason = str(
        row.get("safety_trigger_reason") or meta.get("safety_trigger_reason") or ""
    )
    s.safety_trigger_qid = str(
        row.get("safety_trigger_qid") or meta.get("safety_trigger_qid") or ""
    )
    s.safety_trigger_question = str(
        row.get("safety_trigger_question") or meta.get("safety_trigger_question") or ""
    )
    s.safety_trigger_response = str(
        row.get("safety_trigger_response") or meta.get("safety_trigger_response") or ""
    )
    s.safety_block_open = bool(row.get("safety_block_open") or s.safety_triggered)
    if is_answered(s.answers, "SR13") and not s.safety_disposition:
        try:
            s.apply_sr13_disposition()
        except Exception:
            pass
    if s.answers and not s.features:
        try:
            s.update_clinical_state()
        except Exception:
            pass
    if s.complete and s.answers and (not s.diagnosis or s.diagnosis == "None"):
        try:
            s.finalize_diagnosis()
        except Exception:
            pass
    transcript = row.get("transcript") or []
    if transcript:
        for turn in transcript:
            if not isinstance(turn, dict):
                continue
            role = turn.get("role") or "user"
            text = str(turn.get("text") or "").strip()
            if not text:
                continue
            ts_raw = turn.get("ts")
            try:
                ts_val = float(ts_raw) if ts_raw is not None else time.time()
            except (TypeError, ValueError):
                ts_val = time.time()
            s.turns.append(
                Turn(
                    role=role,
                    text=text,
                    ts=ts_val,
                    source=str(turn.get("source") or "text"),
                    qid=(str(turn["qid"]) if turn.get("qid") else None),
                )
            )
    else:
        for quote in row.get("recent_utterances") or []:
            if quote:
                s.turns.append(Turn(role="user", text=str(quote)))
    # Rebuild presentation order from turns when older records lack asked_order.
    if not s.asked_order and s.turns:
        from karma.mood_rules import presentation_question_order

        s.asked_order = presentation_question_order(
            s.answers,
            current_qid=s.current_qid,
            turns=s.turns,
        )
    return s


def latest_open_for_patient(patient_id: str | None):
    """This patient's newest unfinished intake, live memory first then stored."""
    from karma.session import SESSIONS

    if not patient_id:
        return None
    live = [
        s
        for s in SESSIONS.values()
        if s.patient_user_id == patient_id and not s.complete and s.turns
    ]
    live.sort(key=lambda s: s.created_at, reverse=True)
    if live:
        return live[0]
    for row in for_patient(patient_id):
        if row.get("complete") or row.get("dropped"):
            continue
        stored = resolve_session(row.get("session_id"))
        if stored and stored.turns and not stored.complete and stored.patient_user_id == patient_id:
            return stored
    return None


def latest_complete_for_patient(patient_id: str | None):
    """Newest finished intake for this patient, if any."""
    from karma.session import SESSIONS

    if not patient_id:
        return None
    live = [
        s
        for s in SESSIONS.values()
        if s.patient_user_id == patient_id and s.complete and is_useful(s)
    ]
    live.sort(key=lambda s: s.created_at, reverse=True)
    if live:
        return live[0]
    for row in for_patient(patient_id):
        if not row.get("complete"):
            continue
        stored = resolve_session(row.get("session_id"))
        if stored and stored.complete and is_useful(stored) and stored.patient_user_id == patient_id:
            return stored
    return None


def patient_intake_status(patient_id: str | None) -> dict[str, Any]:
    open_s = latest_open_for_patient(patient_id)
    complete_s = latest_complete_for_patient(patient_id)
    return {
        "open_session_id": open_s.id if open_s else None,
        "latest_complete_session_id": complete_s.id if complete_s else None,
        "has_open_intake": open_s is not None,
        "has_complete_intake": complete_s is not None,
    }


def resolve_session(session_id: str | None):
    from karma.session import SESSIONS

    if not session_id:
        return None
    live = SESSIONS.get(session_id)
    if live and (is_useful(live) or live.turns):
        return live
    row = for_session(session_id)
    if row and is_useful(rec=row):
        stored = session_from_record(row)
        SESSIONS[stored.id] = stored
        return stored
    calls = for_patient(session_id)
    if calls:
        latest = resolve_session(calls[0].get("session_id"))
        return latest
    return live


def memory_bits(mem: dict[str, Any] | None) -> dict[str, str]:
    mem = mem or {}
    quotes = mem.get("last_quotes") or []
    not_asked = mem.get("not_asked") or []
    follow = mem.get("follow_ups") or []
    labels = []
    for item in not_asked[:3]:
        labels.append(item.get("label") if isinstance(item, dict) else str(item))
    return {
        "quote": str(quotes[0] if quotes else "")[:90],
        "not_asked": ", ".join(x for x in labels if x),
        "follow": str(follow[0] if follow else "")[:90],
        "note": str(mem.get("last_note") or "")[:90],
    }
