"""Psychosis timing discriminator; alternatives are considerations, not diagnoses.

Follows the supplied reference policy: outside-mood experiences raise a
schizophrenia-spectrum alternative without automatically blocking Bipolar I.
No duration threshold independently diagnoses a spectrum disorder here.
"""

from typing import Any
from .causality import evidence_hash

REVIEW_DECISIONS = {"NO_BETTER_EXPLANATION", "BETTER_EXPLANATION", "UNRESOLVED"}
COMPETING_REVIEW_ID = "PSYCHOSIS_COMPETING_EXPLANATION"
MOOD_CONGRUENCE_VALUES = {"MOOD_CONGRUENT", "MOOD_INCONGRUENT", "UNCLEAR"}
TIMING_FIELDS = {
    "P01": ("lifetime_psychotic_experiences", {"PRESENT", "ABSENT", "UNCERTAIN"}),
    "P02": ("psychosis_during_mood_changes", {"YES", "NO", "UNSURE"}),
    "P03": ("psychosis_outside_mood_episodes", {"YES", "NO", "UNSURE"}),
    "P05": ("psychosis_outside_mood_duration_days", None),
    "P06": ("psychosis_during_assessed_depression", {"PRESENT", "ABSENT", "UNCERTAIN"}),
}


def _timing_findings_valid(findings):
    if not isinstance(findings, dict):
        return False
    for qid, value in findings.items():
        if qid not in TIMING_FIELDS:
            return False
        allowed = TIMING_FIELDS[qid][1]
        if allowed is None:
            if type(value) is not int or value < 0:
                return False
        elif not isinstance(value, str) or value not in allowed:
            return False
    return True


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
        and isinstance(review.get("decision"), str)
        and review.get("decision") in REVIEW_DECISIONS
        and _timing_findings_valid(review.get("timing_findings") or {})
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
    if explanation_required and decision not in {"NO_BETTER_EXPLANATION", "BETTER_EXPLANATION"}:
        timing["missing_information"].append(f"Clinician assessment of competing psychotic disorders is required ({COMPETING_REVIEW_ID})")
    if decision == "BETTER_EXPLANATION":
        timing["missing_information"].append("Clinician identified a better psychotic-disorder explanation; primary mood formulation requires reconsideration")
    timing.update({
        "during_activation_state": corrected.get("activation_psychosis") or "not_assessed",
        "during_depression_state": depression or ("ABSENT" if timing["presence"] == "absent" else "not_assessed"),
        "competing_explanation_status": status,
        "blocks_bipolar_ii": status != "cleared",
        "blocks_mdd": status == "better_explanation" or bool(review) and status != "cleared",
        "competing_review_id": COMPETING_REVIEW_ID,
        "review": {**review, "valid": valid, "stale": bool(review) and not valid} if review else None,
        "evidence_hash": snapshot,
        "requires_clinician_review": status != "cleared",
        "policy": "BIPOLAR_II_EPISODE_TIMING_AND_COMPETING_EXPLANATION_REVIEW",
    })
    return timing


def congruence_context_hash(answers, psychosis_review):
    """Bind P04 to both patient evidence and the clinician's effective timing review."""
    from hashlib import sha256
    import json
    return sha256(json.dumps({"evidence_hash": evidence_hash(answers),
        "psychosis_review": psychosis_review or {}}, sort_keys=True, default=str).encode()).hexdigest()


def evaluate_mood_congruence(answers, reviews, timing, *, episode_scope="assessed_depression"):
    review = (reviews or {}).get("psychosis_congruence") or {}
    context_hash = congruence_context_hash(answers, (reviews or {}).get("psychosis"))
    valid = bool(review.get("source") == "clinician" and review.get("clinician_id")
        and str(review.get("rationale") or "").strip()
        and isinstance(review.get("finding"), str) and review.get("finding") in MOOD_CONGRUENCE_VALUES
        and review.get("episode_scope") == episode_scope
        and review.get("evidence_hash") == evidence_hash(answers)
        and review.get("context_hash") == context_hash)
    applicable = timing.get("during_activation_state" if episode_scope == "assessed_activation" else "during_depression_state") == "PRESENT"
    return {"question_id": "P04", "episode_scope": episode_scope,
        "finding": review["finding"] if valid and applicable else "UNCLEAR",
        "status": "not_applicable" if not applicable else "recorded" if valid else "stale" if review else "not_assessed",
        "context_hash": context_hash, "evidence_hash": evidence_hash(answers),
        "review": {**review, "valid": valid, "stale": not valid} if review else None}


def valid_phenomenology(value):
    return (isinstance(value, dict) and set(value) == {"hallucinations", "delusions", "content"}
        and all(isinstance(value.get(key), str) and value[key] in {"PRESENT", "ABSENT", "UNCERTAIN"} for key in ("hallucinations", "delusions"))
        and isinstance(value.get("content"), str) and len(value["content"]) <= 2000)


