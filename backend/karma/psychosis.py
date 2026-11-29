"""Psychosis timing discriminator; alternatives are considerations, not diagnoses.

Follows the supplied reference policy: outside-mood experiences raise a
schizophrenia-spectrum alternative without automatically blocking Bipolar I.
No duration threshold independently diagnoses a spectrum disorder here.
"""

from typing import Any
from .causality import evidence_hash

REVIEW_DECISIONS = {"NO_BETTER_EXPLANATION", "BETTER_EXPLANATION", "UNRESOLVED"}
TIMING_FIELDS = {
    "P01": ("lifetime_psychotic_experiences", {"PRESENT", "ABSENT", "UNCERTAIN"}),
    "P02": ("psychosis_during_mood_changes", {"YES", "NO", "UNSURE"}),
    "P03": ("psychosis_outside_mood_episodes", {"YES", "NO", "UNSURE"}),
    "P05": ("psychosis_outside_mood_duration_days", None),
    "P06": ("psychosis_during_assessed_depression", {"PRESENT", "ABSENT", "UNCERTAIN"}),
}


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
    depression = features.get("psychosis_during_assessed_depression")
    # B22 explicitly asks about experiences during the selected activation
    # period. Reuse that evidence, without inventing an unasked P01/P02 answer.
    during = "YES" if activation == "PRESENT" or depression == "PRESENT" else reported_during
    outside = features.get("psychosis_outside_mood_episodes")
    positive = lifetime == "PRESENT" or activation == "PRESENT" or depression == "PRESENT" or command == "PRESENT" or during == "YES" or outside == "YES"
    presence = "present" if positive else "uncertain" if lifetime == "UNCERTAIN" or activation == "UNCERTAIN" else "absent" if lifetime == "ABSENT" else "not_assessed"
    contradictory = []
    if activation == "PRESENT" and reported_during == "NO":
        contradictory.append("B22 reports experiences during activation but P02 denies mood overlap; clarify the timeline")
    if depression == "PRESENT" and reported_during == "NO":
        contradictory.append("P06 reports experiences during depression but P02 denies mood overlap; clarify the timeline")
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
            ("P06", depression == "PRESENT"),
            ("P01", lifetime == "PRESENT"), ("B22", activation == "PRESENT"),
            ("SR10", command == "PRESENT"), ("P02", reported_during == "YES"),
            ("P03", outside == "YES"),
        ) if positive],
        "during_mood_evidence_question_ids": (
            ["B22"] if activation == "PRESENT" else ["P06"] if depression == "PRESENT"
            else ["P02"] if reported_during in {"YES", "NO"} else []
        ),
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


def evaluate_episode_psychosis(
    features: dict[str, Any], answers: dict[str, Any], review: dict[str, Any] | None,
) -> dict[str, Any]:
    review = review or {}
    snapshot = evidence_hash(answers)
    valid = bool(
        review.get("source") == "clinician" and review.get("clinician_id")
        and str(review.get("rationale") or "").strip()
        and review.get("decision") in REVIEW_DECISIONS
        and review.get("evidence_hash") == snapshot
    )
    corrected = dict(features)
    if valid:
        for qid, value in (review.get("timing_findings") or {}).items():
            if qid in TIMING_FIELDS:
                corrected[TIMING_FIELDS[qid][0]] = value
    timing = evaluate_psychosis_timing(corrected)
    depression = corrected.get("psychosis_during_assessed_depression")
    depression_assessed = (
        features.get("depressive_period_timing") is not None
        or features.get("depressed_mood") == "PRESENT" or features.get("anhedonia") == "PRESENT"
    )
    if (
        corrected.get("psychosis_during_mood_changes") == "YES"
        and corrected.get("activation_psychosis") == "ABSENT" and depression == "ABSENT"
    ):
        timing["contradictory_evidence"].append("Mood overlap was reported but experiences were denied in both assessed episodes; identify the period involved")
        timing["missing_information"].append("Resolve broad mood overlap versus episode-specific psychosis findings")
    if depression_assessed and timing["presence"] in {"present", "uncertain"} and depression not in {"PRESENT", "ABSENT"}:
        timing["missing_information"].append("Psychosis during the selected depressive period (P06) not assessed or uncertain")
    if timing["presence"] == "absent" and (
        corrected.get("activation_psychosis") == "UNCERTAIN" or depression == "UNCERTAIN"
    ):
        timing["missing_information"].append("Resolve uncertain episode-specific psychosis before accepting the lifetime denial")
    if review and not valid:
        timing["missing_information"].append("Evidence changed or the psychosis review is invalid; clinician re-review required")
    decision = review.get("decision") if valid else None
    explanation_required = timing["presence"] != "absent"
    if decision == "BETTER_EXPLANATION":
        status = "better_explanation"
    elif decision == "UNRESOLVED" or timing["missing_information"] or (explanation_required and decision != "NO_BETTER_EXPLANATION"):
        status = "unresolved"
    else:
        status = "cleared"
    if explanation_required and decision != "NO_BETTER_EXPLANATION":
        timing["missing_information"].append("Clinician assessment of competing psychotic disorders is required (P04)")
    timing.update({
        "during_activation_state": corrected.get("activation_psychosis") or "not_assessed",
        "during_depression_state": depression or ("ABSENT" if timing["presence"] == "absent" else "not_assessed"),
        "competing_explanation_status": status,
        "blocks_bipolar_ii": status != "cleared",
        "review": {**review, "valid": valid, "stale": bool(review) and not valid} if review else None,
        "evidence_hash": snapshot,
        "requires_clinician_review": status != "cleared",
        "policy": "BIPOLAR_II_EPISODE_TIMING_AND_COMPETING_EXPLANATION_REVIEW",
    })
    return timing
