"""Conditional stressor evidence; never an automatic adjustment diagnosis.

DSM-based timing: Veterans Affairs Canada adjustment disorder guideline,
https://www.veterans.gc.ca/en/mental-and-physical-health/mental-health-and-wellness/compensation-illness-or-injury/disability-benefits/entitlement-eligibility-guidelines/az-index/adjustment-disorder
Grief, cultural context, disproportionate distress and competing explanations
require clinician judgement; an identifiable stressor alone is insufficient.
"""
import calendar
from datetime import date
import re

from .causality import evidence_hash
from .chronic_duration import reference_date

QUESTIONS = {
    "ST01": "Did the low-mood symptoms we discussed develop in response to an identifiable stressful event or ongoing difficulty, such as a loss, relationship difficulty, illness or work problem? A stressful event can also occur alongside depression for other reasons. You can say yes, no or not sure.",
    "ST02": "What was the stressful event or difficulty, when did it begin, and when did this reaction start? Give dates or your own approximate wording, or write ‘Not sure’. Tell us whether these symptoms were already present before the stressor. Link this reaction only to the period and daily impact you already described if they concern the same experience.",
    "ST03": "Is that stressful event or difficulty, or any of its consequences, still ongoing? For example, an event may have ended while its financial or relationship consequences continue.",
    "ST04": "When did both the stressor and its consequences end, and how long did the related symptoms continue after that? If symptoms continue now, include the time up to now. You can give approximate wording or say you are not sure.",
}


def options(*pairs):
    return [{"value":value,"label":label} for value,label in pairs]


ONSET = options(("WITHIN_THREE_MONTHS","These symptoms began after the stressor started, within three months"),
    ("AFTER_THREE_MONTHS","These symptoms first began more than three months after the stressor started"),
    ("PREDATED","These symptoms were already present before the stressor"),("UNSURE","Not sure"))
SCOPE = options(("EPISODE","The particular low-mood period and its daily impact describe this reaction"),
    ("CHRONIC","The longer-term low-mood pattern and its daily impact describe this reaction"),
    ("BOTH","Both periods and their daily impact describe this reaction"),("UNSURE","Different symptoms or not sure"))
PERSISTENCE = options(("WITHIN_SIX_MONTHS","Symptoms stopped within six months, or have continued for no more than six months so far"),
    ("OVER_SIX_MONTHS","Symptoms continued for more than six months after both the stressor and its consequences ended"),
    ("UNSURE","Not sure"))


def payload(answers,qid):
    item = answers.get(qid)
    return item if isinstance(item,dict) else {}


def parent_hash(answers,qid):
    ids = ("ST01","D21","PDD01","PDD02") if qid == "ST02" else ("ST01","ST02") if qid == "ST03" else ("ST01","ST02","ST03")
    return evidence_hash({**{key:payload(answers,key) for key in ids},
        **{key+"_details":{"value":payload(answers,key).get("adjustment_details")} for key in ids}})


def current(answers,qid):
    if qid == "ST03" and not current(answers,"ST02") or qid == "ST04" and not current(answers,"ST03"):
        return False
    return bool(payload(answers,qid)) and payload(answers,qid).get("stressor_parent_hash") == parent_hash(answers,qid)


def question_route(answers):
    route = ["ST01"]
    if payload(answers,"ST01").get("value") == "YES":
        route.extend(("ST02","ST03"))
        if current(answers,"ST03") and payload(answers,"ST03").get("value") == "NO":
            route.append("ST04")
    return route


def stressor_form(qid,answers,version,age=None):
    from .mood_mvp_questions import PDD_RESULT_ROUTES
    if version not in PDD_RESULT_ROUTES or qid not in {"ST02","ST04"} or qid not in question_route(answers):
        return None
    text = lambda key,label: {"id":key,"label":label,"type":"text","placeholder":"Your wording, approximate date, or Not sure"}
    if qid == "ST02":
        from .chronic_duration import assess_duration
        from .chronic_features import chronic_mood_phrase
        scope_options = SCOPE if assess_duration(answers,enabled=True,patient_age=age)["status"] == "met" else [o for o in SCOPE if o["value"] in {"EPISODE","UNSURE"}]
        phrase=chronic_mood_phrase(answers,version,age)
        if phrase!="low mood":
            scope_options=[{**o,"label":o["label"].replace("longer-term low-mood pattern","longer-term "+phrase+" pattern")} for o in scope_options]
        fields = [text("stressor","Stressful event or ongoing difficulty"),text("stressor_start","When the stressor started"),
            text("symptom_start","When this reaction started"),{"id":"onset","label":"Symptoms relative to the stressor","options":ONSET},
            {"id":"scope","label":"Previously described symptoms and daily impact that belong to this reaction","options":scope_options}]
    else:
        fields = [text("ended","When both the stressor and its consequences ended"),
            {"id":"persistence","label":"Related symptoms after both ended","options":PERSISTENCE}]
    return {"kind":"adjustment","question_id":qid,"context_hash":parent_hash(answers,qid),"question":QUESTIONS[qid],"fields":fields}


