"""Patient-reported tracking is distinct from clinician-reviewed daily records."""
from .causality import evidence_hash

DECISIONS = {"SUPPORTED", "NOT_SUPPORTED", "INSUFFICIENT_EVIDENCE"}
REVIEW_KEY = "pmdd_prospective"


def value(answers, qid):
    item = answers.get(qid)
    return item.get("value") if isinstance(item, dict) else item


def enough_cycles(count):
    return type(count) is int and count >= 2


def tracking_history_conflicts(answers):
    count = value(answers, "PM08")
    return (type(count) is int and count < 2) or value(answers, "PM09") == "NO"


def question_route(answers, version):
    from .mood_mvp_questions import PRIMARY_DIAGNOSIS_ROUTE
    from .menstrual_symptoms import active
    if version != PRIMARY_DIAGNOSIS_ROUTE or not active(answers, version):
        return []
    return ["PM08", "PM09"] if enough_cycles(value(answers, "PM08")) else ["PM08"]


def review_fields_valid(review):
    if not isinstance(review, dict) or not isinstance(review.get("decision"), str) or review["decision"] not in DECISIONS:
        return False
    rationale = review.get("rationale")
    if not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 2000:
        return False
    count = review.get("confirmed_symptomatic_cycles")
    if count is not None and (type(count) is not int or count < 0):
        return False
    if review.get("daily_ratings_show_cyclical_pattern") is not None and type(review["daily_ratings_show_cyclical_pattern"]) is not bool:
        return False
    if review.get("daily_ratings_reviewed") is not None and type(review["daily_ratings_reviewed"]) is not bool:
        return False
    if review.get("tracking_history_reconciled") is not None and type(review["tracking_history_reconciled"]) is not bool:
        return False
    reference = review.get("ratings_record_reference")
    if reference is not None and (not isinstance(reference, str) or len(reference) > 2000):
        return False
    if review["decision"] == "INSUFFICIENT_EVIDENCE":
        return True
    if review.get("daily_ratings_reviewed") is not True or not isinstance(reference, str) or reference.strip().lower() in {"", "none", "not sure", "unsure", "unknown", "n/a"}:
        return False
    if review["decision"] == "SUPPORTED":
        return enough_cycles(count) and review.get("daily_ratings_show_cyclical_pattern") is True
    return count is not None and (count < 2 or review.get("daily_ratings_show_cyclical_pattern") is False)


def assess_tracking(answers, version, reviews=None):
    from .mood_mvp_questions import PRIMARY_DIAGNOSIS_ROUTE
    enabled = version == PRIMARY_DIAGNOSIS_ROUTE
    applicable = bool(question_route(answers, version))
    count, pattern = value(answers, "PM08"), value(answers, "PM09")
    count_answer = answers.get("PM08")
    count_answer = count_answer if isinstance(count_answer, dict) else {}
    snapshot = evidence_hash(answers)
    review = (reviews or {}).get(REVIEW_KEY)
    valid = bool(enabled and applicable and isinstance(review, dict)
                 and review.get("source") == "clinician" and review.get("clinician_id")
                 and review.get("evidence_hash") == snapshot and review_fields_valid(review))
    # Inconsistent patient and record findings must be resolved rather than
    # silently turning a recalled pattern or a cycle count into confirmation.
    # A qualified review can resolve a patient's uncertainty without rewriting
    # it into an invented positive answer. Explicit contradictions need review.
    history_discrepancy = tracking_history_conflicts(answers) or count is None
    patient_ready = not history_discrepancy or (valid and review.get("tracking_history_reconciled") is True)
    confirmed = bool(valid and review["decision"] == "SUPPORTED" and patient_ready)
    state = "not_assessed" if not enabled or not applicable else "met" if confirmed else "not_met" if valid and review["decision"] == "NOT_SUPPORTED" else "unresolved"
    missing = []
    if applicable and not confirmed:
        if not enough_cycles(count):
            missing.append("Daily symptom ratings covering at least two symptomatic cycles are not yet established.")
        elif pattern != "YES":
            missing.append("Whether daily records show the cyclical pattern across at least two symptomatic cycles remains unresolved or unsupported.")
        if not valid:
            missing.append("Clinician review of the daily ratings is required; patient recollection or a cycle count alone cannot confirm the prospective pattern.")
        elif review["decision"] == "INSUFFICIENT_EVIDENCE":
            missing.append("The clinician found the prospective records insufficient; further daily ratings or clarification are required.")
        elif state == "not_met":
            missing.append("Reviewed daily ratings do not confirm the reported pattern; reconcile prospective and retrospective evidence.")
        if valid and review["decision"] == "SUPPORTED" and not patient_ready:
            missing.append("Resolve conflicting or unasked tracking history before using the prospective confirmation.")
    evidence = [{"question_id":qid, **answers[qid]} for qid in ("PM08", "PM09") if isinstance(answers.get(qid), dict)]
    return {"state":state,"implementation_status":"implemented" if enabled else "deferred", "minimum_symptomatic_cycles":2,
            "patient_reported_cycle_count":count if type(count) is int else None,"patient_reported_pattern":pattern,
            "patient_reported_cycle_count_text":count_answer.get("evidence") or count_answer.get("raw"),
            "patient_history_discrepancy":history_discrepancy,
            "confirmed_symptomatic_cycles":review.get("confirmed_symptomatic_cycles") if valid else None,
            "prospectively_confirmed":confirmed,"evidence":evidence,"evidence_hash":snapshot,
            "review":{**review,"valid":valid,"stale":not valid} if isinstance(review, dict) else None,
            "missing_information":missing,"requires_clinician_review":bool(applicable and not confirmed)}
