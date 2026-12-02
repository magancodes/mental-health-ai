from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from karma.mood_mvp_questions import (
    BIPOLAR_ORDER,
    DEPRESSION_ORDER,
    MVP_QUESTIONS,
    KNOWN_QUESTIONS,
    RULE_OUT_ORDER,
    get_question_spec,
)
from karma.questions import BY_ID, CORE_REQUIRED, opened_pathway_gates
from karma.session import Session


def _val(session: Session, qid: str) -> Any:
    a = session.answers.get(qid) or {}
    return a.get("value")


def _yn(v: Any) -> str:
    if v is None or v == "" or v == "unknown":
        return "Not established"
    s = str(v).strip().lower()
    if s in ("yes", "true", "y", "positive", "present"):
        return "Yes"
    if s in ("no", "false", "n", "negative", "absent"):
        return "No"
    if s in ("maybe", "unsure", "possible", "uncertain"):
        return "Uncertain"
    return str(v)


def _mvp_section(qid: str) -> str:
    try:
        return get_question_spec(qid).block.value
    except KeyError:
        return ""


def _mvp_text(qid: str) -> str:
    try:
        return get_question_spec(qid).text
    except KeyError:
        return qid


def _mvp_rank() -> dict[str, int]:
    ordered = (*DEPRESSION_ORDER, *BIPOLAR_ORDER, *RULE_OUT_ORDER)
    return {qid: i for i, qid in enumerate(ordered)}


