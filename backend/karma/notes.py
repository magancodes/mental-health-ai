"""Dated notes, per-patient memory, and intake rows.

Supabase Postgres is the real path (intakes / patient_memory / sign_offs).
The local JSON file is a fallback so a DNS miss does not 502 the demo.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from karma.questions import BY_ID, CORE_REQUIRED, GATES, required_now
from karma.session import Session

STORE = Path(__file__).resolve().parent.parent / "data" / "notes.json"

SHORT = {
    "OPEN": "What's going on",
    "M00": "Mood right now",
    "M01": "Mood vs usual",
    "M03": "How long",
    "D01": "Low mood",
    "D02": "Interest",
    "D04": "Energy",
    "D18": "Safety",
    "B01": "High energy spells",
    "F07": "Daily life",
}

_EMPTY = (None, "", "unknown")


def _label(qid: str) -> str:
    if qid in SHORT:
        return SHORT[qid]
    q = BY_ID.get(qid)
    if q and q.section:
        return q.section.replace("_", " ")
    return qid


def _answered(session: Session, qid: str) -> bool:
    a = session.answers.get(qid)
    return bool(a) and a.get("value") not in _EMPTY


def _compact_answers(session: Session) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for qid, a in session.answers.items():
        if not isinstance(a, dict):
            continue
        val = a.get("value")
        if val in _EMPTY:
            continue
        out[qid] = {"value": val, "confidence": a.get("confidence")}
    return out


def _recent_utterances(session: Session, n: int = 4) -> list[str]:
    texts = [t.text.strip() for t in session.turns if t.role == "user" and (t.text or "").strip()]
    return [t[:240] for t in texts[-n:]]


def _gate_lists(session: Session) -> tuple[list[str], list[str]]:
    covered: list[str] = []
    left: list[str] = []
    for qid in required_now(session.answers):
        if _answered(session, qid):
            covered.append(qid)
        else:
            left.append(qid)
    return covered, left


def progress_payload(session: Session) -> dict[str, Any]:
    covered: list[dict[str, str]] = []
    left: list[dict[str, str]] = []
    for qid in required_now(session.answers):
        row = {"id": qid, "label": _label(qid)}
        a = session.answers.get(qid)
        if a and a.get("value") not in _EMPTY:
            covered.append({**row, "value": str(a.get("value"))[:80]})
        else:
            left.append(row)
    extra = [
        qid
        for qid, a in session.answers.items()
        if qid not in required_now(session.answers) and a.get("value") not in _EMPTY
    ]
    for qid in extra[:6]:
        covered.append({"id": qid, "label": _label(qid), "value": str(session.answers[qid].get("value"))[:80]})
    gate_ids = {qid for qid in list(GATES) + CORE_REQUIRED if qid in BY_ID}
    return {
        "covered": covered,
        "left": left,
        "gates_covered": [r for r in covered if r["id"] in gate_ids],
        "gates_left": [r for r in left if r["id"] in gate_ids],
        "answered_count": len(session.answers),
        "remaining_count": len(left),
        "coverage_pct": session.coverage_pct(),
        "complete": session.complete,
        "note": session.note or "",
        "session_id": session.id,
    }


def build_note(session: Session) -> str:
    bits: list[str] = []
    if session.safety_flags:
        bits.append("Safety: " + ", ".join(session.safety_flags))
    for qid in CORE_REQUIRED:
        a = session.answers.get(qid)
        if not a or a.get("value") in _EMPTY:
            continue
        bits.append(f"{_label(qid)}: {a.get('value')}")
    if not bits:
        said = next((t.text for t in session.turns if t.role == "user"), "")
        if said:
            return f"Patient started talking: {said[:220]}"
        return "Intake opened; nothing useful captured yet."
    left = [qid for qid in required_now(session.answers) if not _answered(session, qid)]
    if left:
        bits.append("Still open: " + ", ".join(_label(q) for q in left[:4]))
    return "; ".join(bits)[:480]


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
    data = _load()
    data["memory"][patient_id] = {**mem, "patient_id": patient_id, "updated_at": time.time()}
    _save(data)


def _record(session: Session) -> dict[str, Any]:
    covered, left = _gate_lists(session)
    from karma.clinical import simple_impression

    dx, findings = simple_impression(session)
    return {
        "session_id": session.id,
        "created_at": session.created_at,
        "updated_at": time.time(),
        "note": session.note or build_note(session),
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
            {"role": t.role, "text": t.text}
            for t in session.turns[-80:]
            if (t.text or "").strip()
        ],
        "current_qid": session.current_qid,
        "coverage_pct": session.coverage_pct(),
        "answered_count": len(session.answers),
        "impression": dx,
        "findings": findings,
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
    except Exception:
        pass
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
    except Exception:
        pass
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
    except Exception:
        rows = []
    if not rows:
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
            row = get_intake(session_id)
            if row:
                return row
    except Exception:
        pass
    return _load()["by_session"].get(session_id)


def memory_for(patient_id: str | None) -> dict[str, Any]:
    if not patient_id:
        return {}
    try:
        from karma.db import db_available, get_memory

        if db_available():
            row = get_memory(patient_id)
            if row:
                return row
    except Exception:
        pass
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
    except Exception:
        rows = []
    if not rows:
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
        latest_id = latest.get("session_id") or latest.get("id")
        calls = [
            {
                "session_id": r.get("session_id") or r.get("id"),
                "when": r.get("created_at"),
                "note": r.get("note") or r.get("intakeNote") or r.get("latest_note") or "",
                "complete": bool(r.get("complete")),
                "coverage_pct": r.get("coverage_pct") or 0,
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
    profiles.sort(key=lambda r: r.get("created_at") or 0, reverse=True)
    return profiles


def save_signoff(payload: dict[str, Any]) -> dict[str, Any]:
    rec = {
        "session_id": payload["session_id"],
        "clinician_id": payload.get("clinician_id"),
        "clinician_name": payload.get("clinician_name"),
        "decision": payload.get("decision"),
        "comment": payload.get("comment") or "",
        "checklist": payload.get("checklist") or [],
        "signed_at": time.time(),
    }
    try:
        from karma.db import db_available, upsert_signoff

        if db_available():
            rec = upsert_signoff(payload)
    except Exception:
        pass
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
            row = get_signoff(session_id)
            if row:
                return row
    except Exception:
        pass
    return _load()["sign_offs"].get(session_id)


def save_annotation(session_id: str, meta: dict[str, Any]) -> dict[str, Any]:
    merged = dict(meta)
    try:
        from karma.db import db_available, patch_intake_meta

        if db_available():
            row = patch_intake_meta(session_id, meta)
            if row:
                return row.get("clinician_meta") or merged
    except Exception:
        pass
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
    s.complete = bool(row.get("complete"))
    s.language_code = row.get("language_code") or "hi-IN"
    s.assigned_to = row.get("assigned_to")
    s.assigned_name = row.get("assigned_name")
    s.patient_user_id = row.get("patient_user_id")
    s.patient_name = row.get("patient_name")
    s.current_qid = row.get("current_qid")
    transcript = row.get("transcript") or []
    if transcript:
        for turn in transcript:
            if not isinstance(turn, dict):
                continue
            role = turn.get("role") or "user"
            text = str(turn.get("text") or "").strip()
            if text:
                s.turns.append(Turn(role=role, text=text))
    else:
        for quote in row.get("recent_utterances") or []:
            if quote:
                s.turns.append(Turn(role="user", text=str(quote)))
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
