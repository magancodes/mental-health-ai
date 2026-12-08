"""Clinical reasoning layer.

Turns a raw interview Session into the structured record the clinician console
renders: ranked differential, criterion-by-criterion evidence, QIDS / YMRS
scaffolding, episode timeline and an explicit list of what could not be
resolved. Nothing here is a diagnosis — every block is framed as provisional
and carries the question IDs it was derived from so a clinician can audit it.

Deterministic scaffolding (coverage, transcript, gaps) is computed in Python.
The judgement calls (which differential leads, what the evidence supports,
episode reconstruction) come from one structured model call, which is then
validated and defaulted so a bad response can never break the console.
"""

from __future__ import annotations

import time
from typing import Any

from karma.azure_client import AzureClient
from karma.mood_rules import build_clinician_cds
from karma.session import Session

try:  # the expanded PDF-derived bank, when present
    from karma.inventory import INVENTORY

    _HAS_INVENTORY = True
except Exception:  # noqa: BLE001
    INVENTORY = []
    _HAS_INVENTORY = False

from karma.questions import BY_ID as CORE_BY_ID, is_positive

# Flip this to restore the full differential / evidence / scales formulation.


def _session_safety_trigger(session: Session) -> dict[str, Any]:
    return {
        "qid": getattr(session, "safety_trigger_qid", "") or "",
        "question": getattr(session, "safety_trigger_question", "") or "",
        "response": getattr(session, "safety_trigger_response", "") or "",
        "evidence": getattr(session, "safety_trigger_evidence", "") or "",
        "reason": getattr(session, "safety_trigger_reason", "") or "",
    }


