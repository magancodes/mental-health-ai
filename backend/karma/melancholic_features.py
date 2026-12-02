"""Episode-specific melancholic criteria, reusing existing symptom evidence."""
from .causality import evidence_hash

FEATURES = {
    "distinct_quality": "Depressive mood has a distinct quality (profound despondency, despair, moroseness or empty mood)",
    "morning_worse": "Depression is regularly worse in the morning",
    "early_waking_two_hours": "Early waking is at least two hours before the usual waking time",
    "marked_psychomotor": "Marked psychomotor agitation or retardation is established",
    "significant_appetite_or_weight_loss": "Significant anorexia or weight loss is established",
    "excessive_guilt": "Excessive or inappropriate guilt is established",
}
GATES = {"non_reactivity": "Mood does not react to usually pleasurable stimuli", "near_total_anhedonia": "Pleasure is lost in all or almost all activities"}
QUESTIONS = ("MEL01", "MEL02", "MEL03")


def value(answers, qid):
    return (answers.get(qid) or {}).get("value")


def question_route(answers, version):
    from .mood_rules import _episode_bundle, features_from_answers
    bundle = _episode_bundle(features_from_answers(answers), mood_route_version=version)
    if not (bundle["mde"]["symptom_met"] and bundle["lifetime_mania"] == "not_met" and bundle["hypomania"]["status"] == "not_met"):
        return []
    return ["MEL01", "MEL02", "MEL03"] if any(value(answers, qid) in {"YES", "UNSURE"} for qid in QUESTIONS[:2]) else ["MEL01", "MEL02"]


def confirmation_errors(findings, context):
    errors = []
    if findings.get("most_severe_phase") is not True:
        errors.append("Establish that these findings describe the most severe phase of the assessed depressive episode.")
    if not any(findings.get(key) is True for key in GATES):
        errors.append("Near-total loss of pleasure or non-reactivity of mood must be established.")
    if sum(findings.get(key) is True for key in FEATURES) < 3:
        errors.append("At least three of the six additional melancholic features must be established.")
    return errors


def assess(answers, reviews, primary, episode):
    snapshot = evidence_hash(answers)
    review = (reviews or {}).get("specifier_melancholic_features") or {}
    context = {"id": "melancholic_features", "label": "with melancholic features", "title": "Melancholic features",
        "applicable": primary == "MDD" and (episode or {}).get("type") == "depressed", "target_disorder": primary,
        "episode_scope": "assessed_depression", "temporal_status": (episode or {}).get("temporal_status", "unresolved"), "evidence_hash": snapshot}
    valid = bool(review.get("source") == "clinician" and review.get("clinician_id")
        and str(review.get("rationale") or "").strip() and review.get("decision") in ("CONFIRM", "NOT_SUPPORTED", "DEFER")
        and review.get("target_disorder") == primary and review.get("evidence_hash") == snapshot
        and review.get("episode_scope") == "assessed_depression" and isinstance(review.get("findings"), dict))
    findings = review.get("findings") if valid else {}
    errors = confirmation_errors(findings, context) if valid and review["decision"] == "CONFIRM" else []
    if errors:
        valid = False
    if valid and review["decision"] == "NOT_SUPPORTED" and not confirmation_errors(findings, context):
        valid = False
        errors.append("The negative determination conflicts with established melancholic criteria; reconcile the findings.")
    negative_screen = all(value(answers, qid) == "NO" for qid in QUESTIONS[:2])
    status = ("not_applicable" if not context["applicable"] else "supported" if valid and review["decision"] == "CONFIRM"
        else "not_supported" if valid and review["decision"] == "NOT_SUPPORTED" else "requires_clinician_review" if review or not negative_screen else "screen_negative")
    context.update(status=status, established=True if status == "supported" else False if status == "not_supported" else None,
        confirmed_count=sum(findings.get(key) is True for key in FEATURES) if valid else None,
        requires_clinician_validation=True, reason="Establish one core feature and at least three additional features during the most severe phase of this depressive episode.",
        review={**review, "valid": valid, "stale": not valid} if review else None,
        missing_information=errors + (["Clinician assessment of the qualifying features and episode phase is required."] if context["applicable"] and status not in {"supported", "not_supported"} else []),
        review_fields=[{"id": key, "label": label, "kind": "boolean"} for key, label in {
            "most_severe_phase": "All findings refer to the most severe phase of the assessed depressive episode", **GATES, **FEATURES}.items()],
        suggested_findings={key: True if value(answers, qid) == "YES" else False if value(answers, qid) == "NO" else None
            for key, qid in (("non_reactivity", "MEL01"), ("near_total_anhedonia", "MEL02"), ("morning_worse", "MEL03"))},
        evidence=[{"question_id": qid, "value": value(answers, qid), "evidence": (answers[qid].get("evidence") or answers[qid].get("raw") or "")}
            for qid in (*QUESTIONS, "D02", "D04", "D10", "D11", "D14", "D16", "D17") if qid in answers])
    return context
