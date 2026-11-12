"""Psychosis timing discriminator; alternatives are considerations, not diagnoses.

Follows the supplied reference policy: outside-mood experiences raise a
schizophrenia-spectrum alternative without automatically blocking Bipolar I.
No duration threshold independently diagnoses a spectrum disorder here.
"""

from typing import Any


def _duration_days(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        days = int(str(value))
        return days if days >= 0 else None
    except (TypeError, ValueError):
        return None


def evaluate_psychosis_timing(features: dict[str, Any]) -> dict[str, Any]:
    lifetime = features.get("lifetime_psychotic_experiences")
    activation = features.get("activation_psychosis")
    command = features.get("command_hallucinations_self_harm")
    reported_during = features.get("psychosis_during_mood_changes")
    # B22 explicitly asks about experiences during the selected activation
    # period. Reuse that evidence, without inventing an unasked P01/P02 answer.
    during = "YES" if activation == "PRESENT" else reported_during
    outside = features.get("psychosis_outside_mood_episodes")
    positive = lifetime == "PRESENT" or activation == "PRESENT" or command == "PRESENT" or during == "YES" or outside == "YES"
    presence = "present" if positive else "uncertain" if lifetime == "UNCERTAIN" or activation == "UNCERTAIN" else "absent" if lifetime == "ABSENT" else "not_assessed"
    contradictory = []
    if activation == "PRESENT" and reported_during == "NO":
        contradictory.append("B22 reports experiences during activation but P02 denies mood overlap; clarify the timeline")
    if lifetime == "ABSENT" and positive:
        contradictory.append("P01 denies lifetime experiences but B22, SR10, P02 or P03 records positive experiences")
    if outside == "YES":
        state = "present"
    elif outside == "NO":
        if positive and during == "NO":
            state = "uncertain"
            contradictory.append("P02 denies mood overlap and P03 denies experiences outside mood changes; clarify the timeline")
        else:
            state = "absent"
    elif outside == "UNSURE":
        state = "uncertain"
    elif presence == "absent":
        state = "absent"  # Explicit lifetime denial, not an unasked negative.
    else:
        state = "not_assessed"

    reported_days = _duration_days(features.get("psychosis_outside_mood_duration_days"))
    days = reported_days if state == "present" else None
    if reported_days is not None and state != "present":
        contradictory.append("P05 records a duration without confirmed outside-mood occurrence; do not infer occurrence from duration alone")

    missing = []
    if presence in {"uncertain", "not_assessed"} and lifetime not in {"PRESENT", "ABSENT"}:
        missing.append("Lifetime psychotic experiences (P01) not assessed or uncertain")
    if positive and during not in {"YES", "NO"}:
        missing.append("Temporal relationship of experiences to mood changes (P02) not assessed or uncertain")
    if state in {"uncertain", "not_assessed"}:
        missing.append("Psychosis outside mood episodes (P03) not established; clarify mood-independent experiences")
    if state == "present" and days is None:
        missing.append("Duration of experiences outside mood episodes (P05) not assessed or uncertain")
    if contradictory:
        missing.append("Resolve conflicting psychosis/timing answers with clinician review")

    differential = []
    if state == "present":
        duration_text = f"; reported duration {days} days" if days is not None else "; duration unresolved"
        differential.append({
            "diagnosis": "Schizoaffective or other schizophrenia-spectrum disorder",
            "priority": 1, "status": "CONSIDERATION_ONLY", "criteria_established": False,
            "requires_clinician_validation": True,
            "reason": "Psychotic experiences reported while mood/energy were usual" + duration_text,
            "evidence_question_ids": ["P03"] + (["P05"] if days is not None else []),
            "next_discriminators": [
                "Verify the mood-independent timeline and duration",
                "Review substance, medication and medical explanations",
                "Obtain clinician assessment of schizophrenia-spectrum criteria",
            ],
        })
    return {
        "presence": presence, "during_mood_changes": during if during in {"YES", "NO", "UNSURE"} else None,
        "presence_evidence_question_ids": [qid for qid, positive in (
            ("P01", lifetime == "PRESENT"), ("B22", activation == "PRESENT"),
            ("SR10", command == "PRESENT"), ("P02", reported_during == "YES"),
            ("P03", outside == "YES"),
        ) if positive],
        "during_mood_evidence_question_ids": ["B22"] if activation == "PRESENT" else ["P02"] if reported_during in {"YES", "NO"} else [],
        "reported_during_mood_changes": reported_during,
        "outside_mood_state": state, "outside_duration_days": days,
        "duration_state": "reported" if days is not None else "not_established" if state == "present" else "not_applicable" if state == "absent" else "not_assessed",
        "requires_clinician_review": state in {"present", "uncertain", "not_assessed"} or bool(contradictory),
        "blocks_bipolar_automatically": False,
        "policy": "REFERENCE_DIFFERENTIAL_REVIEW_WITHOUT_AUTOMATIC_BIPOLAR_HOLD",
        "scope": "lifetime experiences; current timing is not inferred",
        "missing_information": missing, "contradictory_evidence": contradictory,
        "differential": differential,
    }
