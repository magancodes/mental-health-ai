"""Typed, quoted details of the selected depressive period; never parse prose in rules."""
from hashlib import sha256
import json
import math

DIRECTIONS = ("INCREASED", "DECREASED", "MIXED", "UNCHANGED", "UNKNOWN")
PATTERNS = ("REDUCED_SLEEP", "INCREASED_SLEEP", "SLEEP_ONSET_DIFFICULTY", "NIGHT_WAKING", "EARLY_WAKING", "UNCHANGED")
FIELDS = {
    "D03": {"energy_direction": ("INCREASED", "DECREASED", "UNCHANGED", "UNKNOWN")},
    "D04": {"sleep_direction": DIRECTIONS, "sleep_patterns": PATTERNS},
    "D10": {"appetite_direction": DIRECTIONS},
    "D11": {"weight_direction": DIRECTIONS, "weight_amount": None,
        "weight_unit": ("KG", "LB", "PERCENT", "UNKNOWN"), "timeframe_amount": None,
        "timeframe_unit": ("DAYS", "WEEKS", "MONTHS", "YEARS", "UNKNOWN")},
}
FOLLOWUPS = {
    "D04_DETAILS": ("D04", ("sleep_direction", "sleep_patterns")),
    "D10_DIRECTION": ("D10", ("appetite_direction",)),
    "D11_DIRECTION": ("D11", ("weight_direction",)),
    "D11_AMOUNT": ("D11", ("weight_amount", "weight_unit")),
    "D11_TIMEFRAME": ("D11", ("timeframe_amount", "timeframe_unit")),
}


def _payload(answers, qid):
    value = answers.get(qid)
    return value if isinstance(value, dict) else {"value": value}


def parent_id(qid):
    return FOLLOWUPS[qid][0] if qid in FOLLOWUPS else qid if qid in FIELDS else None


def details_schema(qid):
    parent = parent_id(qid)
    properties = {}
    for field, values in FIELDS.get(parent, {}).items():
        value_schema = ({"type": ["number", "null"]} if values is None else
            {"type": "array", "items": {"type": "string", "enum": list(values)}} if field == "sleep_patterns"
            else {"type": "string", "enum": list(values)})
        properties[field] = {"type": "object", "additionalProperties": False,
            "properties": {"value": value_schema, "evidence": {"type": "string"}},
            "required": ["value", "evidence"]}
    return {"type": "object", "additionalProperties": False, "properties": properties, "required": list(properties)}


def validate_details(qid, raw, reply):
    """Unquoted, unknown, invalid or non-finite findings cannot become clinical evidence."""
    parent = parent_id(qid)
    result = {}
    for field, allowed in FIELDS.get(parent, {}).items():
        item = raw.get(field) if isinstance(raw, dict) else None
        if not isinstance(item, dict):
            continue
        value, quote = item.get("value"), item.get("evidence")
        if not isinstance(quote, str) or not quote.strip() or quote not in reply:
            continue
        if allowed is None:
            valid = type(value) in (int, float) and math.isfinite(value) and value > 0
        elif field == "sleep_patterns":
            valid = isinstance(value, list) and bool(value) and all(v in allowed for v in value)
            if valid:
                value = sorted(set(value))
        else:
            valid = isinstance(value, str) and value in allowed and value != "UNKNOWN"
        if valid:
            result[field] = {"value": value, "evidence": quote}
    return result


