"""Longest fully symptom-free interval within the assessed chronic period.

E03 describes a different interval and cannot supply this finding. Exactly two
months is allowed. Near-cutoff day counts without dates remain uncertain.
"""
import calendar
from datetime import date
import re

from .causality import evidence_hash
from .chronic_duration import assess_duration, duration_current, parse_timeline

GAP_MARKER = re.compile(r"\blongest (?:fully |completely )?symptom[- ]free (?:stretch|interval|gap|break|period)\b", re.I)
NO_GAP_MARKER = re.compile(r"\b(?:no |never (?:had|experienced) (?:a|any) )(?:fully |completely )?symptom[- ]free (?:stretch(?:es)?|intervals?|gaps?|breaks?|periods?)\b", re.I)


def gap_parent_hash(answers):
    anchors = {}
    for qid in ("PDD01", "PDD02"):
        item = answers.get(qid)
        item = item if isinstance(item, dict) else {}
        anchors[qid] = {key: item.get(key) for key in ("value", "mood_scope", "age_at_assessment", "duration_reference_date", "frequency_parent_hash")}
        anchors[qid]["timeline"] = item.get("timeline_text") or str(item.get("raw") or item.get("evidence") or "")[:400]
    # evidence_hash deliberately hashes value-bearing records. Keep these typed
    # snapshots in value fields so sidecars and reference dates are not dropped.
    return evidence_hash({"anchors": {"value": anchors},
        "associated": {"value": {qid: {key: (answers.get(qid) or {}).get(key) for key in ("chronic_features", "chronic_context_hash")}
            for qid in ("D03", "D04", "D10", "D12", "D14") if isinstance(answers.get(qid), dict)
            and ("chronic_features" in answers[qid] or "chronic_context_hash" in answers[qid])}}})


def gap_current(answers):
    item = answers.get("PDD03")
    return isinstance(item, dict) and item.get("gap_parent_hash") == gap_parent_hash(answers)


def explicit_gap_clause(text):
    if not isinstance(text, str):
        return None
    marker = GAP_MARKER.search(text) or NO_GAP_MARKER.search(text)
    return text[marker.start():] if marker else None


def duration_without_gap_clause(text):
    """Keep chronic-span duration separate from an explicitly labeled gap."""
    if not isinstance(text, str):
        return text
    marker = GAP_MARKER.search(text) or NO_GAP_MARKER.search(text)
    return text[:marker.start()] if marker else text


def _months(lower, upper, *, exclusive=False):
    return {"kind": "duration", "unit": "month", "lower": lower, "upper": upper,
        "lower_exclusive": exclusive, "upper_exclusive": False}


def parse_gap(text, reference=None):
    if not isinstance(text, str):
        return None
    compact = " ".join(text.lower().replace("–", "-").replace("—", "-").split()).strip(" .!")
    marker = GAP_MARKER.search(compact)
    if marker:
        compact = compact[marker.end():].lstrip(" :")
        compact = re.sub(r"^(?:was|is|lasted|of)\s+", "", compact)
    if compact in {"no_gap", "none", "no symptom-free stretch", "no symptom-free stretches"} or re.fullmatch(
        r"(?:(?:i (?:had|have)|there (?:was|were)) )?no (?:fully |completely )?symptom[- ]free (?:stretch(?:es)?|gaps?|breaks?|intervals?|periods?)(?: at all| ever| during that (?:pattern|period))?", compact) or re.fullmatch(
        r"(?:i )?never (?:had|experienced) (?:a|any) (?:fully |completely )?symptom[- ]free (?:stretch(?:es)?|gaps?|breaks?|intervals?|periods?)", compact) or compact in {"some symptoms always remained", "i always had some symptoms"}:
        return _months(0, 0)
    if compact in {"up_to_two_months", "two months or less"}:
        return _months(0, 2)
    if compact in {"over_two_months", "longer than two months"}:
        return _months(2, None, exclusive=True)
    # Improvement, absence of a full MDE, or residual symptoms do not establish
    # an interval completely free of the chronic mood AND associated symptoms.
    if re.search(r"\bbetter\b|improv|residual|remained|still (?:had|have)|\bmde\b|major depressive|full (?:depressive )?episode|episode[- ]free", compact):
        return None
    if re.search(r"\bno\b|\bnot\b|\bnever\b", compact):
        return None
    compact = re.sub(r"\blonger than\b", "more than", compact)
    compound = re.fullmatch(r"(?:for )?(\w+(?:\.\d+)?) months? (?:and )?(\w+(?:\.\d+)?) days?", compact)
    if compound:
        months, days = parse_timeline(compound[1] + " months"), parse_timeline(compound[2] + " days")
        if months and days and months["lower"] == months["upper"] and days["lower"] == days["upper"] and months["lower"].is_integer():
            return {"kind": "calendar_duration", "months": months["lower"], "days": days["lower"]}
        return None
    # Accept a bare ISO interval in a response to the explicitly scoped question.
    token = r"\d{4}(?:-\d{2}(?:-\d{2})?)?"
    if re.fullmatch(rf"{token} (?:to|until) {token}", compact):
        compact = "from " + compact
    return parse_timeline(compact, reference)