def details_schema(form):
    return {"type":"object","additionalProperties":False,"required":[f["id"] for f in form["fields"]],
        "properties":{f["id"]:{"type":"object","additionalProperties":False,"required":["value","evidence"],
            "properties":{"value":{"type":"string",**({"enum":[o["value"] for o in f["options"]]} if f.get("options") else {})},
                "evidence":{"type":"string"}}} for f in form["fields"]}}


def validate_details(form,findings,reply):
    result = {}
    for field in form["fields"]:
        item = findings.get(field["id"],{}) if isinstance(findings,dict) else {}
        if not isinstance(item,dict):
            continue
        value,quote = item.get("value"),item.get("evidence")
        if not isinstance(value,str) or not isinstance(quote,str) or not quote.strip() or quote not in reply:
            continue
        if field.get("options"):
            choice = next((o for o in field["options"] if o["value"] == value),None)
            if not choice:
                continue
            # Use explicit approved labels for timeline/category decisions.
            # Natural replies remain quoted for clinician interpretation.
            if value != "UNSURE" and choice["label"] not in quote:
                continue
        elif not value.strip() or value not in quote:
            continue
        result[field["id"]] = {"value":value,"evidence":quote}
    return result


def _date(text):
    try:
        return date.fromisoformat(text)
    except (ValueError,TypeError):
        return None


def _months(start,months):
    month = start.month-1+months
    year = start.year+month//12
    if year > date.max.year:
        return date.max
    return date(year,month%12+1,min(start.day,calendar.monthrange(year,month%12+1)[1]))


def assess_adjustment(answers,*,enabled,chronic,mde,primary,pdd_core_met=False):
    gate = payload(answers,"ST01").get("value") if enabled else None
    detail = payload(answers,"ST02").get("adjustment_details",{}) if current(answers,"ST02") and gate == "YES" else {}
    get = lambda key: detail.get(key,{}).get("value")
    onset,scope = get("onset"),get("scope")
    ongoing = payload(answers,"ST03").get("value") if gate == "YES" and current(answers,"ST03") else None
    ended_detail = payload(answers,"ST04").get("adjustment_details",{}) if ongoing == "NO" and current(answers,"ST04") else {}
    persistence = ended_detail.get("persistence",{}).get("value")
    conflicts,missing = [],[]
    start,symptom = _date(get("stressor_start")),_date(get("symptom_start"))
    ref = _date(payload(answers,"ST02").get("stressor_reference_date"))
    if start and symptom:
        dated = "PREDATED" if symptom < start else "WITHIN_THREE_MONTHS" if symptom <= _months(start,3) else "AFTER_THREE_MONTHS"
        if onset not in {None,"UNSURE",dated}:
            conflicts.append("Reported onset category conflicts with the supplied dates; clinician timeline review required.")
    if ref and any(d and d > ref for d in (start,symptom)):
        conflicts.append("Stressor or symptom onset date is in the future; clarify the timeline.")
    end = _date(ended_detail.get("ended",{}).get("value"))
    end_ref = _date(payload(answers,"ST04").get("stressor_reference_date"))
    if end and ((start and end < start) or (end_ref and end > end_ref)):
        conflicts.append("The stressor end date conflicts with its start or the assessment date.")
    if end and end_ref and persistence == "OVER_SIX_MONTHS" and _months(end,6) >= end_ref:
        conflicts.append("More than six months of post-stressor symptoms is inconsistent with the end date.")
    stressor = get("stressor") or ""
    identified = bool(stressor.strip()) and not re.fullmatch(r"not sure|unsure|unknown|no|none|n/a",stressor.strip(),re.I)
    onset_state = "met" if onset == "WITHIN_THREE_MONTHS" and identified and not conflicts else "not_met" if onset in {"AFTER_THREE_MONTHS","PREDATED"} and not conflicts else "unresolved"
    persistence_state = "met" if ongoing == "YES" or ongoing == "NO" and persistence == "WITHIN_SIX_MONTHS" else "not_met" if ongoing == "NO" and persistence == "OVER_SIX_MONTHS" else "unresolved"
    # Reuse functioning only after explicit same-reaction attribution. Generic
    # significant distress is not equivalent to disproportionate distress.
    functioning = []
    if scope in {"EPISODE","BOTH"}:
        functioning.append(mde.get("impairment_finding"))
    if scope in {"CHRONIC","BOTH"}:
        impact = chronic.get("impact",{})
        functioning.extend(True if r["state"] == "present" else False if r["state"] == "absent" else None
            for r in impact.get("findings",[]) if r["id"] == "functioning")
    impairment = True if True in functioning else False if functioning and all(v is False for v in functioning) else None
    other = (scope in {"EPISODE","BOTH"} and mde.get("symptom_met")) or (scope in {"CHRONIC","BOTH"} and pdd_core_met)
    status = "not_assessed" if not enabled else "not_supported" if gate == "NO" else "unresolved"
    if gate == "YES":
        if conflicts:
            status = "unresolved"
        elif onset_state == "not_met" or persistence_state == "not_met":
            status = "not_supported"
        elif other or primary in {"Bipolar I","Bipolar II","Causality hold","Psychosis review"}:
            status = "competing_explanation_requires_review"
        elif onset_state == persistence_state == "met" and impairment is True and not conflicts:
            status = "possible_adjustment_requires_clinician_review"
        if not identified:
            missing.append("Identify the reported stressor; a positive stressor screen alone does not establish adjustment disorder.")
        if onset_state == "unresolved":
            missing.append("Clarify stressor and symptom onset, including symptoms predating it (ST02).")
        if persistence_state == "unresolved":
            missing.append("Clarify continuing consequences or symptom persistence after both ended (ST03/ST04).")
        if impairment is not True:
            missing.append("Confirm impairment attributable to this reaction, or clinician-assessed disproportionate distress in cultural/contextual circumstances; generic distress alone is insufficient.")
        missing.append("Clinician must assess competing disorders, exacerbation of pre-existing symptoms, normal bereavement/prolonged grief and relevant trauma explanations before diagnosing adjustment disorder.")
    elif enabled and gate != "NO":
        missing.append("Stressor-related explanation not assessed or uncertain (ST01); do not infer adjustment disorder or its absence.")
    evidence = [{"question_id":qid,"value":payload(answers,qid).get("value"),
        "quote":payload(answers,qid).get("period_answer_text") or payload(answers,qid).get("raw") or payload(answers,qid).get("evidence") or "",
        "details":payload(answers,qid).get("adjustment_details",{}),"stale":qid != "ST01" and not current(answers,qid)}
        for qid in QUESTIONS if payload(answers,qid)]
    return {"status":status,"stressor_description":stressor,"stressor_identified":identified,"onset":onset_state,"continuation":persistence_state,
        "ongoing_stressor_or_consequences":ongoing,"attributed_scope":scope,"attributed_impairment":impairment,
        "chronic_reaction_supported":scope in {"CHRONIC","BOTH"} and chronic.get("duration",{}).get("status") == "met",
        "no_better_explanation":"requires_clinician_review" if gate == "YES" else "not_assessed",
        "competing_mood_evidence":bool(other),"conflicts":conflicts,"missing_information":missing+conflicts,
        "evidence":evidence,"requires_clinician_validation":True,"criteria_established":False,"code":None}