def cds_from_session(
    session: Session,
    *,
    safety_trigger: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build CDS with trail ordered as questions were shown to the patient."""
    return build_clinician_cds(
        session.answers,
        patient_age=session.patient_age,
        safety_disposition=session.safety_disposition,
        mood_route_version=session.mood_route_version,
        causality_reviews=session.causality_reviews,
        safety_trigger=safety_trigger
        if safety_trigger is not None
        else _session_safety_trigger(session),
        asked_order=list(getattr(session, "asked_order", None) or []),
        current_qid=session.current_qid,
        turns=session.turns,
    )


def _item_text(qid: str) -> str:
    if _HAS_INVENTORY:
        for it in INVENTORY:
            if it.id == qid:
                return it.text
    q = CORE_BY_ID.get(qid)
    return q.text if q else qid


def _answer_val(session: Session, qid: str) -> str | None:
    a = session.answers.get(qid) or {}
    val = a.get("value")
    if val in (None, "", "unknown"):
        return None
    return str(val).strip()


def simple_impression(session: Session) -> tuple[str, str]:
    """Working label for caseload / headers — prefers Mood MVP rule-engine primary."""
    from karma.mood_rules import _DIRECTION_LABELS

    formulation=(session.diagnosis_report or {}).get("consolidated_formulation") or {}
    if formulation.get("includes_menstrual_finding") and session.safety_disposition != "urgent_stop" and not session.safety_triggered:
        return formulation["summary"], "Consolidated provisional screening findings — clinician verification required."
    if session.diagnosis and session.diagnosis != "None":
        dx = _DIRECTION_LABELS.get(session.diagnosis, session.diagnosis)
        if session.diagnosis == "Bipolar II" and (session.diagnosis_report or {}).get("episode_classification"):
            dx = session.diagnosis_report["diagnosis_label"]
        if ((session.diagnosis_report or {}).get("anxious_distress") or {}).get("status") == "supported":
            dx = session.diagnosis_report["diagnosis_label"]
        if ((session.diagnosis_report or {}).get("mixed_features") or {}).get("status") == "supported":
            dx = session.diagnosis_report["diagnosis_label"]
        findings = session.diagnosis_report.get("disclaimer") if session.diagnosis_report else ""
        if not findings:
            findings = "Provisional Mood MVP screening result — clinician verification required."
        return dx, findings[:360]

    # Derive provisional direction from structured answers without waiting for
    # the clinician to open the full record (which only then fills RECORD_CACHE).
    try:
        enough = bool(
            session.complete
            or session.mvp_complete()
            or len(session.answers) >= 6
        )
        if enough and session.answers:
            report = session.diagnosis_report or session.mood_assessment()
            primary = (report or {}).get("primary") or (report or {}).get("engine_key")
            if primary and primary not in {"None", "", None}:
                engine_key = (report or {}).get("engine_key") or primary
                dx = _DIRECTION_LABELS.get(
                    engine_key, _DIRECTION_LABELS.get(primary, primary)
                )
                findings = (report or {}).get("disclaimer") or (
                    "Provisional Mood MVP screening result — clinician verification required."
                )
                return dx, str(findings)[:360]
    except Exception:
        pass

    # Fall back to lightweight heuristics while the interview is still open.
    open_ = _answer_val(session, "OPEN") or _answer_val(session, "M00")
    m03 = _answer_val(session, "M03")
    d01 = _answer_val(session, "D01")
    d02 = _answer_val(session, "D02")
    b01 = _answer_val(session, "B01")
    f07 = _answer_val(session, "F07")
    d18 = _answer_val(session, "D18")

    if session.safety_flags or (d18 and is_positive(d18)):
        dx = "Safety concern"
    elif b01 and is_positive(b01) and d01 and is_positive(d01):
        dx = "Depressive symptoms, possible bipolar history"
    elif b01 and is_positive(b01):
        dx = "Possible bipolar / activation history"
    elif d01 and is_positive(d01):
        dx = "Depressive presentation"
    elif open_:
        dx = "Mood intake"
    else:
        dx = "Intake in progress"

    parts: list[str] = []
    if open_:
        parts.append(open_.rstrip(".")[:180])
    if m03:
        parts.append(f"Going on {m03}")
    if d02 and is_positive(d02):
        parts.append("Interest is down")
    if f07:
        parts.append(f"Daily life: {f07[:100]}")
    findings = ". ".join(parts)
    if findings and not findings.endswith("."):
        findings += "."
    if not findings:
        findings = "Not enough answered yet for a short finding."
    if len(findings) > 360:
        findings = findings[:357] + "…"
    return dx, findings


def impression_from_stored(
    answers: dict[str, Any] | None,
    flags: list[str] | None = None,
    *,
    diagnosis: str | None = None,
    diagnosis_report: dict[str, Any] | None = None,
    complete: bool = False,
) -> tuple[str, str]:
    session = Session()
    session.answers = answers or {}
    session.safety_flags = list(flags or [])
    session.diagnosis = diagnosis
    session.diagnosis_report = diagnosis_report
    session.complete = bool(complete)
    return simple_impression(session)


def _answer_lines(session: Session) -> str:
    rows = []
    for qid, a in session.answers.items():
        val = a.get("value")
        if val in (None, "", "unknown"):
            continue
        rows.append(f"- {qid} ({_item_text(qid)}): {val}")
    return "\n".join(rows) or "(no structured answers extracted yet)"


def _transcript_lines(session: Session) -> str:
    return "\n".join(f"{t.role}: {t.text}" for t in session.turns) or "(empty)"


# Legacy formulation prompt; the live record below is built deterministically.
RECORD_SCHEMA_PROMPT = """You explain a deterministic mood screening assessment to a clinician.

You are given a screening interview: the free conversation transcript plus the
structured answers extracted from it. Produce a clinician-facing provisional
formulation. You are NOT diagnosing — you are ranking what the record supports
and, just as importantly, naming what it does not.

Hard rules:
- Ground every claim in what the patient actually said. Quote their own words in
  the "what" / "text" fields where you can.
- Cite question IDs in every refs array. Only cite IDs that appear in the answers
  given to you. Never invent an ID.
- If a criterion was never asked, its status is "grey" / not established — that is
  a gap, NOT a negative. Say so.
- Depression cannot be finalised as unipolar unless lifetime activation was
  screened. If it was not screened, the bipolar pathway stays open.
- Prefer fewer, well-supported differentials over a long speculative list.
- Preserve the supplied engine criteria, counts, assessment status and gaps.
  Unknown is not absent. B22 is selected-period psychosis; lifetime experiences
  do not establish current psychosis. Outside-mood experiences raise a
  consideration, not a spectrum diagnosis. Exposure is not causation, and
  contributors are scoped to the assessed period. D18 denial does not prove safety.

Return JSON only, exactly this shape:
{
  "direction": "one sentence, max 30 words, the leading clinical direction and what is unresolved",
  "safety": {
    "level": "red" | "amber" | "clear",
    "headline": "one line — the risk in plain clinical language, or 'No safety gate opened' if clear",
    "body": "2-4 sentences: what was reported, protective factors, whether they can stay safe, what is unknown",
    "refs": ["SR01 yes", "D18 yes"]
  },
  "differential": [
    {
      "rank": 1,
      "name": "engine-supported provisional name; no unassessed episode specifier",
      "note": "why this ranks here and what would move it",
      "anchors": 0-5,
      "for":     {"text": "...", "refs": ["D01"]},
      "against": {"text": "...", "refs": ["B20 no"]},
      "missing": {"text": "...", "refs": ["B04 unsure"]}
    }
  ],
  "ruledOut": [{"tone": "green"|"amber", "label": "Cleared"|"Open", "text": "what was excluded and on what basis"}],
  "evidence": [
    {"c": "criterion name", "s": "green"|"amber"|"red"|"grey",
     "sl": "Established"|"Partial"|"Not established"|"Established, risk"|"Specifier met",
     "w": "what the patient said, their words where possible",
     "r": ["D01"], "strong": false}
  ],
  "qids": {
    "total": 0-27 or null,
    "band": "Minimal"|"Mild"|"Moderate"|"Severe"|"Very severe"|"Not scorable",
    "domains": [{"name": "Sleep", "score": 0-3 or null, "note": "Unclear", "alarm": false}]
  },
  "ymrsHeld": [{"d": "domain", "r": "the answer that touches it"}],
  "timeline": {
    "episodes": [{"age": 34, "kind": "low"|"high", "months": 1.5, "days": 5,
                  "severity": 0.0-1.0, "current": false, "uncertain": false,
                  "label": "now", "risk": "attempt"}],
    "onsetOrder": [{"when": "week 1", "pct": 22, "what": "Broken sleep", "alarm": false}]
  }
}

Notes on the fields:
- qids.total: only score domains the patient actually answered. If fewer than 5
  domains are answerable, set total null and band "Not scorable".
- qids.domains: use the QIDS domains — Sleep, Sad mood, Interest, Appetite/weight,
  Concentration, Self view, Suicidal thoughts, Energy, Psychomotor. score null +
  note "Unclear" when not established. alarm true only for suicidal thoughts > 0.
- ymrsHeld: items the record touches but which need clinician rating. Empty list
  if no activation was reported at all.
- timeline.episodes: reconstruct from what they said about duration and past
  periods. "age" is their age at that episode. Use months for depressive stretches
  and days for activation. Mark current true only when explicit timing supports it;
  missing timing is uncertain. M03 cannot date a different assessed period.
  If only the current episode is known, return just that one.
- timeline.onsetOrder: the order symptoms appeared within the current episode, pct
  is position along the episode 0-100. Empty list if they gave no sequence.
"""


def _fallback_record(session: Session, reason: str = "") -> dict[str, Any]:
    """Never let the console render nothing."""
    gaps = session.core_gaps()
    dx, findings = simple_impression(session)
    return {
        "direction": dx,
        "safety": {
            "level": "red" if session.safety_flags else "clear",
            "headline": (
                "Safety signal raised during intake — review before routine closure"
                if session.safety_flags
                else "No safety gate opened"
            ),
            "body": (
                "Flags: " + ", ".join(session.safety_flags)
                if session.safety_flags
                else "The patient did not report thoughts of self-harm in what was asked so far."
            ),
            "refs": [
                f"{k} {a.get('value')}"
                for k, a in session.answers.items()
                if k == "D18" or k.startswith("SR")
            ],
        },
        "differential": [],
        "ruledOut": [],
        "evidence": [],
        "qids": {"total": None, "band": "Not scorable", "domains": []},
        "ymrsHeld": [],
        "timeline": {"episodes": [], "onsetOrder": []},
        "unresolved": [{"code": g, "text": _item_text(g)} for g in gaps],
        "transcript": build_transcript_rows(session),
        "impression": dx,
        "findings": findings,
        "degraded": True,
        "degraded_reason": reason,
    }


def _clean_differential(raw: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, d in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(d, dict) or not d.get("name"):
            continue
        for key in ("for", "against", "missing"):
            col = d.get(key) if isinstance(d.get(key), dict) else {}
            col.setdefault("text", "")
            if not isinstance(col.get("refs"), list):
                col["refs"] = []
            d[key] = col
        try:
            d["anchors"] = max(0, min(5, int(d.get("anchors") or 0)))
        except Exception:  # noqa: BLE001
            d["anchors"] = 0
        d["rank"] = i + 1
        d["note"] = str(d.get("note") or "")
        out.append(d)
    return out[:4]


def _clean_evidence(raw: Any) -> list[dict[str, Any]]:
    ok_s = {"green", "amber", "red", "grey"}
    out = []
    for e in raw if isinstance(raw, list) else []:
        if not isinstance(e, dict) or not e.get("c"):
            continue
        out.append(
            {
                "c": str(e.get("c")),
                "s": e.get("s") if e.get("s") in ok_s else "grey",
                "sl": str(e.get("sl") or "Not established"),
                "w": str(e.get("w") or ""),
                "r": e.get("r") if isinstance(e.get("r"), list) else [],
                "strong": bool(e.get("strong")),
            }
        )
    return out


def _clean_qids(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"total": None, "band": "Not scorable", "domains": []}
    domains = []
    for d in raw.get("domains") if isinstance(raw.get("domains"), list) else []:
        if not isinstance(d, dict) or not d.get("name"):
            continue
        score = d.get("score")
        if score is not None:
            try:
                score = max(0, min(3, int(score)))
            except Exception:  # noqa: BLE001
                score = None
        domains.append(
            {
                "name": str(d["name"]),
                "score": score,
                "note": str(d.get("note") or "") or None,
                "alarm": bool(d.get("alarm")),
            }
        )
    total = raw.get("total")
    if total is not None:
        try:
            total = max(0, min(27, int(total)))
        except Exception:  # noqa: BLE001
            total = None
    return {
        "total": total,
        "band": str(raw.get("band") or ("Not scorable" if total is None else "")),
        "domains": domains,
    }


def _clean_timeline(raw: Any) -> dict[str, Any]:
    tl = raw if isinstance(raw, dict) else {}
    eps = []
    for e in tl.get("episodes") if isinstance(tl.get("episodes"), list) else []:
        if not isinstance(e, dict) or e.get("kind") not in ("low", "high"):
            continue
        try:
            sev = float(e.get("severity") or 0.5)
        except Exception:  # noqa: BLE001
            sev = 0.5
        ep: dict[str, Any] = {"kind": e["kind"], "severity": max(0.05, min(1.0, sev))}
        for k in ("age", "months", "days"):
            if e.get(k) is not None:
                try:
                    ep[k] = float(e[k])
                except Exception:  # noqa: BLE001
                    pass
        for k in ("current", "uncertain"):
            if e.get(k):
                ep[k] = True
        for k in ("label", "risk"):
            if e.get(k):
                ep[k] = str(e[k])
        eps.append(ep)
    order = []
    for o in tl.get("onsetOrder") if isinstance(tl.get("onsetOrder"), list) else []:
        if not isinstance(o, dict) or not o.get("what"):
            continue
        try:
            pct = max(0, min(100, int(o.get("pct") or 0)))
        except Exception:  # noqa: BLE001
            pct = 0
        order.append(
            {
                "when": str(o.get("when") or ""),
                "pct": pct,
                "what": str(o["what"]),
                "alarm": bool(o.get("alarm")),
            }
        )
    return {"episodes": eps, "onsetOrder": order}


def build_transcript_rows(session: Session) -> list[dict[str, Any]]:
    """MVP interview rows for the legacy transcript shape (qid / q / a)."""
    from karma.mood_rules import build_interview_trail

    trail = build_interview_trail(
        session.answers,
        report={**(session.diagnosis_report or session.mood_assessment()),
                "mood_route_version": session.mood_route_version},
        safety_trigger=_session_safety_trigger(session),
        asked_order=list(getattr(session, "asked_order", None) or []),
        current_qid=session.current_qid,
        turns=session.turns,
    )
    rows = []
    for item in trail:
        pending = bool(item.get("pending"))
        note = None
        if pending:
            note = {"t": "amber", "l": "Not answered"}
        elif item.get("tone") == "safety":
            note = {"t": "red", "l": "Risk"}
        elif item.get("tone") == "gate":
            note = {"t": "amber", "l": "Gate"}
        rows.append(
            {
                "id": item.get("question_id"),
                "q": item.get("question") or item.get("question_id"),
                "a": ""
                if pending
                else str(
                    item.get("patient_said")
                    or item.get("stored_value")
                    or ""
                ),
                "pending": pending,
                "m": "Normalize" if not pending else "",
                "note": note,
                "row": "red" if note and note.get("t") == "red" else ("amber" if pending else None),
                "stored_value": item.get("stored_value"),
                "evidence": item.get("evidence"),
                "decisions": item.get("decisions") or [],
                "tone": item.get("tone"),
                "block": item.get("block"),
                "feature_label": item.get("feature_label"),
            }
        )
    return rows


def build_chat_log(session: Session) -> list[dict[str, Any]]:
    """Full turn-by-turn conversation in the order shown to the patient."""
    indexed: list[tuple[int, Any]] = list(enumerate(session.turns or []))
    # Stable chronological order: timestamp first, original index as tie-break.
    indexed.sort(
        key=lambda pair: (
            float(getattr(pair[1], "ts", None) or 0.0),
            pair[0],
        )
    )
    out: list[dict[str, Any]] = []
    for _, t in indexed:
        text = (t.text or "").strip()
        if not text:
            continue
        out.append(
            {
                "role": t.role,
                "text": text,
                "source": getattr(t, "source", "text") or "text",
                "ts": getattr(t, "ts", None),
                "qid": getattr(t, "qid", None),
            }
        )
    return out


def backfill_answer_evidence_from_transcript(session: Session) -> int:
    """Recover only explicitly linked quotes, before any clinician review.

    Truncated/legacy transcripts cannot safely be zipped to unanswered quotes.
    Once reviewed, the structured evidence must remain unchanged on reads.
    """
    from karma.mood_mvp_questions import MVP_QUESTIONS, patient_facing_text

    if session.causality_reviews:
        return 0

    filled = 0
    # Duplicate question IDs may represent clarifications or corrected replies;
    # only an unambiguous single linked turn is recoverable automatically.
    linked = {}
    for turn in session.turns:
        if turn.role == "user" and turn.qid in MVP_QUESTIONS and (turn.text or "").strip():
            linked.setdefault(turn.qid, []).append(turn.text.strip())
    for qid, texts in linked.items():
        payload = session.answers.get(qid)
        if len(texts) != 1 or not isinstance(payload, dict) or payload.get("value") in (None, "", "unknown") or payload.get("evidence") or payload.get("raw"):
            continue
        raw = texts[0][:400]
        payload["raw"] = raw
        # Short replies are themselves the evidence; longer ones keep a short span.
        payload["evidence"] = raw if len(raw) <= 160 else raw[:160].rstrip() + "…"
        if not payload.get("asked") and qid in MVP_QUESTIONS:
            payload["asked"] = patient_facing_text(qid)
        if not payload.get("feature") and qid in MVP_QUESTIONS:
            payload["feature"] = MVP_QUESTIONS[qid].feature
        filled += 1
    return filled


LANG_LABEL = {
    "hi-IN": "Hindi", "bn-IN": "Bengali", "ta-IN": "Tamil", "te-IN": "Telugu",
    "mr-IN": "Marathi", "gu-IN": "Gujarati", "kn-IN": "Kannada", "ml-IN": "Malayalam",
    "pa-IN": "Punjabi", "od-IN": "Odia", "en-IN": "English", "as-IN": "Assamese",
    "ur-IN": "Urdu", "ne-IN": "Nepali", "kok-IN": "Konkani", "ks-IN": "Kashmiri",
    "sd-IN": "Sindhi", "sa-IN": "Sanskrit", "sat-IN": "Santali", "mni-IN": "Manipuri",
    "brx-IN": "Bodo", "mai-IN": "Maithili", "doi-IN": "Dogri", "unknown": "Auto-detected",
}


def journal_topic(session: Session) -> str:
    """Short label for the patient journal — sections that actually got an answer."""
    labels: list[str] = []
    for qid, a in session.answers.items():
        if (a or {}).get("value") in (None, "", "unknown"):
            continue
        q = CORE_BY_ID.get(qid)
        section = (q.section if q else "").replace("_", " ").strip()
        if section and section not in labels:
            labels.append(section)
        if len(labels) >= 3:
            break
    return ", ".join(labels) if labels else "How you have been feeling"


def patient_header(session: Session, record: dict[str, Any] | None = None) -> dict[str, Any]:
    """The identity + status block the console rail and caseload row need."""
    coverage = session.coverage_pct()
    flags = {str(s).lower() for s in session.safety_flags}
    safety_triggered = bool(
        session.safety_triggered or "safety_triggered" in flags
    )
    urgent = bool(
        safety_triggered
        or flags & {"suicidality", "violence", "psychosis"}
    )
    turns = sum(1 for t in session.turns if t.role == "user")

    dx, findings = simple_impression(session)
    disposition = getattr(session, "safety_disposition", None)
    sr13_detail = getattr(session, "safety_sr13_detail", None)
    if disposition == "urgent_stop" or session.diagnosis == "Safety urgent":
        dx = "Safety urgent"
        findings = (
            "Patient cannot confirm they can keep themselves safe right now (SR13=no)."
            if sr13_detail == "no"
            else (
                "Patient was unsure they can keep themselves safe right now (SR13=uncertain)."
                if sr13_detail == "uncertain"
                else "Keep-safe not confirmed after suicide-risk ladder (SR13) — urgent follow-up."
            )
        )
        safety_triggered = True
        urgent = True
    elif safety_triggered or disposition == "continue":
        # SR13=yes continues the interview but still surfaces Safety triggered.
        safety_triggered = True
        if not session.complete:
            dx = "Safety triggered"
            findings = (
                session.safety_trigger_evidence
                or session.safety_trigger_reason
                or "Safety ladder completed — patient endorsed keep-safe; interview continuing."
            )
        elif session.diagnosis and session.diagnosis not in {
            "None",
            "Safety triggered",
            "Safety urgent",
        }:
            # Keep mood primary when complete; safety badge still shows triggered.
            pass
        else:
            dx = dx if dx and dx != "Intake in progress" else "Safety triggered"
            findings = findings or (
                "Safety ladder completed — patient endorsed keep-safe."
            )

    if session.complete:
        intake = {"label": "Complete", "tone": "green"}
    elif coverage >= 50:
        intake = {"label": f"{int(coverage)} percent", "tone": "amber"}
    else:
        intake = {"label": "In progress", "tone": "amber"}

    sources = {t.source for t in session.turns if t.role == "user"}
    how = " and ".join(sorted(s for s in sources if s in ("voice", "text"))) or "chat"
    note = session.note or (
        f"Intake {'finished' if session.complete else 'in progress'} — "
        f"{len(session.answers)} answers across {turns} exchanges, {how}."
    )

    history: list[dict[str, Any]] = []
    notes: list[dict[str, Any]] = []
    try:
        from karma.notes import for_patient, is_useful

        stored = for_patient(session.patient_user_id)
        for row in stored:
            if not is_useful(rec=row):
                continue
            call_dx = row.get("impression") or ""
            if not call_dx:
                try:
                    call_dx, _ = impression_from_stored(
                        row.get("answers"),
                        row.get("safety_flags"),
                        diagnosis=row.get("diagnosis"),
                        complete=bool(row.get("complete")),
                    )
                except Exception:
                    call_dx = ""
            item = {
                "session_id": row.get("session_id"),
                "when": row.get("created_at"),
                "title": time.strftime("%d %b %Y", time.localtime(row.get("created_at") or 0)),
                "note": row.get("note") or "",
                "complete": row.get("complete"),
                "impression": call_dx,
                "coverage_pct": row.get("coverage_pct") or 0,
            }
            notes.append(item)
            if row.get("session_id") != session.id:
                history.append(item)
    except Exception:
        pass

    if not any(n.get("session_id") == session.id for n in notes):
        notes.insert(
            0,
            {
                "session_id": session.id,
                "when": session.created_at,
                "title": time.strftime("%d %b %Y", time.localtime(session.created_at or time.time())),
                "note": note,
                "complete": session.complete,
                "impression": dx,
                "coverage_pct": coverage,
            },
        )
    else:
        for n in notes:
            if n.get("session_id") == session.id and not n.get("impression"):
                n["impression"] = dx

    if disposition == "urgent_stop" or session.diagnosis == "Safety urgent":
        safety_label = "Safety urgent"
    elif safety_triggered or disposition == "continue":
        safety_label = "Safety triggered"
    elif urgent:
        flag = next(iter(flags & {"suicidality", "violence", "psychosis"}))
        safety_label = {
            "suicidality": "Suicide gate",
            "violence": "Violence gate",
            "psychosis": "Psychosis gate",
        }[flag]
    elif session.safety_flags:
        safety_label = "Flagged"
    else:
        safety_label = "Clear"

    scales: list[dict[str, str]] = []
    if record:
        q = record.get("qids") or {}
        if q.get("total") is not None:
            scales.append({"label": f"QIDS {q['total']}", "tone": "lime"})
        else:
            scales.append({"label": "Not scored", "tone": "grey"})
        if record.get("ymrsHeld"):
            scales.append({"label": "YMRS to verify", "tone": "amber"})

    return {
        "id": session.id,
        "name": session.patient_name or f"Intake {session.id[:6]}",
        "age": session.patient_age,
        "sex": session.patient_sex,
        "mrn": session.id[:4].upper(),
        "language": LANG_LABEL.get(session.language_code, session.language_code),
        "appointment": session.appointment or "unscheduled",
        "safety": "red" if urgent else "clear",
        "safetyLabel": safety_label,
        "safety_triggered": safety_triggered,
        "immediate_attention": urgent,
        "direction": (record or {}).get("impression")
        or (record or {}).get("direction")
        or dx,
        "scales": scales,
        "intake": intake,
        "intakeNote": note,
        "coverage_pct": coverage,
        "complete": session.complete,
        "history": history,
        "notes": notes,
        "calls": notes,
        "call_count": len(notes),
        "impression": (record or {}).get("impression") or dx,
        "findings": (record or {}).get("findings") or findings,
        "created_at": session.created_at,
        "assigned_to": session.assigned_to,
        "assigned_name": session.assigned_name,
        "patient_user_id": session.patient_user_id,
    }


async def build_clinical_record(client: AzureClient, session: Session) -> dict[str, Any]:
    """The full provisional formulation for one session."""
    # Establish a single evidence snapshot before calculating diagnosis, hashes
    # and all the derived clinician views. Never enrich reviewed evidence here.
    backfill_answer_evidence_from_transcript(session)
    # The deterministic result must reflect current evidence and clinician
    # causality review, rather than a persisted pre-exclusion-policy label.
    if session.answers:
        session.finalize_diagnosis()
    user_turns = sum(1 for t in session.turns if t.role == "user")
    if user_turns == 0:
        rec = _fallback_record(session, "no patient turns yet")
        rec["degraded"] = False
        rec["degraded_reason"] = ""
        rec["transcript"] = build_transcript_rows(session)
        try:
            cds = cds_from_session(session)
            rec["mvp_cds"] = cds
            rec["differential"] = [{"rank": item["priority"], "name": item["diagnosis"], "note": item["reason"], "status": item["status"]} for item in cds.get("differential") or []]
            rec["interview_trail"] = cds.get("interview_trail") or []
        except Exception:
            rec["mvp_cds"] = None
        return rec

    prompt = (
        f"Transcript:\n{_transcript_lines(session)}\n\n"
        f"Structured answers extracted:\n{_answer_lines(session)}\n\n"
        f"Safety flags raised: {session.safety_flags or 'none'}\n"
        f"Interview complete: {session.complete}\n"
        f"Required core/pathway items still unanswered: {session.core_gaps() or 'none'}\n\n"
        "Produce the clinical record JSON now."
    )

    # Ensure rule-engine state is current even if finalize was skipped mid-session.
    if not session.diagnosis_report or not session.complete:
        try:
            session.update_clinical_state()
        except Exception:
            pass
        if session.mvp_complete() and not session.diagnosis:
            try:
                session.finalize_diagnosis()
            except Exception:
                pass

    safety_trigger = _session_safety_trigger(session)
    cds = cds_from_session(session, safety_trigger=safety_trigger)
    # Prefer stored primary when interview already finalized.
    if session.diagnosis and session.diagnosis != "None":
        from karma.mood_rules import _DIRECTION_LABELS, _ENGINE_RESULTS

        cds["primary"] = session.diagnosis
        engine_key = (session.diagnosis_report or {}).get("engine_key") or session.diagnosis
        cds["engine_key"] = engine_key
        cds["engine_result"] = (session.diagnosis_report or {}).get(
            "engine_result"
        ) or _ENGINE_RESULTS.get(engine_key, cds.get("engine_result"))
        cds["direction"] = _DIRECTION_LABELS.get(
            engine_key, _DIRECTION_LABELS.get(session.diagnosis, session.diagnosis)
        )

    # AI rationale only after every Mood MVP route item is answered.
    route_done = bool(session.mvp_complete()) and float(cds.get("completeness_pct") or 0) >= 100.0
    if route_done:
        try:
            from karma.notes import _rationale_needs_refresh, write_cds_ai_rationale

            if _rationale_needs_refresh(session.cds_ai_rationale, session):
                await write_cds_ai_rationale(client, session)
                try:
                    from karma.notes import refresh_and_save

                    refresh_and_save(session)
                except Exception:
                    pass
        except Exception as exc:  # noqa: BLE001
            print(f"cds ai rationale (record) failed: {exc}")
        if session.cds_ai_rationale:
            cds["ai_rationale"] = session.cds_ai_rationale
    else:
        # Never surface a stale rationale while the intake is still in progress.
        cds.pop("ai_rationale", None)

    rec = _fallback_record(session)
    rec["degraded"] = False
    rec["degraded_reason"] = ""
    rec["transcript"] = build_transcript_rows(session)
    rec["interview_trail"] = cds.get("interview_trail") or []
    rec["chat_log"] = build_chat_log(session)
    rec["impression"] = cds.get("direction") or rec.get("impression")
    rec["findings"] = cds.get("current_state") or rec.get("findings")
    rec["direction"] = cds.get("direction") or rec.get("direction")
    trigger = (cds.get("safety") or {}).get("trigger") or {}
    trigger_bits = []
    if trigger.get("qid"):
        trigger_bits.append(f"Triggered on {trigger['qid']}")
    if trigger.get("response"):
        trigger_bits.append(f"Patient said: “{trigger['response']}”")
    if trigger.get("d18_skipped"):
        trigger_bits.append("D18 skipped after early safety scan")
    rec["safety"] = {
        "level": cds["safety"]["level"],
        "headline": cds["safety"]["headline"],
        "body": (
            f"Death/self-harm thoughts (D18): {cds['safety']['ideation']}. "
            f"Acute safety escalation: {cds['safety']['escalation']}."
            + ((" " + " · ".join(trigger_bits)) if trigger_bits else "")
        ),
        "refs": rec["safety"].get("refs") or [],
        "trigger": trigger,
    }
    rec["unresolved"] = [
        {"code": f"U{i+1}", "text": text} for i, text in enumerate(cds.get("unresolved") or [])
    ]
    # Criterion table for the Evidence tab — derived from domain matrix + quotes.
    evidence_rows = []
    for d in (cds.get("mde") or {}).get("domains") or []:
        status = d.get("status")
        if status == "present":
            s, sl = "green", "Present"
        elif status == "absent":
            s, sl = "grey", "Absent"
        elif status == "uncertain":
            s, sl = "amber", "Uncertain"
        else:
            s, sl = "amber", "Not assessed"
        evidence_rows.append(
            {
                "c": d.get("label") or d.get("id"),
                "s": s,
                "sl": sl,
                "w": " · ".join(d.get("quotes") or []) or "",
                "r": d.get("question_ids") or [],
                "strong": status == "present",
            }
        )
    for e in cds.get("evidence") or []:
        # Extra non-domain quotes (entry, function, rule-outs) already covered in findings.
        if e.get("question_id") in {r for row in evidence_rows for r in (row.get("r") or [])}:
            continue
    rec["evidence"] = evidence_rows
    rec["mvp_cds"] = cds
    rec["differential"] = [{"rank": item["priority"], "name": item["diagnosis"], "note": item["reason"], "status": item["status"]} for item in cds.get("differential") or []]
    rec["diagnosis"] = session.diagnosis or cds.get("primary")
    return rec
