"""Bipolar I remission evidence, separate from lifetime/selected-episode criteria.

The supplied reference accepts a clinician-established remission flag but does
not define automatic residual-symptom/duration thresholds. Screens therefore
never confirm remission. No new current-state screening branch is introduced.
"""
from .causality import evidence_hash

DECISIONS = {"PARTIAL", "FULL", "NOT_IN_REMISSION", "UNRESOLVED"}


def value(answers, qid):
    item = answers.get(qid)
    if qid == "REM02" and not duration_current(answers):
        return None
    return item.get("value") if isinstance(item, dict) else item


def residual_hash(answers):
    return evidence_hash({"REM01": answers.get("REM01")})


def duration_current(answers):
    item = answers.get("REM02")
    return isinstance(item, dict) and item.get("remission_parent_hash") == residual_hash(answers)


def known_duration(v):
    return isinstance(v, str) and v.strip().upper() not in {"", "UNSURE", "NOT SURE", "UNKNOWN", "NOT_ASKED"}


def validate_duration_detail(details, reply):
    item = details.get("recovery_duration") if isinstance(details, dict) else None
    if isinstance(item, dict) and isinstance(item.get("value"), str) and known_duration(item["value"]) and item.get("evidence") == item["value"] and item["value"] in reply:
        return {"recovery_duration": {"value": item["value"], "evidence": item["value"]}}
    return {}


def recovery_duration(answers):
    payload = answers.get("REM01") or {}
    explicit = payload.get("details", {}).get("recovery_duration") if isinstance(payload, dict) else None
    if explicit:
        return explicit["value"], "REM01"
    return value(answers, "REM02"), "REM02"


def eligible(features, bundle):
    return bool(bundle["mania"]["met"] and features.get("activation_period_timing") == "PAST"
        and not (bundle["mde"]["symptom_met"] and features.get("depressive_period_timing") == "CURRENT"))


def remission_question_route(answers):
    from .mood_rules import _episode_bundle, features_from_answers
    from .mood_mvp_questions import MOOD_EPISODE_ROUTE
    features = features_from_answers(answers)
    if not eligible(features, _episode_bundle(features, mood_route_version=MOOD_EPISODE_ROUTE)):
        return []
    route = ["REM01"]
    duration, source = recovery_duration(answers)
    if value(answers, "REM01") in {"SOME_REMAIN", "MOSTLY_USUAL"} and not (source == "REM01" and known_duration(duration)):
        route.append("REM02")
    return route


def confirmation_ready(answers, decision, current_full_episode_absent, residual_symptoms_absent):
    if decision not in {"FULL", "PARTIAL"}:
        return True
    residual = value(answers, "REM01")
    if current_full_episode_absent is not True or residual not in {"SOME_REMAIN", "MOSTLY_USUAL"} or not known_duration(recovery_duration(answers)[0]):
        return False
    return decision != "FULL" or residual == "MOSTLY_USUAL" and residual_symptoms_absent is True


def assess_remission(answers, reviews, features, bundle, *, enabled):
    applicable = enabled and eligible(features, bundle)
    snapshot = evidence_hash(answers)
    review = (reviews or {}).get("bipolar_remission") or {}
    valid = bool(applicable and review.get("source") == "clinician" and review.get("clinician_id")
        and review.get("decision") in DECISIONS and str(review.get("rationale") or "").strip()
        and review.get("evidence_hash") == snapshot
        and confirmation_ready(answers, review.get("decision"), review.get("current_full_episode_absent"), review.get("residual_symptoms_absent")))
    decision = review.get("decision") if valid else None
    remission = {"FULL":"full", "PARTIAL":"partial"}.get(decision)
    residual = value(answers, "REM01")
    duration, duration_source = recovery_duration(answers)
    missing = []
    if applicable and decision not in {"FULL", "PARTIAL", "NOT_IN_REMISSION"}:
        if residual not in {"MOST_REMAIN", "SOME_REMAIN", "MOSTLY_USUAL"}:
            missing.append("Current residual symptoms/recovery remain unresolved (REM01)")
        if residual in {"SOME_REMAIN", "MOSTLY_USUAL"} and not known_duration(duration):
            missing.append("Duration of the residual-symptom/recovery state remains unresolved (REM02)")
        missing.append("Clinician determination required: establish whether a current full mood episode is absent and assess remission. Past mania ending does not establish remission.")
    if applicable and residual == "MOST_REMAIN" and decision != "NOT_IN_REMISSION":
        missing.append("Most symptoms still reported: clinician assessment of current episode required; no additional current-state screening question was added.")
    return {"applicable": applicable, "status": "not_applicable" if not applicable else "supported" if remission else "not_supported" if decision == "NOT_IN_REMISSION" else "requires_clinician_review",
        "remission": remission, "current_episode_status": "no_full_episode_clinician_confirmed" if remission else "requires_assessment" if decision == "NOT_IN_REMISSION" else "not_yet_determined",
        "residual_symptoms": residual, "duration": duration, "duration_source_question_id": duration_source if known_duration(duration) else None,
        "evidence": [{"question_id": q, "value": value(answers,q), "evidence": (answers[q].get("evidence") or answers[q].get("raw") or "") if isinstance(answers[q], dict) else "",
            **({"stale": True} if q == "REM02" and not duration_current(answers) else {})} for q in ("REM01","REM02") if q in answers],
        "evidence_hash": snapshot, "basis": "clinician_determination" if remission else None,
        "review": {**review, "valid": valid, "stale": not valid} if review else None,
        "missing_information": missing, "requires_clinician_validation": True}
