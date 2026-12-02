"""Retrospective menstrual timing evidence; never establishes a PMDD diagnosis."""
import re

from .causality import evidence_hash

SCHEMA = "menstrual_timing_v1"
ITEMS = {
    "PM01": {
        "id": "final_week_before_menses",
        "label": "Final-week symptom onset or worsening",
        "question": "When do these symptoms repeatedly start or become noticeably worse in relation to your period?",
        "options": (
            ("They start in the final week before my period", "ONSET_FINAL_WEEK", True),
            ("They are already present, but worsen in the final week before my period", "WORSEN_FINAL_WEEK", True),
            ("At another time, without a clear increase in the final week", "OTHER_TIMING", False),
            ("There is no repeated relationship to my period", "NO_PATTERN", False),
            ("Not sure", "UNSURE", None),
        ),
    },
    "PM02": {
        "id": "improve_after_menses_begins",
        "label": "Improvement within a few days after menstruation begins",
        "question": "After your period starts, when do these symptoms begin to improve?",
        "options": (
            ("Within the first few days after my period starts", "WITHIN_FEW_DAYS", True),
            ("Later, rather than within the first few days", "LATER", False),
            ("They do not improve after my period starts", "NO_IMPROVEMENT", False),
            ("Not sure", "UNSURE", None),
        ),
    },
    "PM03": {
        "id": "minimal_postmenstrual_symptoms",
        "label": "Minimal or absent symptoms in the week after the period",
        "question": "During the week after your period, which description best fits these symptoms?",
        "options": (
            ("Absent or minimal — almost back to my usual self", "MINIMAL_OR_ABSENT", True),
            ("Milder, but still significant", "MILDER_BUT_SIGNIFICANT", False),
            ("Still significant, with little or no improvement", "PERSISTENT", False),
            ("Not sure whether they become minimal", "UNSURE", None),
        ),
    },
    "PM04": {
        "id": "majority_of_cycles_past_year",
        "label": "Pattern in the majority of cycles during the previous year",
        "question": "Thinking about your menstrual cycles during the previous year, how often did this same pattern occur?",
        "options": (
            ("In more than half of my cycles during the previous year", "MAJORITY", True),
            ("In half or fewer of my cycles during the previous year", "HALF_OR_FEWER", False),
            ("Too few periods to judge the pattern", "INSUFFICIENT_CYCLES", None),
            ("Not sure about the previous year", "UNSURE", None),
        ),
    },
}


def parent_hash(answers, qid):
    parents = {"PM00": answers.get("PM00")}
    if qid != "PM01":
        parents["PM01"] = answers.get("PM01")
    return evidence_hash({"timing_schema": SCHEMA, **parents})


def timing_form(qid, answers, version):
    from .mood_mvp_questions import PMDD_TIMING_ROUTES
    if version not in PMDD_TIMING_ROUTES or qid not in ITEMS:
        return None
    item = ITEMS[qid]
    return {"kind": "menstrual_timing", "question_id": qid,
        "context_hash": parent_hash(answers, qid), "schema_version": SCHEMA,
        "question": item["question"], "fields": [{"id": "timing", "label": item["label"],
            "options": [{"label": label, "value": value} for label, value, _ in item["options"]]}]}


def timing_schema(qid):
    return {"type": "object", "additionalProperties": False, "required": ["value", "evidence"],
        "properties": {"value": {"type": "string", "enum": [v for _, v, _ in ITEMS[qid]["options"]]},
            "evidence": {"type": "string"}}}


