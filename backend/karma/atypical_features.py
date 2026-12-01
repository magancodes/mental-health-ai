"""Separate episode and chronic PDD assessments using existing questions/reviews."""
from .causality import evidence_hash

FEATURES = {
    "increased_appetite_or_weight_gain": "Increased appetite or clinically significant weight gain",
    "hypersomnia": "Excessive sleep is established",
    "leaden_limbs": "Heavy, leaden feelings in the arms or legs",
    "longstanding_impairing_rejection_sensitivity": "Rejection sensitivity persists outside mood episodes and significantly impairs social or occupational functioning",
}


def value(answers, qid):
    return (answers.get(qid) or {}).get("value")


def patient_scope(answers, version):
    from .mood_rules import _episode_bundle, features_from_answers
    bundle = _episode_bundle(features_from_answers(answers), mood_route_version=version)
    return "assessed_depression" if bundle["mde"]["symptom_met"] else "chronic_depression"


def question_route(answers, version):
    from .chronic_mood import pdd_context_applicable
    from .mood_rules import _episode_bundle, features_from_answers
    bundle = _episode_bundle(features_from_answers(answers), mood_route_version=version)
    if bundle["lifetime_mania"] != "not_met" or bundle["hypomania"]["status"] != "not_met":
        return []
    if not bundle["mde"]["symptom_met"] and not pdd_context_applicable(answers, version):
        return []
    # Non-reactivity denied even in the worst depressive phase supplies useful
    # reactivity evidence. Frequency/whole-period eligibility stays clinical.
    reuse_reactivity = patient_scope(answers, version) == "assessed_depression" and value(answers, "MEL01") == "NO"
    return ([] if reuse_reactivity else ["AT01"]) + ["AT04", "AT05"]


def confirmation_errors(findings, context):
    errors = []
    if findings.get("mood_reactivity") is not True:
        errors.append("Preserved mood reactivity is required.")
    if findings.get("majority_of_days") is not True:
        errors.append("Establish that the atypical features predominate on most days of the assessed episode or chronic presentation.")
    if sum(findings.get(key) is True for key in FEATURES) < 2:
        errors.append("At least two of the four qualifying atypical features are required.")
    if findings.get("same_period_exclusions_cleared") is not True or context.get("same_period_exclusion"):
        errors.append("Resolve melancholic or catatonic features in the same assessed period before establishing atypical features.")
    return errors


def recorded_episode_exclusion(answers, reviews):
    """An existing clinical finding remains relevant when its display is disabled."""
    from .melancholic_features import confirmation_errors as melancholic_errors
    from .catatonia import confirmation_errors as catatonia_errors
    for key, validate in (("melancholic_features", melancholic_errors), ("catatonia", catatonia_errors)):
        review = (reviews or {}).get("specifier_" + key) or {}
        if (review.get("source") == "clinician" and review.get("clinician_id") and str(review.get("rationale") or "").strip()
                and review.get("decision") == "CONFIRM" and review.get("target_disorder") == "MDD"
                and review.get("episode_scope") == "assessed_depression" and review.get("evidence_hash") == evidence_hash(answers)
                and isinstance(review.get("findings"), dict) and not validate(review["findings"], {})):
            return {"specifier": key, "rationale": review["rationale"], "clinician_id": review["clinician_id"]}
    return None


def assess(answers, reviews, *, target, applicable, scope, version, excluded=False, underlying_ready=True):
    exclusion_review = recorded_episode_exclusion(answers, reviews) if applicable else None
    if exclusion_review:
        from .mixed_features import pdd_relation
        same_period = scope == "assessed_depression" or pdd_relation(answers, reviews)["value"] == "YES"
        excluded = excluded or same_period
        if not same_period:
            exclusion_review = None
    key = "specifier_atypical_features" + (":PDD" if target == "PDD" else "")
    review = (reviews or {}).get(key) or {}
    snapshot = evidence_hash(answers)
    context = {"id": "atypical_features", "label": "with atypical features", "title": "Atypical features",
        "target_disorder": target, "episode_scope": scope, "applicable": applicable, "evidence_hash": snapshot,
        "review_key": key,
        "exclusion_review": exclusion_review,
        "same_period_exclusion": excluded, "requires_clinician_validation": True}
    valid = bool(review.get("source") == "clinician" and review.get("clinician_id") and str(review.get("rationale") or "").strip()
        and review.get("decision") in ("CONFIRM", "NOT_SUPPORTED", "DEFER") and review.get("evidence_hash") == snapshot
        and review.get("target_disorder") == target and review.get("episode_scope") == scope and isinstance(review.get("findings"), dict))
    findings = review.get("findings") if valid else {}
    errors = confirmation_errors(findings, context) if valid and review["decision"] == "CONFIRM" else []
    if errors:
        valid = False
    if valid and review["decision"] == "NOT_SUPPORTED" and not confirmation_errors(findings, context):
        valid = False
        errors.append("The negative determination conflicts with the established atypical criteria; reconcile the findings.")
    status = ("not_applicable" if not applicable else "supported" if valid and review["decision"] == "CONFIRM"
        else "not_supported" if valid and review["decision"] == "NOT_SUPPORTED" else "requires_clinician_review")
    suggestions = {}
    asked_scope = (answers.get("AT01") or {}).get("atypical_patient_scope")
    if asked_scope == scope:
        suggestions["mood_reactivity"] = True if value(answers, "AT01") == "YES" else False if value(answers, "AT01") == "NO" else None
    if scope == "assessed_depression":
        if value(answers, "MEL01") == "NO":
            suggestions.setdefault("mood_reactivity", True)
        from .depressive_details import collect_details
        details = collect_details(answers)
        appetite = details["D10"]["findings"]["appetite_direction"]
        sleep = details["D04"]["findings"]["sleep_direction"]
        if appetite["value"] == "INCREASED" and not appetite["conflict"]:
            suggestions["increased_appetite_or_weight_gain"] = True
        if sleep["value"] == "INCREASED" and not sleep["conflict"]:
            suggestions["hypersomnia"] = True
    if (answers.get("AT04") or {}).get("atypical_patient_scope") == scope:
        suggestions["leaden_limbs"] = True if value(answers, "AT04") == "YES" else False if value(answers, "AT04") == "NO" else None
    if value(answers, "AT05") == "YES":
        suggestions["longstanding_impairing_rejection_sensitivity"] = True
    context.update(status=status, established=True if status == "supported" else False if status == "not_supported" else None,
        confirmed_count=sum(findings.get(key) is True for key in FEATURES) if valid else None,
        reason="Verify mood reactivity, at least two qualifying features, predominance on most days and the same-period exclusions.",
        missing_information=errors, suggested_findings=suggestions,
        review_fields=[{"id": name, "label": label, "kind": "boolean"} for name, label in {
            "mood_reactivity": "Mood brightens in response to positive events", "majority_of_days": "These features predominate on most days of this assessed period",
            **FEATURES, "same_period_exclusions_cleared": "Melancholic and catatonic features have been excluded during this same period"}.items()],
        review={**review, "valid": valid, "stale": not valid} if review else None,
        evidence=[{"question_id": qid, "value": value(answers, qid), "evidence": (answers[qid].get("evidence") or answers[qid].get("raw") or "")}
            for qid in ("AT01", "AT04", "AT05", "MEL01", "D04", "D10", "D11", "PDD01", "PDD02") if qid in answers])
    if target == "PDD":
        context.update(diagnosis_confirmed=False, standard_pdd_specifier=True)
        if status == "supported" and not underlying_ready:
            context.update(criteria_status="supported", status="requires_clinician_review", established=None)
    return context
