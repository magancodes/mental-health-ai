"""Verified onset of the relevant episode, distinct from later worsening."""
import re
from .causality import evidence_hash

RULESET = "peripartum_episode_onset_v2"
CRITERIA = {
    "episode_identity_verified": "The timing belongs to the assessed current or most recent qualifying episode",
    "onset_not_only_worsening": "This is the onset of that episode, rather than later worsening of an already established episode",
    "timing_verified": "Pregnancy/postpartum onset timing has been clinically verified",
    "other_explanations_reviewed": "Perinatal medical conditions, delirium and non-episode postpartum mood changes have been considered",
}


def value(answers, qid):
    return (answers.get(qid) or {}).get("value")


def index_episode(features, bundle, episode):
    if (episode or {}).get("type") in {"depressed", "manic", "hypomanic"} and episode.get("temporal_status") != "unresolved":
        return episode
    from .episode_timing import assessed_activation_episode
    activation = assessed_activation_episode(features, bundle)
    if activation["qualifies"] and activation["temporal_status"] == "historical" and not bundle["mde"]["symptom_met"]:
        # Capture the identified historical activation period without claiming
        # it is active or inferring remission. Index status still needs review.
        return activation
    return {"type": "not_yet_determined", "temporal_status": "unresolved"}


def question_route(answers, version):
    from .mood_rules import _episode_bundle, features_from_answers
    from .episode_timing import derive_episode_classification
    features = features_from_answers(answers)
    bundle = _episode_bundle(features, mood_route_version=version)
    index = index_episode(features, bundle, derive_episode_classification(features, bundle))
    if index["type"] not in {"depressed", "manic", "hypomanic"}:
        return []
    return ["PP01"] + (["PP02"] + (["PP03"] if value(answers, "PP02") in {"PREGNANCY", "POSTPARTUM"} else []) if value(answers, "PP01") in {"YES", "UNSURE"} else [])


def timing_valid(phase, amount, unit):
    from .mdd_context_specifiers import onset_timing_valid
    if not isinstance(unit, str) or not onset_timing_valid(phase, amount, unit):
        return False
    if phase == "POSTPARTUM":
        return unit == "DAYS" and amount <= 28 or unit == "WEEKS" and amount <= 4
    return phase == "PREGNANCY"


def confirmation_errors(findings, context):
    errors = [label + "." for key, label in CRITERIA.items() if findings.get(key) is not True]
    if context.get("episode_type") not in {"depressed", "manic", "hypomanic"}:
        errors.append("Identify the qualifying current or most recent episode before establishing onset.")
    if context.get("target_disorder") == "MDD" and context.get("episode_type") != "depressed" or context.get("target_disorder") == "Bipolar II" and context.get("episode_type") == "manic":
        errors.append("The episode type conflicts with the underlying disorder; clarify it in the core pathway.")
    if not context.get("core_exclusions_cleared"):
        errors.append("Resolve the assessed episode's causal exclusions in the core pathway.")
    if not timing_valid(findings.get("onset_phase"), findings.get("onset_interval"), findings.get("onset_unit")):
        errors.append("Establish onset during pregnancy or within four weeks (28 days) after delivery; postpartum month estimates need clarification in days or weeks.")
    return errors


def patient_onset_hint(answers):
    phase = value(answers, "PP02")
    if phase not in {"PREGNANCY", "POSTPARTUM"}:
        return {}
    result = {"onset_phase": phase}
    text = str(value(answers, "PP03") or "")
    from .chronic_duration import parse_timeline
    duration = parse_timeline(text)
    if duration and duration["kind"] == "duration" and duration["lower"] == duration["upper"] and not duration.get("lower_exclusive") and not duration.get("upper_exclusive"):
        unit = {"day": "DAYS", "week": "WEEKS", "month": "MONTHS"}.get(duration["unit"])
        if unit and (phase == "PREGNANCY" or unit in {"DAYS", "WEEKS"}):
            result.update(onset_interval=duration["lower"], onset_unit=unit)
    if phase == "PREGNANCY":
        trimester = re.fullmatch(r"\s*(first|second|third|[123])\s+trimester\s*[.!]?", text, re.I)
        if trimester:
            amount = {"first": 1, "second": 2, "third": 3}.get(trimester[1].lower(), trimester[1])
            result.update(onset_interval=int(amount), onset_unit="TRIMESTER")
    return result


