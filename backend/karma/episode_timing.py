"""Bounded episode end dates and deterministic comparison."""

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


def derive_episode_classification(features: dict, bundle: dict) -> dict:
    depression = bundle["mde"]["symptom_met"]
    activation = bundle["mania"]["met"] or bundle["hypomania"]["met"]
    activation_type = "manic" if bundle["mania"]["met"] else "hypomanic"
    dep_timing = features.get("depressive_period_timing")
    act_timing = features.get("activation_period_timing")
    result = {
        "type": "not_yet_determined", "temporal_status": "unresolved",
        "reason": "insufficient_episode_timing", "evidence_question_ids": ["D21", "B23"],
    }
    if depression and dep_timing == "CURRENT" and (not activation or act_timing == "PAST"):
        return {**result, "type": "depressed", "temporal_status": "current", "reason": "qualifying_current_depression"}
    if activation and act_timing == "CURRENT" and (not depression or dep_timing == "PAST"):
        return {**result, "type": activation_type, "temporal_status": "current", "reason": "qualifying_current_activation"}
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