def derive_extended_psychotic_features(answers, reviews, timing, episode, bundle, primary):
    """Describe the selected episode; psychosis classification stays in the core."""
    scope = ("assessed_activation" if (episode or {}).get("type") == "manic"
        else "assessed_depression" if (episode or {}).get("type") == "depressed" else None)
    # Psychosis is incompatible with a hypomanic classification. The existing
    # core mania boundary continues to decide that issue independently.
    applicable = bool(scope and (bundle["mania"]["met"] or bundle["mde"]["symptom_met"]))
    congruence = evaluate_mood_congruence(answers, reviews, timing, episode_scope=scope or "assessed_depression")
    if not applicable:
        congruence["status"] = "not_applicable"
    congruence["requires_phenomenology"] = True
    review = congruence.get("review") or {}
    details = review.get("phenomenology") if review.get("valid") and valid_phenomenology(review.get("phenomenology")) else None
    present_type = bool(details and details["content"].strip() and any(details[key] == "PRESENT" for key in ("hallucinations", "delusions")))
    qid = "B22" if scope == "assessed_activation" else "P06"
    state = timing.get("during_activation_state" if scope == "assessed_activation" else "during_depression_state", "not_assessed")
    held = primary in {"Psychosis review", "Causality hold"} or timing.get("competing_explanation_status") != "cleared"
    conflicts = []
    if state == "PRESENT" and details and all(details[key] == "ABSENT" for key in ("hallucinations", "delusions")):
        conflicts.append("Episode psychosis was reported, but the clinician found neither hallucinations nor delusions; reconcile these findings.")
    status = ("not_applicable" if not applicable else "not_supported" if state == "ABSENT" and not timing.get("contradictory_evidence")
        else "requires_clinician_assessment" if held or conflicts or state == "PRESENT" and not present_type
        else "supported" if state == "PRESENT" and present_type else "insufficient_evidence")
    missing = list(conflicts)
    if applicable and state == "PRESENT" and not present_type:
        missing.append("P04: establish hallucinations or delusions and describe their content during this episode.")
    if applicable and held:
        missing.append("Complete the core review of psychosis timing, competing disorders and causal explanations.")
    if applicable and state not in {"PRESENT", "ABSENT"}:
        missing.append(f"Clarify psychosis during this particular episode ({qid}).")
    if applicable and state == "PRESENT" and (congruence["status"] != "recorded" or congruence["finding"] == "UNCLEAR"):
        missing.append("P04: mood congruence remains unresolved.")
    payload = answers.get(qid) or {}
    return {"id": "psychotic_features", "label": "with psychotic features", "status": status,
        "episode_scope": scope, "temporal_status": (episode or {}).get("temporal_status", "unresolved"),
        "during_depression_state": timing.get("during_depression_state"), "during_episode_state": state,
        "psychotic_features": True if status == "supported" else False if status == "not_supported" else None,
        "mood_congruence": congruence, "phenomenology": details, "requires_clinician_validation": True,
        "evidence_question_ids": [qid] if qid in answers else [], "patient_evidence": payload.get("evidence") or payload.get("raw") or "",
        "effective_timing_review": timing.get("review"), "missing_information": missing, "conflicts": conflicts}


def derive_mdd_psychotic_features(answers, reviews, timing, *, applicable, held=False):
    congruence = evaluate_mood_congruence(answers, reviews, timing)
    state = timing.get("during_depression_state", "not_assessed")
    missing = []
    if not applicable:
        status = "not_applicable"
    elif held:
        status = "held_for_competing_explanation_review"
    elif state == "ABSENT" and not timing.get("contradictory_evidence"):
        status = "not_supported"
    elif state == "PRESENT":
        status = "supported" if timing.get("competing_explanation_status") == "cleared" else "requires_clinician_assessment"
        if status != "supported":
            missing.append("Clinician assessment of depressive-episode psychosis and competing explanations remains unresolved")
        if congruence["status"] != "recorded" or congruence["finding"] == "UNCLEAR":
            missing.append("Mood congruence during the assessed depressive episode (P04) remains unclear or unrecorded")
    else:
        status = "insufficient_evidence"
        missing.append("Psychosis during the assessed depressive episode (P06) requires clarification")
    payload = answers.get("P06") or {}
    timing_review = timing.get("review") or {}
    sources = (["P06"] if "P06" in answers or timing_review.get("valid") and "P06" in timing_review.get("timing_findings", {})
        else ["P01"] if state == "ABSENT" and timing.get("presence") == "absent" else [])
    return {"id": "psychotic_features", "label": "with psychotic features", "status": status,
        "episode_scope": "assessed_depression", "during_depression_state": state,
        "psychotic_features": True if status == "supported" else False if status == "not_supported" else None,
        "mood_congruence": congruence, "requires_clinician_validation": True,
        "evidence_question_ids": sources,
        "patient_evidence": payload.get("evidence") or payload.get("raw") or "" if isinstance(payload, dict) else "",
        "effective_timing_review": timing.get("review"), "missing_information": missing}