def assess(answers, reviews, primary, features, bundle, episode, exclusions):
    index = index_episode(features, bundle, episode)
    kind = index["type"]
    scope = "assessed_depression" if kind == "depressed" else "assessed_activation" if kind in {"manic", "hypomanic"} else None
    snapshot = evidence_hash(answers)
    context = {"id": "peripartum_onset", "label": "with peripartum onset", "target_disorder": primary,
        "applicable": primary in {"MDD", "Bipolar I", "Bipolar II"}, "episode_type": kind, "episode_scope": scope,
        "temporal_status": index["temporal_status"], "requires_structured_findings": True, "ruleset": RULESET,
        "core_exclusions_cleared": bool((exclusions.get(scope) or {}).get("cleared")), "evidence_hash": snapshot}
    review = ((reviews or {}).get("mdd_context_specifiers") or {}).get("peripartum_onset") or {}
    valid = bool(review.get("source") == "clinician" and review.get("clinician_id") and str(review.get("rationale") or "").strip()
        and review.get("decision") in ("CONFIRM", "NOT_SUPPORTED", "DEFER") and review.get("ruleset") == RULESET
        and review.get("target_disorder") == primary and review.get("episode_scope") == scope and review.get("episode_type") == kind
        and review.get("evidence_hash") == snapshot and isinstance(review.get("findings"), dict))
    findings = review.get("findings") if valid else {}
    errors = confirmation_errors(findings, context) if valid and review["decision"] == "CONFIRM" else []
    if valid and review["decision"] == "NOT_SUPPORTED" and not confirmation_errors(findings, context):
        errors.append("The negative determination conflicts with the established onset criteria; reconcile the review.")
    if errors:
        valid = False
    screen = value(answers, "PP01")
    status = ("not_applicable" if not context["applicable"] else "insufficient_evidence" if scope is None
        else "supported" if valid and review["decision"] == "CONFIRM" else "not_supported" if valid and review["decision"] == "NOT_SUPPORTED"
        else "requires_clinician_review" if review or screen in {"YES", "UNSURE"} else "not_triggered" if screen == "NO" else "not_assessed")
    onset = patient_onset_hint(answers)
    effective_phase = findings.get("onset_phase") if valid and review["decision"] == "CONFIRM" else value(answers, "PP02")
    effective_time = review.get("onset_timing") if valid and review["decision"] == "CONFIRM" else value(answers, "PP03")
    context.update(status=status, established=True if status == "supported" else False if status == "not_supported" else None,
        trigger=True if screen == "YES" else False if screen == "NO" else None, onset_phase=value(answers, "PP02"),
        effective_onset_phase=effective_phase, effective_onset_timing=effective_time, suggested_onset=onset,
        review_fields=[{"id": key, "label": label, "kind": "boolean"} for key, label in CRITERIA.items()],
        requires_clinician_validation=True, establishment_basis="clinician_verified_episode_onset" if status == "supported" else None,
        missing_information=errors + (["Clinically verify the relevant episode, first onset versus worsening, and pregnancy/four-week postpartum eligibility."] if context["applicable"] and status in {"requires_clinician_review", "insufficient_evidence", "not_assessed"} else []),
        review={**review, "valid": valid, "stale": not valid} if review else None,
        evidence=[{"question_id": qid, "value": value(answers, qid), "evidence": (answers[qid].get("evidence") or answers[qid].get("raw") or "")}
            for qid in ("PP01", "PP02", "PP03", "D21", "B23", "D22", "B30") if qid in answers])
    return context
