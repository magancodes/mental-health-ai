"""Selected episode timing and bounded comparison when recency is assessed."""

import calendar
from datetime import date
import re


def end_date_interval(value: object, reference: date | None = None) -> tuple[date, date] | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    relative = re.fullmatch(r"(\d+) months? ago", text, re.I)
    if relative and reference:
        month_index = reference.year * 12 + reference.month - 1 - int(relative[1])
        year, month = divmod(month_index, 12)
        text = f"{year:04d}-{month + 1:02d}"
    if text.lower() == "last year" and reference:
        text = str(reference.year - 1)
    try:
        if "/" in text:
            left, right = text.split("/")
            earliest, latest = date.fromisoformat(left), date.fromisoformat(right)
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            earliest = latest = date.fromisoformat(text)
        elif re.fullmatch(r"\d{4}-\d{2}", text):
            year, month = map(int, text.split("-"))
            earliest = date(year, month, 1)
            latest = date(year, month, calendar.monthrange(year, month)[1])
        elif re.fullmatch(r"\d{4}", text):
            earliest, latest = date(int(text), 1, 1), date(int(text), 12, 31)
        else:
            return None
    except (ValueError, OverflowError):
        return None
    if earliest > latest or (reference and earliest > reference):
        return None
    if reference:
        latest = min(latest, reference)
    return earliest, latest


def canonical_end_date(value: object, reference: date) -> str:
    interval = end_date_interval(value, reference)
    return "/".join(item.isoformat() for item in interval) if interval else "UNSURE"


def derive_episode_classification(features: dict, bundle: dict, *, prioritize_current_hypomania: bool = False) -> dict:
    depression = bundle["mde"]["symptom_met"]
    activation = bundle["mania"]["met"] or bundle["hypomania"]["met"]
    activation_type = "manic" if bundle["mania"]["met"] else "hypomanic"
    dep_timing = features.get("depressive_period_timing")
    act_timing = features.get("activation_period_timing")
    result = {
        "type": "not_yet_determined", "temporal_status": "unresolved",
        "reason": "insufficient_episode_timing", "evidence_question_ids": ["D21", "B23"],
    }
    # Client Bipolar I precedence: a fully qualifying, explicitly current
    # manic period remains the index episode even when depression is also
    # current or its timing is unresolved. The independent MDE finding stays
    # in the report; this does not establish mixed features or clear causes.
    if bundle["mania"]["met"] and act_timing == "CURRENT":
        return {**result, "type":"manic", "temporal_status":"current",
            "reason":"current_mania_precedes_current_depression" if depression and dep_timing=="CURRENT" else "qualifying_current_activation"}
    # The live primary-diagnosis route follows the client's current-episode
    # precedence. Lifetime qualification and independent MDE evidence remain
    # separate; this priority does not establish mixed features.
    if prioritize_current_hypomania and bundle["hypomania"]["met"] and act_timing == "CURRENT":
        return {**result, "type": "hypomanic", "temporal_status": "current",
                "reason": "current_hypomania_precedes_current_depression" if depression and dep_timing == "CURRENT" else "qualifying_current_activation"}
    if depression and dep_timing == "CURRENT" and (not activation or act_timing == "PAST"):
        return {**result, "type": "depressed", "temporal_status": "current", "reason": "qualifying_current_depression"}
    if depression and dep_timing == "PAST" and not activation:
        # D21 identifies this assessed episode as historical. It does not
        # establish recency, current recovery, or remission, and needs no date.
        return {**result, "type": "depressed", "temporal_status": "historical",
            "reason": "qualifying_historical_depression", "evidence_question_ids": ["D21"]}
    if activation and act_timing == "CURRENT" and (not depression or dep_timing == "PAST"):
        return {**result, "type": activation_type, "temporal_status": "current", "reason": "qualifying_current_activation"}
    if activation and act_timing == "PAST" and not depression:
        # Historical episode evidence is recorded separately. A past period
        # ending cannot identify the present state, remission, or recency.
        return {**result, "reason": "historical_activation_current_state_unresolved", "evidence_question_ids": ["B23"]}
    if depression and activation and dep_timing == act_timing == "PAST":
        dep_end = end_date_interval(features.get("depressive_period_end"))
        act_end = end_date_interval(features.get("activation_period_end"))
        result["evidence_question_ids"] += ["D22", "B30"]
        result["end_dates"] = {
            "depression": [item.isoformat() for item in dep_end] if dep_end else None,
            "activation": [item.isoformat() for item in act_end] if act_end else None,
        }
        if not dep_end or not act_end:
            return {**result, "reason": "missing_or_uncertain_end_dates"}
        if dep_end[0] > act_end[1]:
            return {**result, "type": "depressed", "temporal_status": "most_recent", "reason": "depression_ended_later"}
        if act_end[0] > dep_end[1]:
            return {**result, "type": activation_type, "temporal_status": "most_recent", "reason": "activation_ended_later"}
        return {**result, "reason": "overlapping_or_indistinguishable_end_dates"}
    return result


def assessed_activation_episode(features: dict, bundle: dict) -> dict:
    qualifies = bundle["mania"]["met"] or bundle["hypomania"]["met"]
    return {"type": ("manic" if bundle["mania"]["met"] else "hypomanic") if qualifies else "not_established",
        "temporal_status": {"PAST":"historical", "CURRENT":"current"}.get(features.get("activation_period_timing"), "unresolved"),
        "qualifies": bool(qualifies), "episode_scope": "assessed_activation", "evidence_question_ids": ["B23"]}
