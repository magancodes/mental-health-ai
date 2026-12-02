"""Qualified longitudinal episodes, never a patient's mood-change count alone."""
import calendar
from datetime import date
from .causality import evidence_hash


def value(answers, qid):
    return (answers.get(qid) or {}).get("value")


def window(answers):
    from .chronic_duration import reference_date
    try:
        end = date.fromisoformat((answers.get("RC01") or {}).get("assessment_reference_date") or reference_date())
    except (ValueError, TypeError):
        end = date.fromisoformat(reference_date())
    start = end.replace(year=end.year - 1, day=min(end.day, calendar.monthrange(end.year - 1, end.month)[1]))
    return start, end


def question_route(answers, version):
    from .mood_rules import _episode_bundle, features_from_answers
    bundle = _episode_bundle(features_from_answers(answers), mood_route_version=version)
    if not (bundle["mania"]["met"] or bundle["hypomania"]["met"] and bundle["mde"]["symptom_met"]):
        return []
    return ["RC01", "E06"] if value(answers, "RC01") in {"FOUR_OR_MORE", "UNSURE"} else ["RC01"]


def qualified_episodes(findings, start, end):
    rows = findings.get("episodes") if isinstance(findings, dict) else None
    if not isinstance(rows, list) or len(rows) > 100:
        return [], ["Record the individual episodes (up to 100)."]
    qualified, errors = [], []
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            errors.append(f"Episode {index}: incomplete episode record.")
            continue
        try:
            onset = date.fromisoformat(row.get("start_date", ""))
            offset = date.fromisoformat(row["end_date"]) if row.get("end_date") else end
        except (ValueError, TypeError):
            errors.append(f"Episode {index}: exact onset/end dates are needed for qualification.")
            continue
        if onset > offset or offset > end:
            errors.append(f"Episode {index}: dates are reversed or in the future.")
            continue
        if row.get("episode_type") not in ("manic", "hypomanic", "depressed"):
            errors.append(f"Episode {index}: establish manic, hypomanic or major depressive episode type.")
            continue
        if not (row.get("full_criteria_met") is True and row.get("criteria_met_within_window") is True and row.get("causal_exclusions_cleared") is True):
            continue
        if offset < start or onset > end:
            continue
        duration = (offset - onset).days + 1
        minimum = {"depressed": 14, "hypomanic": 4, "manic": 7}[row["episode_type"]]
        if duration < minimum and not (row["episode_type"] == "manic" and row.get("hospitalization_required") is True):
            errors.append(f"Episode {index}: the dates do not establish the minimum qualifying duration.")
            continue
        if row["episode_type"] == "hypomanic" and (row.get("psychosis_present") is True or row.get("hospitalization_required") is True):
            errors.append(f"Episode {index}: psychosis or hospitalization is incompatible with a hypomanic episode classification.")
            continue
        qualified.append({**row, "_start": onset, "_end": offset})
    qualified.sort(key=lambda row: row["_start"])
    for previous, current in zip(qualified, qualified[1:]):
        if previous["_end"] >= current["_start"]:
            errors.append("Overlapping periods cannot be counted as separate qualifying episodes.")
            continue
        opposite = (previous["episode_type"] == "depressed") != (current["episode_type"] == "depressed")
        if opposite:
            continue
        try:
            recovery_start = date.fromisoformat(current.get("remission_start", ""))
            recovery_end = date.fromisoformat(current.get("remission_end", ""))
            month = recovery_start.year * 12 + recovery_start.month - 1 + 2
            year, month = divmod(month, 12)
            two_months = date(year, month + 1, min(recovery_start.day, calendar.monthrange(year, month + 1)[1]))
            separated = (current.get("remission_between_confirmed") is True
                and previous["_end"] < recovery_start <= recovery_end < current["_start"] and recovery_end >= two_months)
        except (ValueError, TypeError):
            separated = False
        if not separated:
            errors.append("Same-pole episodes, including mania followed by hypomania, require at least two months of confirmed partial/full remission between them.")
    return [{key: value for key, value in row.items() if not key.startswith("_")} for row in qualified], list(dict.fromkeys(errors))


def confirmation_errors(findings, context):
    episodes, errors = qualified_episodes(findings, date.fromisoformat(context["window_start"]), date.fromisoformat(context["window_end"]))
    if len(episodes) < 4:
        errors.append("At least four clinically qualifying episodes within the twelve-month window are required.")
    if context.get("target_disorder") == "Bipolar II" and any(row["episode_type"] == "manic" for row in episodes):
        errors.append("Mania conflicts with the underlying Bipolar II formulation; review activation history in the core pathway before attaching this finding.")
    return errors


def assess(answers, reviews, primary):
    start, end = window(answers)
    snapshot = evidence_hash(answers)
    review = (reviews or {}).get("specifier_rapid_cycling") or {}
    applicable = primary in {"Bipolar I", "Bipolar II"}
    context = {"id": "rapid_cycling", "label": "with rapid cycling", "target_disorder": primary,
        "applicable": applicable, "episode_scope": "longitudinal", "temporal_status": "preceding_twelve_months",
        "window_start": start.isoformat(), "window_end": end.isoformat(), "evidence_hash": snapshot}
    valid = bool(review.get("source") == "clinician" and review.get("clinician_id") and str(review.get("rationale") or "").strip()
        and review.get("decision") in ("CONFIRM", "NOT_SUPPORTED", "DEFER")
        and review.get("evidence_hash") == snapshot and review.get("target_disorder") == primary
        and review.get("window_end") == end.isoformat())
    episodes, issues = qualified_episodes(review.get("findings"), start, end) if valid else ([], [])
    if valid and review["decision"] == "CONFIRM" and confirmation_errors(review.get("findings"), context):
        valid = False
    if valid and review["decision"] == "NOT_SUPPORTED" and len(episodes) >= 4 and not issues:
        valid = False
        issues.append("The negative determination conflicts with four qualifying, separately established episodes; reconcile the review.")
    status = ("not_applicable" if not applicable else "supported" if valid and review["decision"] == "CONFIRM"
        else "not_supported" if valid and review["decision"] == "NOT_SUPPORTED"
        else "requires_clinician_review" if review or value(answers, "RC01") in {"FOUR_OR_MORE", "UNSURE"}
        else "not_triggered" if value(answers, "RC01") == "FEWER_THAN_FOUR" else "not_assessed")
    context.update(status=status, established=True if status == "supported" else False if status == "not_supported" else None,
        reported_count_screen=value(answers, "RC01"), qualified_count=len(episodes) if valid else None,
        episodes=episodes if valid else [], requires_clinician_validation=True,
        reason="A reported mood-change count is a screen; episode qualification and separation require clinician review.",
        missing_information=issues + (["Review episode qualification, chronology, separation and causal exclusions."] if applicable and status not in {"supported", "not_supported"} else []),
        review={**review, "valid": valid, "stale": not valid} if review else None,
        evidence=[{"question_id": qid, "value": value(answers, qid), "evidence": (answers[qid].get("evidence") or answers[qid].get("raw") or "")}
            for qid in ("RC01", "E06", "D21", "B23", "D22", "B30") if qid in answers])
    return context
