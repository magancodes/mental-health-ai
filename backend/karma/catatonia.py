"""MDD screen and dedicated clinician examination; never diagnose from a screen."""
from .causality import evidence_hash

SIGNS = {"stupor": "Stupor", "catalepsy": "Catalepsy", "waxy_flexibility": "Waxy flexibility", "mutism": "Mutism (not aphasia)",
    "negativism": "Negativism", "posturing": "Posturing", "mannerisms": "Mannerisms", "stereotypy": "Stereotypy",
    "unprovoked_agitation": "Agitation unrelated to external stimulation", "grimacing": "Grimacing",
    "echolalia": "Echolalia", "echopraxia": "Echopraxia"}
PROCEDURE = {"dedicated_assessment_completed": "Dedicated catatonia examination and relevant history/collateral have been reviewed",
    "mood_episode_association": "The catatonic syndrome is associated with this assessed depressive episode",
    "most_of_episode": "Catatonic features were present during most of the episode",
    "medical_and_delirium_review": "Medical, neurological, substance and delirium explanations have been assessed",
    "better_explanation_excluded": "A better explanation for attributing these features has been excluded",
    "current_safety_review_completed": "Current physical safety and care needs have been assessed and addressed"}


def value(answers, qid):
    return (answers.get(qid) or {}).get("value")


def question_route(answers, version):
    from .mood_rules import _episode_bundle, features_from_answers
    bundle = _episode_bundle(features_from_answers(answers), mood_route_version=version)
    if not (bundle["mde"]["symptom_met"] and bundle["lifetime_mania"] == "not_met" and bundle["hypomania"]["status"] == "not_met"):
        return []
    return ["CAT01", "CAT02", "CAT03"] + (["CAT04"] if any(value(answers, qid) in {"CURRENT", "HISTORICAL", "UNCERTAIN"} for qid in ("CAT01", "CAT02", "CAT03")) else [])


def safety_flags(answers):
    return [{"id": "CURRENT_CATATONIA_SCREEN_CONCERN", "question_id": qid, "status": "clinician_review_required",
        "message": "Current immobility or loss of speech was reported; dedicated clinical assessment is required.",
        "evidence": (answers[qid].get("evidence") or answers[qid].get("raw") or "")}
        for qid in ("CAT01", "CAT02") if value(answers, qid) == "CURRENT"]


def confirmation_errors(findings, context):
    errors = []
    if sum(findings.get(key) is True for key in SIGNS) < 3:
        errors.append("At least three distinct clinical catatonic signs must be established; the patient screen is insufficient.")
    for key in PROCEDURE:
        if findings.get(key) is not True:
            errors.append(PROCEDURE[key] + ".")
    return errors


def negative_errors(findings, context):
    return [PROCEDURE[key] + "." for key in ("dedicated_assessment_completed", "medical_and_delirium_review", "current_safety_review_completed") if findings.get(key) is not True]


def assess(answers, reviews, primary, episode):
    snapshot = evidence_hash(answers)
    review = (reviews or {}).get("specifier_catatonia") or {}
    applicable = primary == "MDD" and (episode or {}).get("type") == "depressed"
    context = {"id": "catatonia", "label": "with catatonia", "title": "Catatonia · dedicated clinician assessment", "target_disorder": primary,
        "episode_scope": "assessed_depression", "applicable": applicable, "evidence_hash": snapshot,
        "temporal_status": (episode or {}).get("temporal_status", "unresolved")}
    valid = bool(review.get("source") == "clinician" and review.get("clinician_id") and str(review.get("rationale") or "").strip()
        and review.get("decision") in ("CONFIRM", "NOT_SUPPORTED", "DEFER") and review.get("evidence_hash") == snapshot
        and review.get("target_disorder") == primary and review.get("episode_scope") == "assessed_depression" and isinstance(review.get("findings"), dict))
    findings = review.get("findings") if valid else {}
    errors = confirmation_errors(findings, context) if valid and review["decision"] == "CONFIRM" else negative_errors(findings, context) if valid and review["decision"] == "NOT_SUPPORTED" else []
    if valid and review["decision"] == "NOT_SUPPORTED" and not confirmation_errors(findings, context):
        errors.append("The negative determination conflicts with the established catatonia findings; reconcile the assessment.")
    if errors:
        valid = False
    concern = any(value(answers, qid) in {"CURRENT", "HISTORICAL", "UNCERTAIN"} for qid in ("CAT01", "CAT02", "CAT03"))
    status = ("not_applicable" if not applicable else "supported" if valid and review["decision"] == "CONFIRM"
        else "not_supported" if valid and review["decision"] == "NOT_SUPPORTED" else "requires_clinician_review" if review or concern else "not_triggered")
    context.update(status=status, established=True if status == "supported" else False if status == "not_supported" else None,
        screen_concern=concern, clinical_sign_count=sum(findings.get(key) is True for key in SIGNS) if valid else None,
        requires_clinician_validation=True, reason="Screening concerns require dedicated assessment. Establish the clinical signs, their depressive-episode association, alternative explanations and current care needs.",
        review_fields=[{"id": key, "label": label, "kind": "boolean"} for key, label in {**PROCEDURE, **SIGNS}.items()],
        suggested_findings={}, missing_information=errors,
        review={**review, "valid": valid, "stale": not valid} if review else None,
        evidence=[{"question_id": qid, "value": value(answers, qid), "evidence": (answers[qid].get("evidence") or answers[qid].get("raw") or "")}
            for qid in ("CAT01", "CAT02", "CAT03", "CAT04", "D16", "D17") if qid in answers])
    return context