def normalize_finding(qid, finding, reply, *, selected=False):
    """Keep the detailed selection and the broad screen separate; require quoted evidence."""
    finding = finding if isinstance(finding, dict) else {}
    value, quote = finding.get("value"), finding.get("evidence")
    allowed = {v: met for _, v, met in ITEMS[qid]["options"]}
    if not isinstance(value,str) or value not in allowed or not isinstance(quote, str) or not quote.strip() or quote not in reply:
        return {"value": "UNSURE", "evidence": ""}
    if not selected:
        if quote.strip().lower().strip(" .!?") in {"yes", "no", "yeah", "nope"}:
            return {"value": "UNSURE", "evidence": quote}
        # Vague retrospective replies cannot be upgraded by a positive model label.
        text = quote.lower()
        if qid == "PM01" and value in {"ONSET_FINAL_WEEK", "WORSEN_FINAL_WEEK"}:
            if not re.search(r"final week|last week before|week (?:before|prior)|7 days before|seven days before", text) or re.search(r"(?:not|never).{0,30}(?:final week|week before)|no.{0,20}(?:increase|worsening)", text):
                value = "UNSURE"
        if qid == "PM02" and value == "WITHIN_FEW_DAYS":
            if not re.search(r"(?:first|within|after|in|a) (?:a )?few days|(?:one|two|three|[123]) days? (?:after|into)|(?:after|within|in) (?:one|two|three|[123]) days?", text) or re.search(r"not.{0,20}(?:few days|improve)|no improvement", text):
                value = "UNSURE"
        if qid == "PM03" and value == "MINIMAL_OR_ABSENT":
            if not re.search(r"minimal(?!\s+(?:improvement|change|relief|benefit|reduction))|absent|no symptoms|symptom.free|(?:almost|mostly|completely|all) gone|back to (?:my )?(?:normal|usual)", text) or re.search(r"not.{0,12}(?:minimal|absent|gone|back to)|still significant", text):
                value = "UNSURE"
        if qid == "PM04" and value == "MAJORITY":
            # The current question already supplies the previous-year window.
            # A shorter explicitly reported window or monthly frequency alone does not.
            shorter = re.search(r"(?:last|past) (?:two|three|few|[2-9]) (?:months|cycles)|only recent", text)
            monthly_only = "months" in text and not re.search(r"year|cycles|periods", text)
            if shorter or monthly_only or not re.search(r"most|majority|more than half|every|all", text) or re.search(r"not.{0,12}(?:most|majority|more than half|every|all)", text):
                value = "UNSURE"
        if allowed.get(value) is True and re.search(r"not sure|unsure|cannot tell|can't tell", text):
            value = "UNSURE"
    return {"value": value, "evidence": quote}


def broad_value(qid, finding):
    value = finding["value"]
    if qid == "PM01":
        return "NO" if value == "NO_PATTERN" else "UNSURE" if value == "UNSURE" else "YES"
    met = next((met for _, code, met in ITEMS[qid]["options"] if code == value), None)
    return "YES" if met is True else "NO" if met is False else "UNSURE"


def parse_timing_selection(form, reply):
    field = form["fields"][0]
    for option in field["options"]:
        if reply.strip() == f"{field['label']}: {option['label']}":
            finding = normalize_finding(form["question_id"], {"value": option["value"], "evidence": reply}, reply, selected=True)
            return {"question_id": form["question_id"], "normalized": broad_value(form["question_id"], finding),
                "evidence": reply, "menstrual_timing": finding}
    return None


def _payload(answers, qid):
    value = answers.get(qid)
    return value if isinstance(value, dict) else {"value": value}


def assess_timing(answers, version):
    from .mood_mvp_questions import PMDD_TIMING_ROUTES
    enabled = version in PMDD_TIMING_ROUTES
    applicable = enabled and _payload(answers, "PM00").get("value") in {"YES", "UNSURE"}
    pattern = _payload(answers, "PM01").get("value")
    findings = []
    for qid, item in ITEMS.items():
        payload = _payload(answers, qid)
        detailed = payload.get("menstrual_timing")
        detailed = detailed if isinstance(detailed, dict) else {}
        current = payload.get("menstrual_timing_context_hash") == parent_hash(answers, qid)
        value = detailed.get("value") if current and applicable else None
        # Recheck saved model interpretations too, without rewriting their
        # original value or quote. Invalid positive evidence needs review.
        if value is not None:
            value = normalize_finding(qid,detailed,str(detailed.get("evidence") or ""))["value"]
        met = next((met for _, code, met in item["options"] if code == value), None)
        state = "met" if met is True else "not_met" if met is False else "unresolved" if value else "not_assessed"
        findings.append({"id": item["id"], "label": item["label"], "question_id": qid,
            "state": state, "value": value, "reported_value": detailed.get("value"),
            "evidence": detailed.get("evidence", ""), "question": payload.get("asked", ""),
            "reference_date": payload.get("menstrual_timing_reference_date"),
            "stale": bool(detailed) and not current})
    if not enabled:
        status = "legacy_screen_only"
    elif not applicable:
        status = "not_applicable" if _payload(answers, "PM00").get("value") == "NO" else "not_assessed"
    elif any(row["state"] == "not_met" for row in findings):
        status = "not_met"
    elif all(row["state"] == "met" for row in findings):
        status = "supported"
    else:
        status = "unresolved"
    missing = [row["label"] for row in findings if row["state"] in {"unresolved", "not_assessed"}
        and (row["question_id"] == "PM01" or pattern != "NO")] if applicable else []
    return {"schema_version": SCHEMA, "scope": "retrospective_menstrual_pattern", "status": status,
        "applicable": applicable, "findings": findings, "missing_information": missing,
        "establishes_pmdd": False, "prospectively_confirmed": False}
