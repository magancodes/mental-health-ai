"""Clinician establishment of a recurring, polarity-specific seasonal pattern."""
import calendar
from datetime import date
from .causality import evidence_hash
from .mdd_context_specifiers import known

RULESET = "seasonal_pattern_longitudinal_v2"
CRITERIA = {
    "qualifying_episodes_reviewed": "Full episode qualification and chronology have been reviewed",
    "regular_seasonal_onset": "Episodes of this type/polarity regularly begin at a characteristic time of year",
    "pattern_for_two_years": "The pattern has been established across at least two years",
    "no_nonseasonal_same_polarity_two_years": "No nonseasonal episodes of this polarity occurred during the last two years",
    "lifetime_seasonal_predominance": "Seasonal episodes of this polarity substantially outnumber nonseasonal episodes over the lifetime",
    "seasonal_stressors_excluded": "Recurring seasonal psychosocial circumstances do not better explain the pattern",
}


def value(answers, qid):
    return (answers.get(qid) or {}).get("value")


def question_route(answers, version):
    from .mood_rules import _episode_bundle, features_from_answers
    bundle = _episode_bundle(features_from_answers(answers), mood_route_version=version)
    if not (bundle["mania"]["met"] or bundle["hypomania"]["met"] and bundle["mde"]["symptom_met"] or
            bundle["mde"]["symptom_met"] and bundle["lifetime_mania"] == "not_met" and bundle["hypomania"]["status"] == "not_met"):
        return []
    return ["SEA01", "SEA02", "SEA03", "SEA04"] if value(answers, "SEA01") in {"YES", "UNSURE"} else ["SEA01"]


def confirmation_errors(findings, context):
    errors = [label + "." for key, label in CRITERIA.items() if findings.get(key) is not True]
    if findings.get("episode_type") not in context["allowed_episode_types"]:
        errors.append("Choose a qualifying episode type consistent with the underlying disorder.")
    count = findings.get("seasonal_episodes_two_years")
    if type(count) is not int or count < 2:
        errors.append("Establish at least two qualifying seasonal episodes across the two-year pattern.")
    for key in ("onset_season", "recovery_season"):
        if not isinstance(findings.get(key), str) or not known(findings[key]):
            errors.append("Specify the characteristic onset and recovery seasons.")
    recovery = findings.get("recovery_pattern")
    if recovery not in ("FULL_REMISSION", "POLARITY_SWITCH") or context["target_disorder"] == "MDD" and recovery != "FULL_REMISSION":
        errors.append("Establish characteristic full remission, or an opposite-pole switch for bipolar disorder.")
    if context["target_disorder"] == "MDD" and not context["recurrent_mdd_established"]:
        errors.append("Establish/reconcile recurrent qualifying MDD episode history and separation (E04–E03) before confirming seasonal pattern.")
    return errors


def assess(answers, reviews, primary):
    from .chronic_duration import reference_date
    from .mdd_course import derive_mdd_course
    end = date.fromisoformat((answers.get("SEA01") or {}).get("assessment_reference_date") or reference_date())
    start = end.replace(year=end.year - 2, day=min(end.day, calendar.monthrange(end.year - 2, end.month)[1]))
    allowed = ["depressed"] if primary == "MDD" else ["depressed", "hypomanic"] if primary == "Bipolar II" else ["depressed", "manic", "hypomanic"]
    context = {"id": "seasonal_pattern", "label": "with seasonal pattern", "status": "not_assessed", "target_disorder": primary,
        "episode_scope": "longitudinal", "temporal_status": "longitudinal_pattern", "applicable": primary in {"MDD", "Bipolar I", "Bipolar II"},
        "requires_structured_findings": True, "ruleset": RULESET, "evidence_hash": evidence_hash(answers),
        "window_start": start.isoformat(), "window_end": end.isoformat(), "allowed_episode_types": allowed,
        "recurrent_mdd_established": derive_mdd_course(answers, eligible=primary == "MDD")["course"] == "recurrent"}
    review = ((reviews or {}).get("mdd_context_specifiers") or {}).get("seasonal_pattern") or {}
    valid = bool(review.get("source") == "clinician" and review.get("clinician_id") and str(review.get("rationale") or "").strip()
        and review.get("decision") in ("CONFIRM", "NOT_SUPPORTED", "DEFER") and review.get("ruleset") == RULESET
        and review.get("target_disorder") == primary and review.get("episode_scope") == "longitudinal"
        and review.get("evidence_hash") == context["evidence_hash"] and review.get("window_end") == context["window_end"]
        and isinstance(review.get("findings"), dict))
    findings = review.get("findings") if valid else {}
    errors = confirmation_errors(findings, context) if valid and review["decision"] == "CONFIRM" else []
    if errors:
        valid = False
    if valid and review["decision"] == "NOT_SUPPORTED" and not confirmation_errors(findings, context):
        valid = False
        errors.append("The negative determination conflicts with established seasonal criteria; reconcile the findings.")
    screen = value(answers, "SEA01")
    status = ("not_applicable" if not context["applicable"] else "supported" if valid and review["decision"] == "CONFIRM"
        else "not_supported" if valid and review["decision"] == "NOT_SUPPORTED" else "requires_clinician_review" if review or screen in {"YES", "UNSURE"}
        else "not_triggered" if screen == "NO" else "not_assessed")
    context.update(status=status, established=True if status == "supported" else False if status == "not_supported" else None,
        trigger=True if screen == "YES" else False if screen == "NO" else None, requires_clinician_validation=True,
        missing_information=errors + (["Establish the two-year pattern, index polarity, characteristic recovery and lifetime predominance; a single seasonal episode is insufficient."] if context["applicable"] and status in {"requires_clinician_review", "not_assessed"} else [])
            + (["Recurrent qualifying MDD episode history and separation (E04–E03) remain unresolved."] if primary == "MDD" and not context["recurrent_mdd_established"] and status == "requires_clinician_review" else []),
        review={**review, "valid": valid, "stale": not valid} if review else None,
        episode_type=findings.get("episode_type") if valid else None,
        review_fields=[{"id": "episode_type", "label": "Episode type whose seasonal pattern is assessed", "kind": "choice", "options": [{"value": kind, "label": {"depressed": "Major depressive episode", "manic": "Manic episode", "hypomanic": "Hypomanic episode"}[kind]} for kind in allowed]},
            {"id": "seasonal_episodes_two_years", "label": "Qualifying seasonal episodes in the last two years", "kind": "number"},
            {"id": "onset_season", "label": "Characteristic onset season/time of year", "kind": "text"},
            {"id": "recovery_season", "label": "Characteristic recovery/switch season", "kind": "text"},
            {"id": "recovery_pattern", "label": "Characteristic recovery", "kind": "choice", "options": [{"value": "FULL_REMISSION", "label": "Full remission"}] + ([{"value": "POLARITY_SWITCH", "label": "Switch to the opposite mood pole"}] if primary != "MDD" else [])},
            *[{"id": key, "label": label, "kind": "boolean"} for key, label in CRITERIA.items()]],
        evidence=[{"question_id": qid, "value": value(answers, qid), "evidence": (answers[qid].get("evidence") or answers[qid].get("raw") or "")} for qid in ("SEA01", "SEA02", "SEA03", "SEA04") if qid in answers],
        episode_history_evidence=[{"question_id": qid, "value": value(answers, qid), "evidence": (answers[qid].get("evidence") or answers[qid].get("raw") or "")} for qid in ("E04", "E01", "E02", "E03", "E06", "D21", "B23", "D22", "B30") if qid in answers])
    return context
