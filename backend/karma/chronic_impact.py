"""Independent chronic and episode impact evidence from the existing F07/F08 turns."""
import re

from .chronic_features import chronic_established,chronic_mood_phrase
from .chronic_gaps import gap_parent_hash


def combine_distress_or_impairment(impairment, distress):
    """Three-valued OR shared by the episode and chronic impact criteria."""
    return True if impairment is True or distress is True else False if impairment is False and distress is False else None


def impact_form(qid, answers, version, age=None, *, episode_only=False):
    from .mood_mvp_questions import PDD_IMPACT_ROUTES
    if qid not in {"F07", "F08"} or (not episode_only and (version not in PDD_IMPACT_ROUTES or not chronic_established(answers, age))):
        return None
    functioning = [("No or minimal impact", "NONE_OR_MINIMAL"),
        ("Clear but manageable problems", "CLEAR_BUT_MANAGEABLE"),
        ("Major disruption or needing help", "MAJOR_DISRUPTION"), ("Not sure", "UNCERTAIN")]
    distress = [("Yes, significant emotional distress", "YES"),
        ("No significant emotional distress", "NO"), ("Not sure", "UNSURE")]
    key = "functioning" if qid == "F07" else "distress"
    options = functioning if qid == "F07" else distress
    subject = "daily impact from its symptoms" if qid == "F07" else "significant distress from its symptoms"
    fields = [
        {"id": "episode", "label": "Particular low-mood period — " + subject,
            "options": [{"label": label, "value": value, "episode_value": value} for label, value in options]},
        {"id": key, "label": "Longer-term "+chronic_mood_phrase(answers,version,age)+" — " + subject,
            "options": [{"label": label, "value": value} for label, value in options]},
    ]
    if episode_only:
        fields = fields[:1]
    question = ("How much did the low mood and related symptoms affect your daily life across each period? "
        if qid == "F07" else "Did the low mood and related symptoms cause significant emotional distress during each period? ")
    phrase=chronic_mood_phrase(answers,version,age)
    if phrase!="low mood":
        question=question.replace("low mood",phrase)
    if episode_only:
        question=question.replace("across each period", "during the particular low-mood period").replace("during each period", "during the particular low-mood period")
    question=question+("Rate only the particular low-mood period." if episode_only else "Rate the particular low-mood period and the longer-term pattern separately.")
    return {**({"synthetic_primary": True} if episode_only else {}), "kind": "impact", "question_id": qid, "context_hash": gap_parent_hash(answers),
        "question": question, "fields": fields}


def impact_schema(form):
    fields = [f for f in form["fields"] if f["id"] != "episode"]
    return {"type": "object", "additionalProperties": False, "required": [f["id"] for f in fields],
        "properties": {f["id"]: {"type": "object", "additionalProperties": False,
            "required": ["value", "evidence"], "properties": {
                "value": {"type": "string", "enum": [o["value"] for o in f["options"]]},
                "evidence": {"type": "string"}}} for f in fields}}


def attributed_quote(quote):
    return bool(re.search(r"low.mood|depress|symptoms", quote, re.I) and
        re.search(r"due to|because|caus|from|affect|impact|disrupt|made|make|interfer|prevent|led to|result", quote, re.I))


def significant_distress_supported(value, quote):
    # Preserve uncertainty if a positive model result contradicts an explicit
    # denial of significance or describes only mild discomfort.
    return value != "YES" or not re.search(r"(?:not|no) (?:clinically )?significant|\b(?:mild|minor|slight) (?:emotional )?(?:distress|discomfort)\b",quote,re.I)


def validate_impact(form, findings, reply):
    if not isinstance(findings, dict):
        return {}
    result = {}
    for field in form["fields"]:
        if field["id"] == "episode":
            continue
        item = findings.get(field["id"])
        if not isinstance(item, dict):
            continue
        value, quote = item.get("value"), item.get("evidence")
        if value not in {o["value"] for o in field["options"]} or not isinstance(quote, str) or not quote.strip() or quote not in reply:
            continue
        if field["id"] == "distress" and not significant_distress_supported(value,quote):
            continue
        if value in {"UNCERTAIN", "UNSURE"} or (re.search(r"longer.term|chronic|both", quote, re.I) and attributed_quote(quote)):
            result[field["id"]] = {"value": value, "evidence": quote}
    return result


def assess_impact(answers, *, enabled, age=None):
    applicable = enabled and chronic_established(answers, age)
    findings = []
    for qid, identifier in (("F07", "functioning"), ("F08", "distress")):
        payload = answers.get(qid)
        payload = payload if isinstance(payload, dict) else {}
        current = payload.get("chronic_impact_context_hash") == gap_parent_hash(answers)
        sidecar = payload.get("chronic_impact")
        sidecar = sidecar if isinstance(sidecar,dict) else {}
        item = sidecar.get(identifier, {}) if applicable and current else {}
        item = item if isinstance(item, dict) else {}
        value = item.get("value")
        if identifier == "functioning":
            finding = True if value in {"CLEAR_BUT_MANAGEABLE", "MAJOR_DISRUPTION"} else False if value == "NONE_OR_MINIMAL" else None
        else:
            finding = {"YES": True, "NO": False}.get(value)
        state = "present" if finding is True else "absent" if finding is False else "uncertain" if value in {"UNCERTAIN", "UNSURE"} else "not_assessed"
        findings.append({"id": identifier, "question_id": qid, "value": value, "finding": finding,
            "state": state, "evidence": item.get("evidence", ""), "stale": bool(payload.get("chronic_impact")) and not current})
    impairment, distress = [item["finding"] for item in findings]
    criterion = combine_distress_or_impairment(impairment, distress) if applicable else None
    status = "not_assessed" if not enabled else "not_applicable" if not applicable else "met" if criterion is True else "not_met" if criterion is False else "unresolved"
    missing = ["Chronic distress or impairment remains unresolved: attribute F07/F08 findings to the longer-term mood pattern rather than only the particular depressive period."] if status == "unresolved" else []
    return {"applicable": applicable, "status": status, "distress_or_impairment": criterion,
        "impairment": impairment, "distress": distress, "findings": findings if applicable else [],
        "missing_information": missing, "requires_clinician_validation": True}