def _add_months(start, months):
    index = start.year * 12 + start.month - 1 + months
    year, month = divmod(index, 12)
    return date(year, month + 1, min(start.day, calendar.monthrange(year, month + 1)[1]))


def gap_status(interval):
    if interval is None:
        return "unresolved"
    if interval["kind"] == "calendar_duration":
        months, days = interval["months"], interval["days"]
        if months > 2 or months == 2 and days > 0:
            return "not_met"
        if months == 2:
            return "met"
        low_limit, high_limit = (28, 31) if months == 1 else (59, 62)
        return "met" if days <= low_limit else "not_met" if days > high_limit else "unresolved"
    if interval["kind"] == "dates":
        start_lo, start_hi = map(date.fromisoformat, interval["start"])
        end_lo, end_hi = map(date.fromisoformat, interval["end"])
        try:
            if end_hi <= _add_months(start_lo, 2):
                return "met"
            return "not_met" if end_lo > _add_months(start_hi, 2) else "unresolved"
        except ValueError:
            return "unresolved"
    lower, upper = interval["lower"], interval["upper"]
    unit = interval["unit"]
    if unit in {"month", "year"}:
        limit = 2 if unit == "month" else 2 / 12
        if lower > limit or lower == limit and interval["lower_exclusive"]:
            return "not_met"
        return "met" if upper is not None and upper <= limit else "unresolved"
    # Two calendar months span 59–62 days. Do not choose an arbitrary 60-day
    # cutoff when the start date is unknown. Weeks retain exact seven-day units.
    factor = 7 if unit == "week" else 1
    if lower * factor > 62 or lower * factor == 62 and interval["lower_exclusive"]:
        return "not_met"
    return "met" if upper is not None and upper * factor <= 59 else "unresolved"


def _conflicts(left, right):
    if left == right:
        return False
    if left["kind"] == right["kind"] == "duration":
        family = lambda item: "months" if item["unit"] in {"month", "year"} else "days"
        if family(left) == family(right):
            factor = {"month": 1, "year": 12, "day": 1, "week": 7}
            def before(a, b):
                upper = a["upper"]
                if upper is None:
                    return False
                end, start = upper * factor[a["unit"]], b["lower"] * factor[b["unit"]]
                return end < start or end == start and (a["upper_exclusive"] or b["lower_exclusive"])
            return before(left, right) or before(right, left)
    return {gap_status(left), gap_status(right)} == {"met", "not_met"}


def assess_gap(answers, *, enabled, patient_age=None):
    applicable = enabled and assess_duration(answers, enabled=True, patient_age=patient_age)["status"] == "met"
    current = gap_current(answers)
    evidence = []
    if applicable:
        for qid in ("PDD01", "PDD02", "PDD03"):
            item = answers.get(qid)
            if not isinstance(item, dict) or qid == "PDD03" and not current or qid == "PDD02" and not duration_current(answers):
                continue
            raw = item.get("timeline_text") or item.get("raw") or item.get("evidence") or ""
            clause = raw if qid == "PDD03" else explicit_gap_clause(raw)
            if clause:
                interval = parse_gap(clause, item.get("duration_reference_date"))
                evidence.append({"question_id": qid, "quote": raw, "gap_quote": clause,
                    "question": item.get("asked") or "", "interval": interval})
    selected = evidence[-1] if evidence else None
    known = [row["interval"] for row in evidence if row["interval"] is not None]
    conflicts = any(_conflicts(left, right) for index, left in enumerate(known) for right in known[index + 1:])
    interval = selected["interval"] if selected else None
    status = "not_assessed" if not enabled else "not_applicable" if not applicable else "unresolved" if conflicts else gap_status(interval)
    missing = []
    if status == "unresolved":
        missing.append("Clarify conflicting longest symptom-free interval evidence (PDD03)." if conflicts else
            "Establish the longest interval fully free of chronic mood and associated symptoms (PDD03); improvement or absence of a full MDE does not establish this finding.")
    return {"applicable": applicable, "status": status,
        "persistence_met": True if status == "met" else False if status == "not_met" else None,
        "maximum_allowed_months": 2, "longest_interval": interval,
        "reported_interval": selected["quote"] if selected else None,
        "source_question_id": selected["question_id"] if selected else None,
        "evidence": evidence, "conflicting_evidence": conflicts,
        "stale_followup": bool(answers.get("PDD03")) and not current,
        "missing_information": missing, "review_required": status == "not_met" or conflicts,
        "review_note": "An interval exceeded two months in the assessed chronic span. Review the exact timeline and whether another qualifying continuous span exists." if status == "not_met" else None,
        "requires_clinician_validation": True}


def gap_question_route(answers):
    finding = assess_gap(answers, enabled=True)
    if not finding["applicable"]:
        return []
    if gap_current(answers):
        return ["PDD03"]  # An uncertain answer remains answered, without a loop.
    return [] if finding["status"] in {"met", "not_met"} else ["PDD03"]