def build_doctor_packet(session: Session) -> dict[str, Any]:
    """Clinician-facing pre-consult packet — not a diagnosis."""
    from karma.notes import _rationale_needs_refresh
    gaps = session.core_gaps()
    rank = _mvp_rank()
    answered = [
        {
            "id": qid,
            "question": session.answers[qid].get("asked") or _mvp_text(qid),
            "section": _mvp_section(qid),
            "answer": session.answers[qid].get("value"),
            "evidence": session.answers[qid].get("evidence"),
            "confidence": session.answers[qid].get("confidence"),
            "note": session.answers[qid].get("note"),
        }
        for qid in session.answers
        if qid in KNOWN_QUESTIONS
    ]
    answered.sort(key=lambda r: rank.get(r["id"], 10_000))

    depression_pos = any(
        _yn(_val(session, q)).startswith("Y") or _val(session, q) == "PRESENT"
        for q in ("D01", "D02")
    )
    bipolar_pos = any(
        _yn(_val(session, q)).startswith("Y") or _yn(_val(session, q)) == "Uncertain"
        for q in ("B01", "B26")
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

    narrative = _val(session, "M00") or _val(session, "OPEN") or ""
    if not narrative:
        # stitch early user turns
        narrative = " ".join(t.text for t in session.turns if t.role == "user")[:1200]

    assessment = session.mood_assessment()
    # Preserve the session's safety override in the new identity fields too.
    primary = ("Safety urgent" if session.safety_disposition == "urgent_stop"
        else "Safety triggered" if session.safety_triggered and session.safety_only
        else assessment["primary"])
    periods = assessment["episode_context"]
    packet = {
        "title": "Karmaa — Pre-Consultation Mood Screening Packet",
        "disclaimer": (
            "Screening aid for clinician review only. Not a diagnosis. "
            "QIDS/YMRS require clinician verification per Karmaa clinical governance."
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "session_id": session.id,
        "patient_narrative": narrative,
        "episode_context": periods,
        "episode_classification": assessment["episode_classification"],
        "course": assessment["course"],
        "course_assessment": assessment["course_assessment"],
        "depressive_details": assessment["depressive_details"],
        "psychotic_features": assessment["psychotic_features"],
        "context_specifiers": assessment["context_specifiers"],
        "specifiers": assessment["specifiers"],
        "assessment_config": assessment["assessment_config"],
        "assessment_coverage": assessment["assessment_coverage"],
        "specifier_assessments": assessment["specifier_assessments"],
        "additional_specifiers": assessment.get("additional_specifiers"),
        "remission_assessments": assessment.get("remission_assessments"),
        "remission_assessment": assessment.get("remission_assessment"),
        "clinical_review_flags": assessment.get("clinical_review_flags", []),
        "disorder_specifiers": assessment.get("disorder_specifiers"),
        "anxious_distress": assessment["anxious_distress"],
        "mixed_features": assessment["mixed_features"],
        "diagnosis_label": assessment["diagnosis_label"],
        "primary": primary,
        "primary_diagnosis_label": primary if primary.startswith("Safety ") else assessment["primary_diagnosis_label"],
        "activation_history": assessment["activation_history"],
        "assessment_status": assessment["assessment_status"],
        "exclusions": assessment["criteria"]["exclusions"],
        "missing_information": assessment["missing_information"],
        "mania_review": assessment["mania_review"],
        "episode_exclusions": assessment["episode_exclusions"],
        "module_routes": assessment["module_routes"],
        "psychosis_timing": assessment["psychosis_timing"],
        "menstrual_differentiation": assessment.get("menstrual_differentiation"),
        "menstrual_impact": assessment.get("menstrual_impact"),
        "menstrual_symptoms": assessment.get("menstrual_symptoms"),
        "menstrual_context": assessment.get("menstrual_context"),
        "chronic_mood": assessment.get("chronic_mood"),
        "chronic_exclusions":assessment.get("chronic_exclusions"),
        "menstrual_exclusions":assessment.get("menstrual_exclusions"),
        "pmdd_assessment":assessment.get("pmdd_assessment"),
        "consolidated_formulation":assessment.get("consolidated_formulation"),
        "pdd_assessment":assessment.get("pdd_assessment"),
        "adjustment_assessment":assessment.get("adjustment_assessment"),
        "diagnostic_completion":assessment.get("diagnostic_completion"),
        "differential": assessment["differential"],
        "contradictory_evidence": assessment["contradictory_evidence"],
        "safety": {
            "flags": session.safety_flags,
            "D18_death_wish_gate": _yn(_val(session, "D18")),
            "SR_items": {
                qid: _yn(_val(session, qid))
                for qid in (
                    "SR02", "SR03", "SR04", "SR05", "SR06",
                    "SR07", "SR08", "SR10", "SR11", "SR12", "SR13",
                )
                if qid in session.answers
            },
            "psychosis_gate_scope": "Any reported psychosis, including historical activation; not evidence of current psychosis",
            "current_activation_psychosis": periods["current_activation_psychosis"],
            "psychosis_gate": _yn({
                "present": "PRESENT", "absent": "ABSENT", "uncertain": "UNCERTAIN",
            }.get(assessment["psychosis_timing"]["presence"])),
            "immediate_action_needed": bool(
                set(session.safety_flags) & {"suicidality", "violence", "psychosis"}
            )
            or str(_val(session, "SR04")).upper() in ("PRESENT", "YES", "TRUE")
            or str(_val(session, "SR13")).upper() in ("ABSENT", "NO", "FALSE"),
        },
        "mood_gate": {qid: _yn(_val(session, qid)) for qid in ("G1", "G2", "G3", "G4", "M00", "M01", "M03")},
        "depression_screen": {
            qid: _yn(_val(session, qid))
            for qid in ("D01", "D02", "D03", "D04", "D10", "D12", "D14", "D19", "D20", "D21")
        },
        "bipolar_screen": {
            qid: _yn(_val(session, qid))
            for qid in ("B01", "B02", "B03", "B04", "B05", "B07", "B08", "B09", "B13", "B20", "B21", "B22", "B23", "B25", "MX01")
        },
        "function": {qid: _yn(_val(session, qid)) for qid in ("F01", "F02", "F07", "F08")},
        "depressive_impact": {
            key: assessment["criteria"]["major_depressive_episode"][key]
            for key in ("distress", "impairment_finding", "distress_or_impairment", "eligibility_policy")
        },
        "rule_outs": {
            "substances": _yn(_val(session, "SUB01")),
            "medications": _yn(_val(session, "MED01")),
            "medical": _yn(_val(session, "MEDC01")),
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
        "provisional_diagnosis": session.diagnosis_report
        if (session.diagnosis_report or {}).get("primary") in {"Safety urgent", "Safety triggered"}
        else assessment,
        "ai_rationale": (
            session.cds_ai_rationale if session.mvp_complete()
            and not _rationale_needs_refresh(session.cds_ai_rationale, session) else None
        ),
        "questionnaire_completion": {
            "core_required_ids": CORE_REQUIRED,
            "required_now_ids": session.required_ids(),
            "active_pathways": opened_pathway_gates(session.answers),
            "answered_count": len(session.answers),
            "bipolar_block_open": bool(session.bipolar_block_open),
            "unresolved_gaps": [
                {"id": g, "question": _mvp_text(g)} for g in gaps
            ],
            "coverage_note": (
                "Coverage measures answered route items, not clinical certainty. "
                "Unknown evidence or unresolved exclusions can leave an assessment "
                "incomplete after 100% interview coverage. Clinical rationale is "
                "generated after the required route is answered."
            ),
        },
        "routing_audit": list(getattr(session, "routing_log", None) or []),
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
        f"- Any-time psychosis gate (includes history): {packet['safety']['psychosis_gate']}",
        f"- Current assessed activation psychosis: {packet['safety'].get('current_activation_psychosis', 'not_assessed')}",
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
    lines += ["", "## Assessed period timing"]
    if packet.get("episode_classification") is not None:
        lines.append(str(packet["diagnosis_label"]))
    for key, value in (packet.get("episode_context") or {}).items():
        lines.append(f"- **{key}**: {value}")
    coverage = packet.get("assessment_coverage") or {}
    if coverage:
        lines += ["", "## Assessment question coverage"]
        for key, label in (("core", "Core diagnostic questions"), ("specifiers", "Optional specifier questions"), ("overall", "Overall interview questions")):
            finding = coverage[key]
            lines.append(f"- {label}: {finding['answered']} / {finding['required']} answered" if finding["required"] else f"- {label}: not applicable")
        lines.append("Question coverage does not establish diagnostic certainty or replace clinician review.")
        deferred = [key.replace("_", " ") for key, finding in (packet.get("specifier_assessments") or {}).items() if finding["status"] == "deferred"]
        if deferred:
            lines.append("Deferred / not assessed: " + ", ".join(deferred) + ".")
    menstrual = packet.get("menstrual_context") or {}
    if menstrual.get("applicable"):
        lines += ["", "## Retrospective menstrual timing", f"Timing only: {menstrual['status']}; does not establish PMDD or prospective confirmation."]
        for row in menstrual["findings"]:
            lines.append(f"- {row['label']}: {row['state']} — {row.get('reported_value') or 'not assessed'}{' (earlier evidence; review)' if row['stale'] else ''}")
            if row.get("reference_date"):
                lines.append(f"  Previous year assessed relative to: {row['reference_date']}")
            if row["evidence"]:
                lines.append(f"  Evidence: {row['evidence']}")
    symptoms = packet.get("menstrual_symptoms") or {}
    if symptoms.get("applicable"):
        lines += ["", "## Premenstrual symptom domains",
            f"Symptom threshold: {symptoms['status']}; {symptoms['confirmed_count']} confirmed domains, {symptoms['core_count']} core affective domains. Requires at least five including at least one core. This does not establish PMDD."]
        for row in symptoms["domains"]:
            lines.append(f"- {row['label']}: {row['state']}{' (earlier timing evidence changed)' if row['stale'] else ''}")
            for source in row["evidence"]:
                if source["evidence"]:
                    lines.append(f"  {source['question_id']}: {source['evidence']}")
        if symptoms["conflicts"]:
            lines.append("Clarify conflicting symptom/timing evidence: " + ", ".join(symptoms["conflicts"]))
    menstrual_impact = packet.get("menstrual_impact") or {}
    if menstrual_impact.get("applicable"):
        lines += ["", "## Premenstrual distress and interference",
            f"Criterion: {menstrual_impact['status']}; significant distress or interference attributable to the premenstrual symptoms. This does not establish PMDD."]
        for row in menstrual_impact["findings"]:
            lines.append(f"- {row['label']}: {row['state']}{' (earlier menstrual context changed)' if row['stale'] else ''}")
            for source in row["sources"]:
                if source["evidence"]:
                    lines.append(f"  {source['question_id']}: {source['evidence']}")
    comparison = packet.get("menstrual_differentiation") or {}
    if comparison.get("applicable"):
        lines += ["", "## Menstrual relationship and existing mood assessments",f"Review direction: {comparison['status']}. No automatic PMDD, PME or underlying-disorder diagnosis."]
        for row in comparison["symptom_comparisons"]:
            lines.append(f"- {row['label']}: {row['value']}{' (earlier evidence changed)' if row['stale'] else ''}")
            for source in row["sources"]:
                if source["evidence"]:
                    lines.append(f"  {source['question_id']}: {source['evidence']}")
        for row in comparison["period_relations"]:
            lines.append(f"- Assessed {row['id']} cycle relation: {row['value']}")
            for source in row["sources"]:
                if source["evidence"]:
                    lines.append(f"  {source['question_id']}: {source['evidence']}")
        for route in comparison["routes"]:
            lines.append(f"- Review {route['pathway']}: {route['reason']}")
    lines += ["", "## Assessment status", str(packet.get("assessment_status") or "not assessed")]
    for flag in packet.get("clinical_review_flags") or []:
        lines.append(f"- Clinical review alert ({flag['question_id']}): {flag['message']} — {flag.get('evidence', '')}")
    for finding in [*(packet.get("context_specifiers") or {}).values(), *(packet.get("remission_assessments") or [])]:
        if finding.get("status") in {"deferred", "not_applicable"}:
            continue
        lines += ["", f"## {finding['label']} — {finding.get('target_disorder', 'MDD')}", f"- {finding['status']}"]
        review = finding.get("review") or {}
        if review.get("valid"):
            lines.append(f"- Clinician rationale: {review['rationale']}")
            for field in finding.get("review_fields") or []:
                value = (review.get("findings") or {}).get(field["id"])
                label = next((option["label"] for option in field.get("options") or [] if option["value"] == value), value)
                text = "established" if value is True else "absent" if value is False else label if label is not None else "unresolved"
                lines.append(f"- {field['label']}: {text}")
        if finding.get("effective_onset_timing"):
            lines.append(f"- Onset: {finding['effective_onset_timing']}")
    for finding in (packet.get("additional_specifiers") or {}).values():
        if finding.get("status") in {"deferred", "not_applicable"}:
            continue
        period = {"assessed_depression": "Assessed depressive episode", "chronic_depression": "Longer-term depressive presentation", "longitudinal": "Longitudinal episode history"}.get(finding.get("episode_scope"), "Assessed presentation")
        lines += ["", f"## {finding.get('title') or finding['label']} — {finding.get('target_disorder', 'Mood')}", f"- {finding['status']}", f"- {period}", f"- {finding.get('reason', '')}"]
        if finding.get("exclusion_review"):
            exclusion = finding["exclusion_review"]
            lines.append(f"- Existing {exclusion['specifier'].replace('_', ' ')} assessment in this period: {exclusion['rationale']}")
        if finding.get("qualified_count") is not None:
            lines.append(f"- Qualified episodes in the review window: {finding['qualified_count']}")
        review = finding.get("review") or {}
        if review.get("valid"):
            lines.append(f"- Clinician rationale: {review['rationale']}")
            for field in finding.get("review_fields") or []:
                value = (review.get("findings") or {}).get(field["id"])
                text = "established" if value is True else "absent" if value is False else value or "unresolved"
                lines.append(f"- {field['label']}: {text}")
        for episode in finding.get("episodes") or []:
            lines.append(f"- {episode['episode_type']}: {episode['start_date']} to {episode.get('end_date') or 'ongoing'}")
    for disorder, group in (packet.get("disorder_specifiers") or {}).items():
        lines += ["", f"## {disorder} — additional findings", f"Underlying assessment: {group['diagnosis_status']}; diagnosis remains unconfirmed."]
        for finding in group["assessments"]:
            lines.append(f"- {finding['label']}: {finding['status']} ({finding.get('episode_scope') or finding.get('attachment_scope') or 'period unresolved'})")
            if finding.get("reason"):
                lines.append(f"  {finding['reason']}")
            if finding.get("clinical_scope_note"):
                lines.append(f"  {finding['clinical_scope_note']}")
            if finding.get("chronic_period_relation"):
                relation = finding["chronic_period_relation"]
                lines.append(f"  Episode within the longer-term pattern: {relation['value']} — {relation.get('evidence', '')}")
            if finding.get("phenomenology"):
                details = finding["phenomenology"]
                lines.append(f"  Clinician findings: hallucinations {details['hallucinations'].lower()}; delusions {details['delusions'].lower()}.")
                lines.append(f"  Clinical description: {details['content']}")
            for item in finding.get("items") or []:
                lines.append(f"  {item['question_id']}: {item['state']} — {item['evidence']}")
    anxious = packet.get("anxious_distress")
    mixed = packet.get("mixed_features")
    if mixed and mixed["status"] != "deferred":
        lines += [
            "", "## Mixed features",
            f"{mixed['status']}: {mixed['confirmed_count']} qualifying opposite-pole symptoms confirmed",
        ]
    if anxious and anxious["status"] != "deferred":
        lines += [
            "", "## Anxious distress",
            f"{anxious['status']}: {anxious['confirmed_count']} of 5 qualifying symptoms confirmed",
            f"Episode: {anxious['temporal_status']} {anxious['episode_type']}",
        ]
    psychotic = packet.get("psychotic_features") or {}
    if psychotic and psychotic.get("status") not in {"not_applicable", "deferred"}:
        lines += ["", "## Psychotic features", f"- {psychotic['status']} ({psychotic.get('episode_scope') or 'episode unresolved'})"]
        details = psychotic.get("phenomenology")
        if details:
            lines += [f"- Clinician findings: hallucinations {details['hallucinations'].lower()}; delusions {details['delusions'].lower()}.",
                f"- Clinical description: {details['content']}"]
        congruence = psychotic.get("mood_congruence") or {}
        lines.append(f"- Mood congruence: {congruence.get('finding', 'UNCLEAR')} ({congruence.get('status', 'not_assessed')})")
    chronic = packet.get("chronic_mood") or {}
    if chronic.get("evidence") or chronic.get("missing_information"):
        lines += ["", "## Chronic mood frequency", f"- Finding: {chronic['status']}", f"- {chronic['scope']}"]
        for item in chronic.get("evidence", []):
            lines.append(f"- PDD01: {item['quote']}")
        duration = chronic.get("duration") or {}
        if duration.get("status") != "not_assessed":
            lines.append(f"- Chronic duration: {duration.get('status', 'unresolved')}; required years: {duration.get('required_years') or 'age unresolved'}")
            if duration.get("reported_timeline"):
                lines.append(f"- Reported timeline ({duration['source_question_id']}): {duration['reported_timeline']}")
        associated = chronic.get("associated_features") or {}
        if associated.get("applicable"):
            lines.append(f"- Chronic associated features: {associated['confirmed_count']} of 6 confirmed; at least 2 required ({associated['status']})")
            for item in associated["domains"]:
                lines.append(f"- {item['label']}: {item['state']} ({item['question_id']}) — {item['evidence']}")
        persistence = chronic.get("persistence") or {}
        if persistence.get("applicable"):
            lines.append(f"- Longest fully symptom-free interval: {persistence['status']}; no interval over two months (exactly two is allowed).")
            for item in persistence["evidence"]:
                lines.append(f"- {item['question_id']}: {item['gap_quote']}")
            if persistence.get("review_note"):
                lines.append(f"- {persistence['review_note']}")
        impact = chronic.get("impact") or {}
        if impact.get("applicable"):
            lines.append(f"- Distress or impairment attributable to the chronic pattern: {impact['status']}")
            for item in impact["findings"]:
                label = "functional impairment" if item["id"] == "functioning" else "significant emotional distress"
                lines.append(f"- Chronic {label}: {item['state']} ({item['value'] or 'not assessed'}; {item['question_id']}) — {item['evidence']}")
        course = chronic.get("course_assessment") or {}
        if course.get("applicable"):
            lines.append(f"- Chronic-pattern MDE course: {course['label']} ({course['status']}); current MDE assessment: {course['current_mde']['state']}")
            lines.append(f"- Course review window: {course['review_window']['start']} to {course['review_window']['end']}; clinician validation required.")
            for item in course["evidence"]:
                lines.append(f"- {item['question_id']}: {item['quote']}")
    formulation=packet.get("consolidated_formulation") or {}
    if formulation.get("includes_menstrual_finding"):
        lines += ["", "## Consolidated formulation", formulation["summary"],formulation["selection_reason"]]
    menstrual_exclusions=packet.get("menstrual_exclusions") or {}
    if menstrual_exclusions.get("applicable"):
        lines += ["", "## Menstrual-pattern causal assessment",f"- Result: {menstrual_exclusions['status']}; applies to the menstrual presentation only."]
        for source,detail in menstrual_exclusions['details'].items():
            lines.append(f"- {source}: {detail['state']}; exposure: {detail['exposure']}; {detail['reason']}")
            for item in detail.get('evidence',[]):
                lines.append(f"  {item['question_id']}{' (earlier evidence; review)' if item.get('stale') else ''}: {item.get('evidence','')}")
                for ref in item.get('reused_records',[]):
                    lines.append(f"  Previously recorded {ref['question_id']}: {ref['value']}")
            if detail.get('review'):
                review=detail['review']
                lines.append(f"  Clinician: {review.get('clinician_id')}; {review.get('decision')}; stale: {review.get('stale')}; {review.get('rationale')}")
    pmdd=packet.get("pmdd_assessment") or {}
    if pmdd.get("applicable"):
        lines += ["", "## PMDD assessment",pmdd["label"],
            f"- Interview complete: {pmdd['interview_complete']}; diagnostically complete: {pmdd['diagnostically_complete']}; clinician review: {pmdd['clinician_review_status']}",
            f"- Symptom domains: {pmdd['symptom_count']}; core affective domains: {pmdd['core_symptom_count']}",
            "- Prospective confirmation: not assessed; no reviewed cycle evidence available."]
        for row in pmdd["criteria"]:
            lines.append(f"- {row['label']}: {row['state']}")
            if row.get("reason"):
                lines.append(f"  {row['reason']}")
            for source in row["evidence"]:
                if source["quote"]:
                    lines.append(f"  {source['question_id']}{' (earlier evidence; review)' if source['stale'] else ''}: {source['quote']}")
        lines.extend(f"- Review needed: {item}" for item in pmdd["missing_information"])
        lines.extend(f"- Alternative pathway: {row['pathway']} — {row['reason']}" for row in pmdd["alternative_routes"])
    pdd = packet.get("pdd_assessment") or {}
    chronic_exclusions=packet.get("chronic_exclusions") or {}
    if chronic_exclusions.get("applicable"):
        lines += ["", "## Whole chronic period exclusions"]
        for row in chronic_exclusions["findings"]:
            lines.append(f"- {row['id']}: {row['state']}; reported exposure: {row['exposure'] or 'not assessed'}; timeline: {row['timeline'] or 'not assessed'}")
            if row.get("review"):
                review=row["review"]
                lines.append(f"- Clinician: {review.get('clinician_id')}; {review.get('decision')}; stale: {review.get('stale')}; rationale: {review.get('rationale')}")
    if pdd and pdd.get("status") != "not_assessed":
        lines += ["", "## PDD evidence and review", f"- Result: {pdd['status']}",
            f"- Interview complete: {pdd['interview_complete']}; diagnosis validated: {pdd['diagnosis_confirmed']}; clinician review: {pdd['clinician_review_status']}"]
        lines.extend(f"- {row['label']}: {row['state']}" for row in pdd["criteria"])
        lines.extend(f"- Deferred: {row['id']} — not assessed" for row in pdd["deferred_assessments"])
        lines.extend(f"- Review needed: {item}" for item in pdd["missing_information"])
        lines.extend(f"- Alternative pathway: {row['pathway']} — {row['reason']}" for row in pdd["alternative_routes"])
    adjustment = packet.get("adjustment_assessment") or {}
    if adjustment and adjustment.get("status") != "not_assessed":
        lines += ["", "## Stressor-related differential",f"- Status: {adjustment['status']}; clinician validation required.",
            f"- Onset: {adjustment['onset']}; continuation: {adjustment['continuation']}; no better explanation: {adjustment['no_better_explanation']}"]
        lines.extend(f"- {item['question_id']}{' (earlier evidence; review)' if item['stale'] else ''}: {item['quote']}" for item in adjustment["evidence"])
        lines.extend(f"- Review needed: {item}" for item in adjustment["missing_information"])
        if adjustment.get("review"):
            review=adjustment["review"]
            lines.append(f"- Clinician adjustment determination: {review.get('decision')}; {review.get('clinician_id')}; stale: {review.get('stale')}; {review.get('rationale')}")
            lines.append(f"- Stress-related reaction duration: {adjustment.get('reaction_duration') or 'not established'}; chronic reaction: {adjustment['chronic_reaction_supported']}")
    mania = packet.get("mania_review") or {}
    if mania.get("requires_review") and mania.get("findings"):
        labels = ", ".join(item["label"] for item in mania["findings"])
        lines += ["", "## Mania review", f"- Reported during activation: {labels}"]
    if packet.get("missing_information"):
        lines += ["", "## Exclusions requiring clarification"]
        lines.extend(f"- {item}" for item in packet["missing_information"])
    psych = packet.get("psychosis_timing") or {}
    lines += ["", "## Psychosis timing review", f"- Outside mood changes: {psych.get('outside_mood_state', 'not_assessed')}"]
    if psych.get("outside_duration_days") is not None:
        lines.append(f"- Reported duration outside mood changes: {psych['outside_duration_days']} days")
    for item in packet.get("differential") or []:
        lines.append(f"- Consideration only: {item['diagnosis']} — {item['reason']}. Clinician assessment required.")
    lines.extend(f"- Conflicting evidence: {item}" for item in packet.get("contradictory_evidence") or [])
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
    dx = packet.get("provisional_diagnosis") or {}
    lines += [
        "",
        "## Provisional screening diagnosis (rule engine)",
        f"- **Primary:** {dx.get('primary') or 'None'}",
        f"- **Engine result:** {dx.get('engine_result') or dx.get('primary') or 'None'}",
        f"- _{dx.get('disclaimer') or 'Provisional — clinician verification required.'}_",
    ]
    rationale = packet.get("ai_rationale") or dx.get("ai_rationale")
    if isinstance(rationale, dict) and (
        rationale.get("summary") or rationale.get("lead") or rationale.get("sections")
    ):
        lines += [
            "",
            "## Clinical reasoning" if rationale.get("source") == "fallback" else "## AI-assisted clinical rationale",
            f"**{rationale.get('headline') or 'Why this provisional result'}**",
            "",
        ]
        if rationale.get("lead"):
            lines.append(str(rationale.get("lead")))
            lines.append("")
        sections = rationale.get("sections") or []
        if sections:
            for sec in sections:
                if not isinstance(sec, dict):
                    continue
                title = str(sec.get("title") or "").strip()
                body = str(sec.get("body") or "").strip()
                if not body:
                    continue
                if title:
                    lines.append(f"### {title}")
                lines.append(body)
                lines.append("")
        elif rationale.get("summary"):
            lines.append(str(rationale.get("summary") or ""))
            lines.append("")
        factors = rationale.get("key_factors") or []
        if factors:
            lines.append("Decisive factors:")
            for f in factors:
                lines.append(f"- {f}")
            lines.append("")
        missing = rationale.get("still_missing") or []
        if missing:
            lines.append("What is still missing:")
            for m in missing:
                lines.append(f"- {m}")
            lines.append("")
        caveats = rationale.get("caveats") or []
        if caveats:
            lines.append("Caveats:")
            for c in caveats:
                lines.append(f"- {c}")
            lines.append("")
    criteria = (dx.get("criteria") or {}) if isinstance(dx, dict) else {}
    if criteria:
        mde = criteria.get("major_depressive_episode") or {}
        mania = criteria.get("manic_episode") or {}
        hypo = criteria.get("hypomanic_episode") or {}
        lines.append("")
        lines.append(f"- MDE criteria met: {mde.get('met')}")
        if mde.get("core_explanation"):
            lines.append(f"- Assessed depressive period: {mde['core_explanation']}")
        lines.append(f"- Manic episode criteria met: {mania.get('met')}")
        lines.append(f"- Hypomanic episode criteria met: {hypo.get('met')}")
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