def chip_details(qid, label):
    """Only exact approved button labels supply deterministic directional evidence."""
    maps = {
        "D03": {"Unusually high": {"energy_direction": "INCREASED"},
            "Lower than usual": {"energy_direction": "DECREASED"}, "About normal": {"energy_direction": "UNCHANGED"}},
        "D04": {"Sleeping less": {"sleep_direction": "DECREASED", "sleep_patterns": ["REDUCED_SLEEP"]},
            "Sleeping more": {"sleep_direction": "INCREASED", "sleep_patterns": ["INCREASED_SLEEP"]},
            "Sleep is about the same": {"sleep_direction": "UNCHANGED", "sleep_patterns": ["UNCHANGED"]}},
        "D10": {"Eating much less": {"appetite_direction": "DECREASED"},
            "Eating much more": {"appetite_direction": "INCREASED"}, "Appetite is the same": {"appetite_direction": "UNCHANGED"}},
        "D11": {"No, weight is stable": {"weight_direction": "UNCHANGED"}},
        "D04_DETAILS": {"Sleeping less": {"sleep_direction": "DECREASED", "sleep_patterns": ["REDUCED_SLEEP"]},
            "Sleeping more": {"sleep_direction": "INCREASED", "sleep_patterns": ["INCREASED_SLEEP"]},
            "Waking too early": {"sleep_patterns": ["EARLY_WAKING"]}},
        "D10_DIRECTION": {"Eating less": {"appetite_direction": "DECREASED"}, "Eating more": {"appetite_direction": "INCREASED"},
            "Both at different times": {"appetite_direction": "MIXED"}},
        "D11_DIRECTION": {"Lost weight": {"weight_direction": "DECREASED"}, "Gained weight": {"weight_direction": "INCREASED"},
            "Both at different times": {"weight_direction": "MIXED"}},
    }
    for approved, values in maps.get(qid, {}).items():
        if approved.casefold() == label.strip().casefold():
            return {field: {"value": value, "evidence": label} for field, value in values.items()}
    return {}


def parent_hash(answers, parent):
    payload = _payload(answers, parent)
    # Keep the snapshot stable through persistence truncation.
    data = {key: payload.get(key) for key in ("value", "details", "raw", "evidence")}
    for key in ("raw", "evidence"):
        if isinstance(data[key], str):
            data[key] = data[key][:400]
    return sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def followup_current(answers, qid):
    return _payload(answers, qid).get("detail_parent_hash") == parent_hash(answers, FOLLOWUPS[qid][0])


def collect_details(answers):
    groups = {}
    for parent, fields in FIELDS.items():
        payload = _payload(answers, parent)
        findings, conflicts = {}, []
        sources = [parent] + [q for q, (p, _) in FOLLOWUPS.items() if p == parent and followup_current(answers, q)]
        for field in fields:
            evidence = []
            for qid in sources:
                item = _payload(answers, qid).get("details", {}).get(field)
                if not item and qid == "D03" and field == "energy_direction":
                    # Read-only compatibility for exact historical button replies.
                    # No prose interpretation and no mutation of hashed evidence.
                    from .mood_mvp_questions import chip_normalized_value
                    raw = _payload(answers, qid).get("raw") or ""
                    if raw and chip_normalized_value(qid, raw) == payload.get("value"):
                        item = chip_details(qid, raw).get(field)
                if item:
                    evidence.append({**item, "question_id": qid})
            values = {json.dumps(item["value"], sort_keys=True) for item in evidence}
            conflict = len(values) > 1
            if evidence:
                value = evidence[-1]["value"]
                unchanged = value == "UNCHANGED" or value == ["UNCHANGED"]
                if parent == "D03":
                    conflict = conflict or (payload.get("value") == "PRESENT" and value != "DECREASED") or (payload.get("value") == "ABSENT" and value == "DECREASED")
                else:
                    if payload.get("value") == "PRESENT" and unchanged:
                        conflict = True
                    if payload.get("value") == "ABSENT" and not unchanged:
                        conflict = True
            if conflict:
                conflicts.append(f"Conflicting {field.replace('_', ' ')} findings during the assessed depressive period")
            findings[field] = {"value": evidence[-1]["value"] if evidence and not conflict else None,
                "evidence": evidence, "conflict": conflict}
        # Energy direction is supplementary, not another required MDE gate.
        relevant = (parent != "D03" and payload.get("value") == "PRESENT") or bool(conflicts)
        missing = [field for field, item in findings.items() if item["value"] is None] if relevant else []
        groups[parent] = {"episode_scope": "assessed_depression", "presence": payload.get("value"),
            "findings": findings, "missing_fields": missing, "conflicts": conflicts}
    return groups


def detail_question_route(answers, parent):
    group = collect_details(answers)[parent]
    return [qid for qid, (p, fields) in FOLLOWUPS.items()
        if p == parent and any(field in group["missing_fields"] for field in fields)]
