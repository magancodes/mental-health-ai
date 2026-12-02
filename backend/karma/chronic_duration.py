"""Bounded duration evidence for the confirmed chronic mood pattern only.

Keep the original timeline. Ambiguous prose never becomes an exact duration;
M03 and D20 cannot supply this finding. Calendar dates reuse episode timing.
"""
import calendar
import math
from datetime import date, datetime
import re
from zoneinfo import ZoneInfo

from .causality import evidence_hash
from .episode_timing import end_date_interval


def reference_date():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()


def frequency_hash(answers):
    return evidence_hash({"PDD01": answers.get("PDD01")})


def duration_current(answers):
    item = answers.get("PDD02")
    return isinstance(item, dict) and item.get("frequency_parent_hash") == frequency_hash(answers)


def parse_timeline(text, reference=None):
    if not isinstance(text, str):
        return None
    text = " ".join(text.lower().replace("–", "-").replace("—", "-").split())
    if re.search(r"\b(unsure|uncertain|maybe|possibly|roughly|about|approximately|around|nearly|almost|few|several|ago)\b|or so|or less|not sure|don't know|do not know", text):
        return None
    if re.search(r"worsen|(?:current|recent|latest|separate) (?:episode|spell)|on and off|off and on|not (?:this|that) pattern", text):
        return None
    date_token = r"\d{4}(?:-\d{2}(?:-\d{2})?)?"
    dates = re.search(rf"\b(?:since|from) (?P<start>{date_token})(?: (?:to|until|through) (?P<end>{date_token}|now|today|present))?\b", text)
    if dates:
        # A bare 'from 2020' does not establish whether or when it ended.
        if text[dates.start():].startswith("from ") and dates["end"] is None:
            return None
        try:
            ref = date.fromisoformat(reference) if reference else None
            ongoing = dates["end"] in {None, "now", "today", "present"}
            if ongoing and ref is None:
                return None
            start = end_date_interval(dates["start"], ref)
            end = (ref, ref) if ongoing else end_date_interval(dates["end"], ref)
        except (ValueError, TypeError):
            return None
        if not start or not end or start[1] > end[0]:
            return None
        # Conflicting additional dates/durations need review, not selection.
        remainder = text[:dates.start()] + text[dates.end():]
        if re.search(r"\b\d+\b", remainder):
            return None
        return {"kind": "dates", "start": [d.isoformat() for d in start],
            "end": [d.isoformat() for d in end], "ongoing": ongoing,
            "reference_date": reference if ongoing else None}

    for word, number in {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                         "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}.items():
        text = re.sub(rf"\b{word}\b", str(number), text)
    text = re.sub(r"\b(?:a|an) (?=year|month|week|day)", "1 ", text)
    if re.search(r"\bnot (?:for )?\d", text):
        return None
    # A single years-and-months duration is not the sum of separate episodes.
    compound = re.search(r"\b(\d+) years?\s+(?:and\s+)?(\d+) months?\b", text)
    if compound and any(len(part) > 12 for part in compound.groups()):
        return None
    if compound and int(compound[2]) < 12:
        text = text[:compound.start()] + f"{int(compound[1]) * 12 + int(compound[2])} months" + text[compound.end():]
    pattern = r"(?:(at least|more than|over|less than|under|up to) )?(\d+(?:\.\d+)?)\s*(?:(?:-|to|and)\s*(\d+(?:\.\d+)?)\s*)?(years?|months?|weeks?|days?)\b"
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1:
        return None
    match = matches[0]
    if text[:match.start()].rstrip().endswith("-"):
        return None
    # Do not silently ignore an extra timeline, unitless range or fraction.
    remainder = text[:match.start()] + text[match.end():]
    if re.search(r"\b\d+\b|\bhalf\b|\bbetween\b", remainder) and not (re.fullmatch(r"\s*(?:for )?between\s*", text[:match.start()]) and match[3]):
        return None
    qualifier, lower, upper, unit = match.groups()
    lower, upper = float(lower), float(upper) if upper else float(lower)
    if not math.isfinite(lower) or not math.isfinite(upper) or lower > upper or qualifier and match[3]:
        return None
    if qualifier in {"at least", "more than", "over"}:
        upper = None
    elif qualifier in {"less than", "under", "up to"}:
        lower, upper = 0, lower
    return {"kind": "duration", "unit": unit.rstrip("s"), "lower": lower,
        "upper": upper, "upper_exclusive": qualifier in {"less than", "under"},
        "lower_exclusive": qualifier in {"more than", "over"}}


def _anniversary(start, years):
    return start.replace(year=start.year + years, day=min(start.day, calendar.monthrange(start.year + years, start.month)[1]))


def _threshold_status(timeline, years):
    if timeline["kind"] == "dates":
        start_lo, start_hi = map(date.fromisoformat, timeline["start"])
        end_lo, end_hi = map(date.fromisoformat, timeline["end"])
        try:
            if end_lo >= _anniversary(start_hi, years):
                return "met"
            return "below_threshold" if end_hi < _anniversary(start_lo, years) else "unresolved"
        except ValueError:
            return "unresolved"
    required = years * {"year": 1, "month": 12, "week": 365 / 7, "day": 365}[timeline["unit"]]
    if timeline["lower"] >= required:
        return "met"
    upper = timeline["upper"]
    return "below_threshold" if upper is not None and (upper < required or upper == required and timeline["upper_exclusive"]) else "unresolved"


def assess_duration(answers, *, enabled, patient_age=None):
    frequency = answers.get("PDD01") or {}
    frequency = frequency if isinstance(frequency, dict) else {}
    positive = frequency.get("value") == "YES"
    candidate = answers.get("PDD02") or {}
    current = duration_current(answers)
    item, qid = (candidate, "PDD02") if current else (frequency, "PDD01")
    raw = item.get("timeline_text") or item.get("raw") or item.get("evidence") or ""
    # PDD02 is scoped free text; PDD01 may supply a duration in the same reply.
    from .chronic_gaps import duration_without_gap_clause
    timeline = parse_timeline(duration_without_gap_clause(raw), item.get("duration_reference_date")) if positive else None
    age = patient_age if patient_age is not None else item.get("age_at_assessment", frequency.get("age_at_assessment"))
    valid_age = type(age) is int and age >= 0
    years = (1 if age < 18 else 2) if valid_age else None
    status = "not_assessed" if not enabled else "not_applicable" if not positive else "unresolved"
    if enabled and positive and timeline and years:
        status = _threshold_status(timeline, years)
    missing = []
    if enabled and positive:
        if years is None:
            missing.append("Patient age is missing or invalid; the chronic-duration threshold remains unresolved.")
        if timeline is None:
            missing.append("Establish the duration of the confirmed chronic mood pattern (PDD02); vague history, conflicting timelines and approximate cutoffs remain unresolved.")
        elif years and status == "unresolved":
            missing.append("Reported chronic duration crosses the age-adjusted threshold; clarify the timeline with the clinician.")
    return {"status": status, "duration_met": True if status == "met" else False if status == "below_threshold" else None,
        "required_years": years, "age_years": age, "timeline": timeline,
        "reported_timeline": raw if positive else None, "source_question_id": qid if positive and raw else None,
        "evidence": [{"question_id": qid, "quote": raw, "question": item.get("asked") or ""}] if positive and raw else [],
        "stale_followup": bool(candidate) and not current,
        "missing_information": missing, "requires_clinician_validation": True}


def duration_question_route(answers):
    frequency = answers.get("PDD01") or {}
    if not isinstance(frequency, dict) or frequency.get("value") != "YES":
        return []
    if duration_current(answers):
        return ["PDD02"]  # UNSURE is answered; do not repeatedly ask it.
    finding = assess_duration(answers, enabled=True)
    if finding["timeline"] and (finding["status"] in {"met", "below_threshold"} or finding["required_years"] is None):
        return []
    return ["PDD02"]
