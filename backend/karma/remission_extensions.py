"""Clinician-established current recovery state; core disorder/episode facts stay intact."""
from .bipolar_remission import DECISIONS, value, recovery_duration, known_duration
from .causality import evidence_hash

RULESET = "disorder_remission_v2"
FIELDS = [
    {"id": "underlying_disorder_verified", "kind": "boolean", "label": "The underlying disorder, qualifying previous episode or historical continuous chronic span, and causal exclusions have been clinically verified"},
    {"id": "index_period_verified", "kind": "boolean", "label": "Recovery relates to the immediately previous episode or established chronic depressive period"},
    {"id": "current_full_episode_absent", "kind": "boolean", "label": "Current assessment excludes a full mood episode (and ongoing full PDD criteria when reviewing PDD)"},
    {"id": "symptom_state", "kind": "choice", "label": "Clinically assessed current symptoms", "options": [
        {"value": "RESIDUAL", "label": "Residual symptoms remain, below full diagnostic threshold"},
        {"value": "SYMPTOM_FREE", "label": "No significant signs or symptoms"},
        {"value": "FULL_CRITERIA", "label": "Full episode/disorder criteria remain"}]},
    {"id": "recovery_interval", "kind": "choice", "label": "Verified duration of the current recovery state", "options": [
        {"value": "LESS_THAN_TWO_MONTHS", "label": "Less than two calendar months"},
        {"value": "AT_LEAST_TWO_MONTHS", "label": "At least two calendar months"}]},
]


def pdd_recovery_candidate(answers, version):
    from .chronic_mood import assess_chronic_mood
    from .mood_rules import features_from_answers, _episode_bundle
    bundle = _episode_bundle(features_from_answers(answers), mood_route_version=version)
    if bundle["lifetime_mania"] != "not_met" or bundle["hypomania"]["status"] != "not_met":
        return False
    chronic = assess_chronic_mood(answers, enabled=True, duration_enabled=True,
        patient_age=(answers.get("PDD01") or {}).get("age_at_assessment"),
        features_enabled=True, gaps_enabled=True, impact_enabled=True, course_enabled=True)
    # A long recovery gap can preclude *current* PDD persistence. It does not
    # erase a potentially qualifying historical continuous span. A clinician
    # must establish that span before describing remission; the core PDD
    # candidate and its exclusions remain unchanged.
    return chronic["status"] == "supported" and all(chronic[k]["status"] == "met"
        for k in ("duration", "associated_features", "impact")) and chronic["persistence"]["status"] in {"met", "not_met"}


def candidates(answers, version, primary, features, bundle, episode, exclusions):
    from .peripartum_onset import index_episode
    index = index_episode(features, bundle, episode)
    kind = index["type"]
    contexts = []
    if primary in {"MDD", "Bipolar I", "Bipolar II"} and kind in {"depressed", "manic", "hypomanic"}:
        scope = "assessed_depression" if kind == "depressed" else "assessed_activation"
        current = (bundle["mde"]["symptom_met"] and features.get("depressive_period_timing") == "CURRENT"
            or (bundle["mania"]["met"] or bundle["hypomania"]["met"]) and features.get("activation_period_timing") == "CURRENT")
        contexts.append({"target_disorder": primary, "episode_scope": scope, "episode_type": kind,
            "core_current_full_episode": bool(current), "core_exclusions_cleared": bool((exclusions.get(scope) or {}).get("cleared"))})
    if pdd_recovery_candidate(answers, version):
        contexts.append({"target_disorder": "PDD", "episode_scope": "chronic_depression", "episode_type": "chronic_depression",
            "core_current_full_episode": bool(bundle["mde"]["symptom_met"] and features.get("depressive_period_timing") == "CURRENT"),
            # The clinician must verify the chronic causal exclusions and the
            # historical disorder; this optional finding cannot validate PDD.
            "core_exclusions_cleared": True, "diagnosis_confirmed": False})
    return contexts


def question_route(answers, version):
    from .mood_rules import features_from_answers, _episode_bundle
    features = features_from_answers(answers)
    bundle = _episode_bundle(features, mood_route_version=version)
    historical = (bundle["mde"]["symptom_met"] and features.get("depressive_period_timing") == "PAST"
        or (bundle["mania"]["met"] or bundle["hypomania"]["met"]) and features.get("activation_period_timing") == "PAST")
    current = (bundle["mde"]["symptom_met"] and features.get("depressive_period_timing") == "CURRENT"
        or (bundle["mania"]["met"] or bundle["hypomania"]["met"]) and features.get("activation_period_timing") == "CURRENT")
    if current or not (historical or pdd_recovery_candidate(answers, version)):
        return []
    duration, source = recovery_duration(answers)
    return ["REM01"] + (["REM02"] if value(answers, "REM01") in {"SOME_REMAIN", "MOSTLY_USUAL"}
        and not (source == "REM01" and known_duration(duration)) else [])


