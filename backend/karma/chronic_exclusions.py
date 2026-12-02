"""Shared exposure turns and clinician adjudication of the whole chronic period."""
from .causality import evidence_hash
from .chronic_duration import assess_duration
from .chronic_features import context_hash

SCREEN_SOURCES={"SUB01_DEP":"substance","MED01_DEP":"medication","MEDC01_DEP":"medical"}
REVIEW_SOURCES={"substance","medication","medical","psychosis"}


def validate_exposure(form,findings,reply):
    import re
    from .adjustment import validate_details
    selected=validate_details({**form,"fields":[f for f in form["fields"] if f["id"]!="episode"]},findings,reply)
    return {key:item for key,item in selected.items() if item["value"]=="UNSURE" or re.search(r"longer.term|chronic|both",item["evidence"],re.I)}


def exposure_form(qid,answers,version,age=None):
    from .mood_mvp_questions import PDD_REVIEW_ROUTES
    if version not in PDD_REVIEW_ROUTES or qid not in SCREEN_SOURCES or assess_duration(answers,enabled=True,patient_age=age)["status"]!="met":
        return None
    subject={"substance":"alcohol or other substance use","medication":"starting, stopping or changing medication","medical":"a medical or neurological condition"}[SCREEN_SOURCES[qid]]
    opts=[{"value":"YES","label":"Yes"},{"value":"NO","label":"No"},{"value":"UNSURE","label":"Not sure"}]
    return {"kind":"exposure","question_id":qid,"context_hash":context_hash(answers),
        "question":f"Was there {subject} during either period? Rate the particular depressive period and the longer-term pattern separately. An exposure or condition does not by itself establish the cause of symptoms.",
        "fields":[{"id":"episode","label":"Particular depressive period — exposure or condition","options":opts},
            {"id":"exposure","label":"Longer-term pattern — exposure or condition","options":opts},
            {"id":"timeline","type":"text","label":"Longer-term details and timing, including whether mood symptoms started before or after it","placeholder":"Your wording, None, or Not sure"}]}


def review_hash(answers):
    relevant={qid:({k:v for k,v in item.items() if not k.startswith("menstrual_exposure") and k!="menstrual_reused_records"} if isinstance(item,dict) else item) for qid,item in answers.items() if not qid.startswith("ST") and not qid.endswith("_PM")}
    sidecars={qid:{key:item[key] for key in ("chronic_features","chronic_context_hash","chronic_impact","chronic_impact_context_hash","chronic_exposure","chronic_exposure_context_hash","timeline_text","age_at_assessment") if key in item}
        for qid,item in relevant.items() if isinstance(item,dict)}
    return evidence_hash({"answers":{"value":evidence_hash(relevant)},"typed_evidence":{"value":sidecars}})


def valid_review(review,snapshot):
    return isinstance(review,dict) and review.get("source")=="clinician" and bool(review.get("clinician_id")) and bool(str(review.get("rationale","")).strip()) and review.get("evidence_hash")==snapshot


def assess_exclusions(answers,reviews,*,enabled,age=None):
    applicable=enabled and assess_duration(answers,enabled=True,patient_age=age)["status"]=="met"
    snapshot=review_hash(answers)
    stored=(reviews or {}).get("chronic_pattern",{})
    stored=stored if isinstance(stored,dict) else {}
    findings=[]
    for source in ("substance","medication","medical","psychosis"):
        qid=next((q for q,s in SCREEN_SOURCES.items() if s==source),None)
        item=answers.get(qid,{}) if qid else {}
        fresh=item.get("chronic_exposure_context_hash")==context_hash(answers)
        sidecar=item.get("chronic_exposure",{}) if fresh else {}
        review=stored.get(source)
        allowed={"BETTER_EXPLANATION","NO_BETTER_EXPLANATION","UNRESOLVED"} if source=="psychosis" else {"LIKELY","UNLIKELY","UNRESOLVED"}
        valid=applicable and valid_review(review,snapshot) and review.get("episode_scope")=="chronic_pattern" and isinstance(review.get("decision"),str) and review.get("decision") in allowed
        decision=review.get("decision") if valid else None
        state="met" if decision in {"UNLIKELY","NO_BETTER_EXPLANATION"} else "not_met" if decision in {"LIKELY","BETTER_EXPLANATION"} else "unresolved" if applicable else "not_assessed"
        findings.append({"id":source,"state":state,"exposure":sidecar.get("exposure",{}).get("value"),
            "timeline":sidecar.get("timeline",{}).get("value"),"evidence":sidecar,"question_id":qid,
            "patient_evidence_stale":bool(item.get("chronic_exposure")) and not fresh,
            "review":{**review,"stale":not valid} if isinstance(review,dict) else None})
    causal=[row for row in findings if row["id"]!="psychosis"]
    combine=lambda rows: "not_met" if any(r["state"]=="not_met" for r in rows) else "met" if all(r["state"]=="met" for r in rows) else "unresolved" if applicable else "not_assessed"
    return {"applicable":applicable,"evidence_hash":snapshot,"findings":findings,"causal_state":combine(causal),
        "psychosis_state":findings[-1]["state"],"requires_clinician_validation":True,
        "scope":"chronic_pattern","status":combine(findings),
        "details":{row["id"]:{**row,"temporal_association_evidence":[row["timeline"]] if row["timeline"] else [],"independence_evidence":[]} for row in findings}}
