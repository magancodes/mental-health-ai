from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from karma.questions import BY_ID, CORE_REQUIRED, opened_pathway_gates
from karma.session import Session


def _val(session: Session, qid: str) -> Any:
    a = session.answers.get(qid) or {}
    return a.get("value")


def _yn(v: Any) -> str:
    if v is None or v == "" or v == "unknown":
        return "Not established"
    s = str(v).strip().lower()
    if s in ("yes", "true", "y", "positive"):
        return "Yes"
    if s in ("no", "false", "n", "negative"):
        return "No"
    if s in ("maybe", "unsure", "possible"):
        return "Uncertain"
    return str(v)


def build_doctor_packet(session: Session) -> dict[str, Any]:
    """Clinician-facing pre-consult packet — not a diagnosis."""
    gaps = session.core_gaps()
    answered = [
        {
            "id": qid,
            "question": BY_ID[qid].text if qid in BY_ID else qid,
            "section": BY_ID[qid].section if qid in BY_ID else "",
            "answer": session.answers[qid].get("value"),
            "confidence": session.answers[qid].get("confidence"),
            "note": session.answers[qid].get("note"),
        }
        for qid in session.answers
        if qid in BY_ID
    ]
    answered.sort(key=lambda r: list(BY_ID.keys()).index(r["id"]) if r["id"] in BY_ID else 999)

    depression_pos = any(
        _yn(_val(session, q)).startswith("Y") for q in ("G1", "G2", "D01", "D02")
    )
    bipolar_pos = any(
        _yn(_val(session, q)).startswith("Y") or _yn(_val(session, q)) == "Uncertain"
        for q in ("G3", "G4", "B01")
    )

    differential_hints: list[str] = []
    if depression_pos and not bipolar_pos:
        differential_hints.append(
            "Depressive symptoms present; lifetime activation not clearly established — "
            "do not finalize unipolar depression until bipolar pathway reviewed."
        )
    if depression_pos and bipolar_pos:
        differential_hints.append(
            "Depressive + possible lifetime/current activation — consider bipolar spectrum vs MDD with careful lifetime screen."
        )
    if _yn(_val(session, "D09")).lower().find("energy") >= 0 or str(_val(session, "B02")).lower() in ("yes", "true"):
        differential_hints.append("Decreased need for sleep without fatigue suggested — strong bipolar discriminator.")
    if session.safety_flags:
        differential_hints.append("Safety signals flagged — prioritise risk review before routine diagnostic closure.")

    narrative = _val(session, "OPEN") or ""
    if not narrative:
        # stitch early user turns
        narrative = " ".join(t.text for t in session.turns if t.role == "user")[:1200]

    packet = {
        "title": "Karmaa — Pre-Consultation Mood Screening Packet",
        "disclaimer": (
            "Screening aid for clinician review only. Not a diagnosis. "
            "QIDS/YMRS require clinician verification per Karmaa clinical governance."
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "session_id": session.id,
        "patient_narrative": narrative,
        "safety": {
            "flags": session.safety_flags,
            "D18_death_wish_gate": _yn(_val(session, "D18")),
            "SR_items": {
                qid: _yn(_val(session, qid))
                for qid in ("SR01", "SR02", "SR03", "SR04", "SR05", "SR12", "SR13")
                if qid in session.answers
            },
            "psychosis_gate": _yn(_val(session, "P01") or _val(session, "B22")),
            "immediate_action_needed": bool(
                set(session.safety_flags) & {"suicidality", "violence", "psychosis"}
            )
            or str(_val(session, "SR04")).lower() in ("yes", "true")
            or str(_val(session, "SR13")).lower() in ("no", "false"),
        },
        "mood_gate": {qid: _yn(_val(session, qid)) for qid in ("G1", "G2", "G3", "G4", "M00", "M01", "M03")},
        "depression_screen": {
            qid: _yn(_val(session, qid))
            for qid in ("D01", "D02", "D03", "D04", "D10", "D12", "D14", "D19", "D20")
        },
        "bipolar_screen": {
            qid: _yn(_val(session, qid))
            for qid in ("B01", "B02", "B03", "B04", "B05", "B07", "B08", "B09", "B13", "B20", "B21", "B22", "MX01")
        },
        "function": {qid: _yn(_val(session, qid)) for qid in ("F01", "F02", "F07")},
        "rule_outs": {
            "substances": _yn(_val(session, "SUB01")),
            "medications": _yn(_val(session, "MED01")),
            "medical": _yn(_val(session, "MEDC02")),
            "pmdd_screen": _yn(_val(session, "PM01")),
            "family_mood_cluster": _yn(_val(session, "FH01")),
            "family_suicide": _yn(_val(session, "FH08")),
        },
        "pathway_suggestion": {
            "depression_screen_positive": depression_pos,
            "bipolar_screen_positive_or_uncertain": bipolar_pos,
            "next_scales": (
                (["QIDS-SR"] if depression_pos else [])
                + (["YMRS (clinician-rated)"] if bipolar_pos else [])
            ),
            "differential_hints": differential_hints,
        },
        "questionnaire_completion": {
            "core_required_ids": CORE_REQUIRED,
            "required_now_ids": session.required_ids(),
            "active_pathways": opened_pathway_gates(session.answers),
            "answered_count": len(session.answers),
            "unresolved_gaps": [
                {"id": g, "question": BY_ID[g].text if g in BY_ID else g} for g in gaps
            ],
            "coverage_note": (
                "Incomplete assessment is acceptable; show unresolved criteria to clinician "
                "rather than forcing a definitive provisional diagnosis."
            ),
        },
        "routing_audit": session.routing_log,
        "full_answer_table": answered,
        "transcript": [
            {"role": t.role, "text": t.text, "source": t.source, "ts": t.ts} for t in session.turns
        ],
    }
    return packet


def packet_markdown(packet: dict[str, Any]) -> str:
    lines = [
        f"# {packet['title']}",
        "",
        f"_{packet['disclaimer']}_",
        "",
        f"**Generated:** {packet['generated_at']}  ",
        f"**Session:** `{packet['session_id']}`",
        "",
        "## Patient narrative",
        packet.get("patient_narrative") or "_(not captured)_",
        "",
        "## Safety",
        f"- Flags: {', '.join(packet['safety']['flags']) or 'none recorded'}",
        f"- Death-wish gate (D18): {packet['safety']['D18_death_wish_gate']}",
        f"- Psychosis gate: {packet['safety']['psychosis_gate']}",
        f"- Immediate clinician attention suggested: **{packet['safety']['immediate_action_needed']}**",
        "",
        "## Mood gate",
    ]
    for k, v in packet["mood_gate"].items():
        lines.append(f"- **{k}**: {v}")
    lines += ["", "## Depression screen"]
    for k, v in packet["depression_screen"].items():
        lines.append(f"- **{k}**: {v}")
    lines += ["", "## Bipolar screen"]
    for k, v in packet["bipolar_screen"].items():
        lines.append(f"- **{k}**: {v}")
    lines += ["", "## Function"]
    for k, v in packet["function"].items():
        lines.append(f"- **{k}**: {v}")
    lines += ["", "## Rule-outs"]
    for k, v in packet["rule_outs"].items():
        lines.append(f"- **{k}**: {v}")
    lines += ["", "## Pathway suggestion (not a diagnosis)"]
    ps = packet["pathway_suggestion"]
    lines.append(f"- Depression screen +: {ps['depression_screen_positive']}")
    lines.append(f"- Bipolar screen +/uncertain: {ps['bipolar_screen_positive_or_uncertain']}")
    lines.append(f"- Suggested scales: {', '.join(ps['next_scales']) or 'none yet'}")
    for h in ps["differential_hints"]:
        lines.append(f"- Hint: {h}")
    gaps = packet["questionnaire_completion"]["unresolved_gaps"]
    active = packet["questionnaire_completion"].get("active_pathways") or []
    lines += ["", "## Adaptive routing", ""]
    lines.append(f"- Active pathways: {', '.join(active) or 'none'}")
    lines.append(f"- Routing decisions logged: {len(packet.get('routing_audit') or [])}")
    if packet.get("routing_audit"):
        last = packet["routing_audit"][-1]
        lines.append(
            f"- Latest: {last.get('question_id') or 'no question'} "
            f"({last.get('reason_code') or 'unknown reason'})"
        )
    lines += ["", "## Unresolved questionnaire items", ""]
    if not gaps:
        lines.append("_Core gaps cleared for this MVP pass._")
    else:
        for g in gaps:
            lines.append(f"- **{g['id']}**: {g['question']}")
    lines += ["", "## Full answer table", ""]
    for row in packet["full_answer_table"]:
        lines.append(f"- **{row['id']}** ({row['section']}): {row['answer']}")
    return "\n".join(lines)


def packet_markdown_for_role(packet: dict[str, Any], role: str) -> str:
    """Role-trimmed packet text for docs dashboards."""
    if role == "clinician":
        return packet_markdown(packet)
    if role == "nurse":
        lines = [
            f"# Pre-consult handoff — {packet['session_id']}",
            "",
            "_Nurse view · not a diagnosis_",
            "",
            "## Safety first",
            f"- Flags: {', '.join(packet['safety']['flags']) or 'none'}",
            f"- Immediate attention: **{packet['safety']['immediate_action_needed']}**",
            f"- Death-wish gate (D18): {packet['safety']['D18_death_wish_gate']}",
            "",
            "## What the patient said",
            packet.get("patient_narrative") or "_(not captured)_",
            "",
            "## Function / day-to-day",
        ]
        for k, v in packet["function"].items():
            lines.append(f"- **{k}**: {v}")
        gaps = packet["questionnaire_completion"]["unresolved_gaps"]
        lines += ["", "## Still open for clinician", ""]
        if not gaps:
            lines.append("_Core gaps cleared._")
        else:
            for g in gaps:
                lines.append(f"- **{g['id']}**: {g['question']}")
        return "\n".join(lines)
    # admin
    ps = packet["pathway_suggestion"]
    lines = [
        f"# Admin snapshot — {packet['session_id']}",
        "",
        f"- Generated: {packet['generated_at']}",
        f"- Answers: {packet['questionnaire_completion']['answered_count']}",
        f"- Gaps: {len(packet['questionnaire_completion']['unresolved_gaps'])}",
        f"- Safety flags: {', '.join(packet['safety']['flags']) or 'none'}",
        f"- Urgent: {packet['safety']['immediate_action_needed']}",
        f"- Depression screen +: {ps['depression_screen_positive']}",
        f"- Bipolar screen +/uncertain: {ps['bipolar_screen_positive_or_uncertain']}",
        f"- Suggested scales: {', '.join(ps['next_scales']) or 'none'}",
        "",
        "## Narrative (truncated)",
        (packet.get("patient_narrative") or "")[:500] or "_(empty)_",
    ]
    return "\n".join(lines)