def validation_errors(decision, findings, context):
    if decision not in DECISIONS:
        return ["Choose a valid remission determination."]
    if not isinstance(findings, dict):
        return ["Clinical recovery findings must be an object."]
    for key in ("underlying_disorder_verified", "index_period_verified", "current_full_episode_absent"):
        if key in findings and findings[key] is not None and type(findings[key]) is not bool:
            return ["Recovery attestations must be true, false or unresolved."]
    if findings.get("symptom_state") not in (None, "RESIDUAL", "SYMPTOM_FREE", "FULL_CRITERIA") or findings.get("recovery_interval") not in (None, "LESS_THAN_TWO_MONTHS", "AT_LEAST_TWO_MONTHS"):
        return ["Invalid recovery symptom state or duration category."]
    if decision == "UNRESOLVED":
        return []
    if decision == "NOT_IN_REMISSION":
        if findings.get("current_full_episode_absent") is True and findings.get("symptom_state") in {"RESIDUAL", "SYMPTOM_FREE"}:
            return ["Reconcile the negative determination with the documented recovery state."]
        return []
    errors = []
    if not all(findings.get(key) is True for key in ("underlying_disorder_verified", "index_period_verified", "current_full_episode_absent")):
        errors.append("Verify the disorder, immediately previous period and current absence of full criteria.")
    if context.get("core_current_full_episode"):
        errors.append("The core assessment still identifies a current full episode; resolve its timing/current status in the core pathway first.")
    if not context.get("core_exclusions_cleared"):
        errors.append("Resolve the qualifying episode's causal exclusions first.")
    state, interval = findings.get("symptom_state"), findings.get("recovery_interval")
    if decision == "FULL" and not (state == "SYMPTOM_FREE" and interval == "AT_LEAST_TWO_MONTHS"):
        errors.append("Full remission requires at least two calendar months without significant signs or symptoms.")
    if decision == "PARTIAL" and not (state == "RESIDUAL" and interval in {"LESS_THAN_TWO_MONTHS", "AT_LEAST_TWO_MONTHS"}
            or state == "SYMPTOM_FREE" and interval == "LESS_THAN_TWO_MONTHS"):
        errors.append("Partial remission requires residual symptoms below full threshold, or less than two months without significant symptoms.")
    return errors


def assess(answers, reviews, contexts):
    snapshot = evidence_hash(answers)
    duration, source = recovery_duration(answers)
    results = []
    for base in contexts:
        context = {**base, "id": "remission", "applicable": True, "ruleset": RULESET,
            "review_key": "remission:" + base["target_disorder"], "evidence_hash": snapshot,
            "review_fields": FIELDS, "requires_structured_findings": True,
            "requires_clinician_validation": True}
        review = (reviews or {}).get(context["review_key"]) or {}
        valid = bool(review.get("source") == "clinician" and review.get("clinician_id") and str(review.get("rationale") or "").strip()
            and review.get("ruleset") == RULESET and review.get("evidence_hash") == snapshot
            and review.get("target_disorder") == context["target_disorder"] and review.get("episode_scope") == context["episode_scope"]
            and review.get("episode_type") == context["episode_type"]
            and not validation_errors(review.get("decision"), review.get("findings"), context))
        decision = review.get("decision") if valid else None
        remission = {"FULL": "full", "PARTIAL": "partial"}.get(decision)
        context.update(status="supported" if remission else "not_supported" if decision == "NOT_IN_REMISSION" else "requires_clinician_review",
            remission=remission, established=True if remission else False if decision == "NOT_IN_REMISSION" else None,
            label="in " + remission + " remission" if remission else "Partial/full remission",
            current_episode_status="no_full_episode_clinician_confirmed" if remission else "not_yet_determined",
            residual_symptoms=value(answers, "REM01"), duration=duration, duration_source_question_id=source if known_duration(duration) else None,
            evidence=[{"question_id": q, "value": value(answers, q), "evidence": (answers[q].get("evidence") or answers[q].get("raw") or "")}
                for q in ("REM01", "REM02") if q in answers],
            review={**review, "valid": valid, "stale": not valid} if review else None,
            missing_information=[] if decision in {"FULL", "PARTIAL", "NOT_IN_REMISSION"} else [
                "Clinician verification of current symptom threshold, duration and the preceding disorder/period is required; ending a past episode does not establish remission."])
        results.append(context)
    return results
