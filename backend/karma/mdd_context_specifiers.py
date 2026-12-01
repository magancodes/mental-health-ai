"""Seasonal/peripartum screens with explicit clinician establishment.

No automatic seasonal threshold or postpartum window is assumed: the client
has supplied trigger/established flags, not the clinical establishment rules.
"""
from .causality import evidence_hash
import math

SPECIFIERS = {
    "seasonal_pattern": {"screen": "SEA01", "questions": ("SEA01", "SEA02", "SEA03", "SEA04"),
        "label": "with seasonal pattern"},
    "peripartum_onset": {"screen": "PP01", "questions": ("PP01", "PP02", "PP03"),
        "label": "with peripartum onset"},
}
DECISIONS = {"CONFIRM", "NOT_SUPPORTED", "DEFER"}
RULESET = "clinician_determination_v1"


def onset_timing_valid(phase, amount, unit):
    if phase not in ("PREGNANCY", "POSTPARTUM") or type(amount) not in (int, float) or not math.isfinite(amount) or amount < 0:
        return False
    if unit == "TRIMESTER":
        return phase == "PREGNANCY" and amount in (1, 2, 3)
    return isinstance(unit, str) and unit in ("DAYS", "WEEKS", "MONTHS")


def value(answers, qid):
    entry = answers.get(qid)
    return entry.get("value") if isinstance(entry, dict) else entry


def known(value):
    return value is not None and str(value).strip().upper() not in {
        "", "UNKNOWN", "UNSURE", "NOT SURE", "I DON'T KNOW", "NOT_ASKED",
    }


def question_route(answers, *, mood_route_version):
    from .mood_rules import _episode_bundle, features_from_answers
    bundle = _episode_bundle(features_from_answers(answers), mood_route_version=mood_route_version)
    if not (bundle["mde"]["symptom_met"] and bundle["lifetime_mania"] == "not_met"
            and bundle["hypomania"]["status"] == "not_met"):
        return []
    route = ["SEA01"]
    if value(answers, "SEA01") in {"YES", "UNSURE"}:
        route.extend(("SEA02", "SEA03", "SEA04"))
    route.append("PP01")
    if value(answers, "PP01") in {"YES", "UNSURE"}:
        route.append("PP02")
        if value(answers, "PP02") in {"PREGNANCY", "POSTPARTUM"}:
            route.append("PP03")
    return route


def assess_context_specifiers(answers, reviews, *, applicable, temporal_status, enabled_specifiers=None):
    snapshot = evidence_hash(answers)
    saved = (reviews or {}).get("mdd_context_specifiers") or {}
    results = {}
    for specifier, spec in SPECIFIERS.items():
        if enabled_specifiers is not None and specifier not in enabled_specifiers:
            from .specifier_config import deferred_finding
            results[specifier] = deferred_finding(specifier)
            continue
        screen = value(answers, spec["screen"])
        review = saved.get(specifier) or {}
        valid = bool(review.get("source") == "clinician" and review.get("clinician_id")
            and isinstance(review.get("decision"), str) and review["decision"] in DECISIONS
            and str(review.get("rationale") or "").strip()
            and review.get("specifier") == specifier
            and review.get("episode_scope") == "assessed_depression"
            and review.get("evidence_hash") == snapshot)
        if valid and review["decision"] == "CONFIRM" and specifier == "peripartum_onset":
            valid = onset_timing_valid(review.get("onset_phase"), review.get("onset_interval"), review.get("onset_unit"))
        missing = []
        if not applicable:
            status, established = "not_applicable", None
        elif valid and review["decision"] == "CONFIRM":
            status, established = "supported", True
        elif valid and review["decision"] == "NOT_SUPPORTED":
            status, established = "not_supported", False
        elif review:
            status, established = "requires_clinician_review", None
            missing.append("Clinician determination deferred" if valid else "Evidence changed or review invalid; clinician re-review required")
        elif screen == "NO":
            status, established = "not_triggered", False
        else:
            status, established = "insufficient_evidence", None
        if applicable and established is None:
            if screen not in {"YES", "NO"}:
                missing.append(f"{spec['screen']} screen unanswered or uncertain")
            if specifier == "seasonal_pattern" and screen in {"YES", "UNSURE"}:
                for qid in ("SEA02", "SEA03", "SEA04"):
                    if not known(value(answers, qid)):
                        missing.append(f"Seasonal longitudinal evidence ({qid}) unresolved")
                missing.append("Clinician determination of seasonal-pattern criteria required")
            if specifier == "peripartum_onset" and screen in {"YES", "UNSURE"}:
                phase = value(answers, "PP02")
                if phase not in {"PREGNANCY", "POSTPARTUM"}:
                    missing.append("Pregnancy versus postpartum onset (PP02) unresolved or inconsistent with the screen")
                if phase in {"PREGNANCY", "POSTPARTUM"} and not known(value(answers, "PP03")):
                    missing.append("Pregnancy stage or interval after delivery (PP03) unresolved")
                missing.append("Clinician determination of pregnancy/postpartum onset timing required")
        evidence = []
        for qid in spec["questions"]:
            entry = answers.get(qid)
            if isinstance(entry, dict):
                evidence.append({"question_id": qid, "value": entry.get("value"),
                    "evidence": entry.get("evidence") or entry.get("raw") or ""})
        results[specifier] = {"id": specifier, "label": spec["label"], "status": status,
            "trigger": True if screen == "YES" else False if screen == "NO" else None,
            "established": established, "episode_scope": "assessed_depression",
            "temporal_status": temporal_status, "evidence": evidence,
            "missing_information": missing, "evidence_hash": snapshot,
            "requires_clinician_validation": True, "ruleset": RULESET,
            "establishment_basis": "clinician_determination" if established is True else None,
            "review": {**review, "valid": valid, "stale": not valid} if review else None}
    results["seasonal_pattern"]["episode_history_evidence"] = [
        {"question_id": qid, "value": value(answers, qid),
            "evidence": (answers[qid].get("evidence") or answers[qid].get("raw") or "") if isinstance(answers[qid], dict) else ""}
        for qid in ("E04", "E01", "E02", "E03") if qid in answers and results["seasonal_pattern"]["status"] != "deferred"]
    if results["peripartum_onset"]["status"] != "deferred":
        results["peripartum_onset"]["onset_phase"] = value(answers, "PP02")
        r = results["peripartum_onset"].get("review") or {}
        results["peripartum_onset"]["effective_onset_phase"] = r.get("onset_phase") if r.get("valid") and r.get("decision") == "CONFIRM" else value(answers, "PP02")
        results["peripartum_onset"]["effective_onset_timing"] = r.get("onset_timing") if r.get("valid") and r.get("decision") == "CONFIRM" else value(answers, "PP03")
    return results