def adjustment_review_hash(answers,reviews):
    from .chronic_exclusions import review_hash
    stressor={qid:payload(answers,qid) for qid in QUESTIONS}
    # Persisted narrative and typed findings survive compaction; do not hash
    # transient/unbounded audit strings or this review's own history.
    typed={qid:item.get("adjustment_details",{}) for qid,item in stressor.items()}
    competing={key:(reviews or {}).get(key) for key in ("assessed_activation","assessed_depression","chronic_pattern","psychosis")}
    return evidence_hash({"clinical":{"value":review_hash(answers)},"stressor":{"value":evidence_hash(stressor)},
        "typed":{"value":typed},"competing_reviews":{"value":competing}})


def apply_adjustment_review(assessment,answers,reviews,*,enabled):
    from .chronic_exclusions import valid_review
    snapshot=adjustment_review_hash(answers,reviews)
    review=(reviews or {}).get("adjustment")
    valid=enabled and payload(answers,"ST01").get("value")=="YES" and valid_review(review,snapshot) and isinstance(review.get("decision"),str) and review.get("decision") in {"SUPPORTED","NOT_SUPPORTED","DEFER"}
    if valid and review["decision"]=="SUPPORTED":
        valid=supported_review_ready(review) and not assessment["competing_mood_evidence"]
    result={**assessment,"evidence_hash":snapshot,"review":{**review,"stale":not valid} if isinstance(review,dict) else None,
        "route_ready":False,"reaction_duration":None,"patient_findings":{key:assessment[key] for key in ("onset","continuation","stressor_identified","attributed_impairment")}}
    if not valid:
        return result
    decision=review["decision"]
    if decision=="SUPPORTED":
        result.update(status="clinician_supported",criteria_established=True,requires_clinician_validation=False,
            onset=review["onset"],continuation=review["continuation"],stressor_identified=True,
            stressor_description=review["stressor_description"],no_better_explanation="clinician_confirmed",
            chronic_reaction_supported=review["chronic_reaction"],reaction_duration=review["reaction_duration"],route_ready=True,
            missing_information=[],conflicts=[])
    elif decision=="NOT_SUPPORTED":
        result.update(status="not_supported_after_clinician_review",no_better_explanation="reviewed_not_supported",missing_information=[],requires_clinician_validation=False)
    else:
        result.update(status="deferred_by_clinician")
    return result


def supported_review_ready(review):
    return (all(review.get(key) is True for key in ("no_better_explanation","not_exacerbation","grief_trauma_reviewed","clinically_significant_reaction"))
        and review.get("onset")=="met" and review.get("continuation")=="met" and type(review.get("chronic_reaction")) is bool
        and all(isinstance(review.get(key),str) and review[key].strip().lower() not in {"","not sure","unsure","unknown","none","n/a"} for key in ("stressor_description","reaction_duration")))
