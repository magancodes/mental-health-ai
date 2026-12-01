"""Independent menstrual-pattern distress/interference on the shared F07/F08 turns."""
import re

from .causality import evidence_hash
from .chronic_impact import combine_distress_or_impairment
from .menstrual_symptoms import active as symptoms_active, context_hash as symptom_hash

SCHEMA = "menstrual_impact_v1"
KINDS = {"F07":"functioning", "F08":"distress"}
OPTIONS = {
    "functioning": (
        ("No or minimal interference from these premenstrual symptoms", "NONE_OR_MINIMAL", False),
        ("Noticeable difficulties, but no significant interference from these premenstrual symptoms", "NOTICEABLE_NOT_SIGNIFICANT", False),
        ("Significant interference with work, study, relationships or usual activities from these premenstrual symptoms", "SIGNIFICANT_INTERFERENCE", True),
        ("Major disruption or needing help due to these premenstrual symptoms", "MAJOR_DISRUPTION", True),
        ("Not sure whether these premenstrual symptoms cause significant interference", "UNCERTAIN", None),
    ),
    "distress": (
        ("Yes, significant emotional distress from these premenstrual symptoms", "YES", True),
        ("Only mild emotional distress from these premenstrual symptoms, not significant", "MILD", False),
        ("No significant emotional distress from these premenstrual symptoms", "NO", False),
        ("Not sure whether these premenstrual symptoms cause significant emotional distress", "UNSURE", None),
    ),
}
PM = r"premenstrual|before (?:my |the )?(?:period|menstruation)"
SYMPTOM = r"symptoms|mood|irritab|anxi|fatigue|depress|cramp|bloat"
CAUSE = r"due to|because|caus|from|make|made|led to|result|affect|interfer|disrupt|prevent"


def _payload(answers, qid):
    value=answers.get(qid)
    return value if isinstance(value,dict) else {"value":value}


def active(answers, version):
    from .mood_mvp_questions import PMDD_IMPACT_ROUTES
    return version in PMDD_IMPACT_ROUTES and symptoms_active(answers,version)


def context_hash(answers):
    return evidence_hash({"schema":SCHEMA,"menstrual":{"value":symptom_hash(answers)}})


def truth(kind, value):
    return next((met for _,code,met in OPTIONS[kind] if code==value),None)


def unknown(kind):
    return "UNCERTAIN" if kind=="functioning" else "UNSURE"


def interpret_quote(kind, quote):
    """Conservative reuse of explicitly attributed, significant (or explicitly mild/absent) impact."""
    if not isinstance(quote,str) or not quote.strip() or not re.search(PM,quote,re.I):
        return None
    if not re.search(SYMPTOM,quote,re.I) or not re.search(CAUSE,quote,re.I):
        return None
    if re.search(r"not (?:due to|because of|caused by|from)|outside.*premenstrual|at other times",quote,re.I):
        return None
    content = (r"work|study|school|relationship|activit|routine|daily life|function|interference|disruption"
        if kind=="functioning" else r"distress")
    if not re.search(content,quote,re.I):
        return None
    if re.search(r"not sure|unsure|cannot tell|can't tell|uncertain",quote,re.I):
        return {"value":unknown(kind),"evidence":quote}
    target=r"(?:interference|impact|disruption|impairment|difficulties)" if kind=='functioning' else r"distress"
    negative_cause=bool(re.search(
        r"(?:do(?:es)? not|don['’]t|doesn['’]t|not|never)\s+(?:cause|create|produce|lead to|result in)\s+"
        r"(?:any\s+)?(?:clinically\s+)?(?:(?:significant|major|severe|marked|intense)\s+)?"
        r"(?:(?:emotional|functional|daily)\s+)*"+target,quote,re.I))
    if kind=="functioning":
        negative=negative_cause or re.search(r"no (?:or minimal |significant |functional |marked |major )?(?:interference|impact|disruption)|not (?:cause (?:any |significant )?)?(?:interference|impact|disruption)|not (?:(?:significantly|severely|markedly) )?(?:affect|interfere|disrupt|impair)|not significant|only (?:minor|mild|slight) (?:functional )?(?:impact|interference|difficulties)|noticeable.{0,30}no significant",quote,re.I)
        positive=re.search(r"(?:significant|major|severe|marked) (?:functional |daily |negative )?(?:interference|impact|disruption|impairment|difficulties)|(?:cannot|can't|unable to|prevent.{0,12}) (?:work|study|function)|miss(?:ed|ing)? (?:work|school|classes)|(?:significantly|severely|markedly) (?:affect|interfere|disrupt|impair)",quote,re.I)
        code="SIGNIFICANT_INTERFERENCE" if positive and not negative else "NONE_OR_MINIMAL" if negative else None
    else:
        negative=negative_cause or re.search(r"no (?:significant |emotional |significant emotional )?distress|not (?:clinically )?significant|(?:only )?(?:mild|minor|slight) (?:emotional )?distress",quote,re.I)
        positive=re.search(r"(?:significant|severe|marked|intense) (?:emotional )?distress|distress.{0,18}(?:significant|severe|marked|intense)",quote,re.I)
        code="YES" if positive and not negative else "NO" if negative else None
    return {"value":code,"evidence":quote} if code else None


def sources(answers, kind):
    qid=next(q for q,k in KINDS.items() if k==kind)
    snap=context_hash(answers)
    result=[]
    own=_payload(answers,qid)
    saved=own.get("menstrual_impact")
    saved=saved if isinstance(saved,dict) else {}
    item=saved.get(kind)
    if isinstance(item,dict):
        if own.get("menstrual_impact_context_hash")==snap:
            checked=item
            interpreted=interpret_quote(kind,item.get('evidence')) if truth(kind,item.get('value')) is True else None
            if interpreted is not None and truth(kind,interpreted['value']) is False:
                checked={**item,'value':unknown(kind),'reported_value':item['value'],
                    'reason':'Positive impact finding conflicts with an explicit denial; clinician clarification required.'}
            result.append({**checked,"question_id":qid,"basis":"scoped_answer",
                "question":own.get("menstrual_impact_question") or own.get("asked","")})
        # A stale scoped finding must not be resurrected from its source prose.
        return result
    for source_id in answers:
        payload=_payload(answers,source_id)
        quote=payload.get("evidence")
        if source_id.startswith(('D','F')) and _payload(answers,'D21').get('value')=='PAST':
            if not isinstance(quote,str) or not re.search(r"previous year|past year|current.*cycle|same.*premenstrual pattern",quote,re.I):
                continue
        finding=interpret_quote(kind,quote)
        if finding:
            result.append({**finding,"question_id":source_id,"basis":"explicit_existing_quote","question":payload.get("asked","")})
    return result


def scope_answered(answers,qid):
    return bool(sources(answers,KINDS[qid]))


def impact_form(qid,answers,version,age=None,base_form=None):
    if qid not in KINDS or not active(answers,version) or scope_answered(answers,qid):
        return base_form
    previous=_payload(answers,qid)
    preserve=previous.get("value") not in (None,"","unknown")
    if preserve:
        base_form=None
    elif base_form is None:
        from .chronic_impact import impact_form as episode_form
        base_form=episode_form(qid,answers,version,age,episode_only=True)
    kind=KINDS[qid]
    subject="significant interference with work, study, relationships or usual activities" if kind=="functioning" else "clinically significant emotional distress"
    field={"id":"menstrual_"+kind,"scope":"menstrual_impact","impact_kind":kind,
        "label":"Premenstrual symptoms — "+subject,
        "options":[{"label":label,"value":code} for label,code,_ in OPTIONS[kind]]}
    fields=list(base_form['fields']) if base_form else []
    fields.append(field)
    question=(base_form['question']+" Separately, how much do the premenstrual symptoms cause "+subject+"? Keep the contexts separate."
        if base_form else "Thinking only about the premenstrual symptoms, do they cause "+subject+"?")
    return {"kind":"shared_impact","question_id":qid,"base_form":base_form,
        "preserve_primary":preserve,"primary_value":previous.get('value'),"primary_evidence":previous.get('evidence',''),
        "context_hash":evidence_hash({"menstrual":{"value":context_hash(answers)},
            "base":{"value":base_form.get('context_hash') if base_form else None}}),
        "question":question,"fields":fields}


def field_schema(form):
    field=next(f for f in form['fields'] if f.get('scope')=='menstrual_impact')
    return {"type":"object","additionalProperties":False,"required":[field['impact_kind']],
        "properties":{field['impact_kind']:{"type":"object","additionalProperties":False,"required":["value","evidence"],
            "properties":{"value":{"type":"string","enum":[o['value'] for o in field['options']]},"evidence":{"type":"string"}}}}}


def validate_findings(form,findings,reply,*,selected=False):
    findings=findings if isinstance(findings,dict) else {}
    field=next(f for f in form['fields'] if f.get('scope')=='menstrual_impact')
    kind=field['impact_kind']
    item=findings.get(kind)
    item=item if isinstance(item,dict) else {}
    value,quote=item.get('value'),item.get('evidence')
    valid=isinstance(value,str) and value in {o['value'] for o in field['options']} and isinstance(quote,str) and bool(quote.strip()) and quote in reply
    if valid and not selected:
        interpreted=interpret_quote(kind,quote)
        # A single menstrual-only prompt supplies attribution for a direct bounded answer.
        short=quote.strip().lower().strip(' .!?')
        if not form.get('base_form') and short in {'yes','no','not sure'}:
            if short=='not sure':
                interpreted={'value':unknown(kind),'evidence':quote}
            elif short=='no':
                interpreted={'value':'NONE_OR_MINIMAL' if kind=='functioning' else 'NO','evidence':quote}
            elif short=='yes':
                interpreted={'value':'SIGNIFICANT_INTERFERENCE' if kind=='functioning' else 'YES','evidence':quote}
        if interpreted is None or truth(kind,interpreted['value']) is not truth(kind,value):
            valid=False
    return {kind:{"value":value if valid else unknown(kind),"evidence":quote if valid else ""}}


def parse_selection(form,reply):
    lines=reply.strip().splitlines()
    if len(lines)!=len(form['fields']):
        return None
    base_lines=[]
    findings={}
    for field,line in zip(form['fields'],lines):
        if field.get('scope')!='menstrual_impact':
            base_lines.append(line)
            continue
        option=next((o for o in field['options'] if line.strip()==f"{field['label']}: {o['label']}"),None)
        if option is None:
            return None
        findings[field['impact_kind']]={'value':option['value'],'evidence':line.strip()}
    if form.get('base_form'):
        from .chronic_features import parse_form_reply
        result=parse_form_reply(form['base_form'],'\n'.join(base_lines))
        if result is None:
            return None
    else:
        result={'question_id':form['question_id'],'normalized':form['primary_value'],'evidence':form['primary_evidence']}
    result['menstrual_impact']=validate_findings(form,findings,reply,selected=True)
    return result


def assess_impact(answers,version):
    applicable=active(answers,version)
    rows=[]
    for qid,kind in KINDS.items():
        evidence=sources(answers,kind) if applicable else []
        known={truth(kind,item.get('value')) for item in evidence if truth(kind,item.get('value')) is not None}
        conflict=len(known)>1
        finding=next(iter(known)) if len(known)==1 else None
        state='present' if finding is True else 'absent' if finding is False else 'uncertain' if any(i.get('evidence') for i in evidence) else 'not_assessed'
        payload=_payload(answers,qid)
        rows.append({'label':'Significant interference' if kind=='functioning' else 'Significant emotional distress',
            'id':kind,'question_id':qid,'finding':finding,'state':state,'sources':evidence,
            'conflict':conflict,'stale':bool(payload.get('menstrual_impact')) and payload.get('menstrual_impact_context_hash')!=context_hash(answers)})
    impairment,distress=[row['finding'] for row in rows]
    criterion=combine_distress_or_impairment(impairment,distress) if applicable else None
    status='not_applicable' if not applicable else 'met' if criterion is True else 'not_met' if criterion is False else 'unresolved'
    return {'schema_version':SCHEMA,'scope':'premenstrual_pattern','applicable':applicable,'status':status,
        'distress_or_impairment':criterion,'impairment':impairment,'distress':distress,
        'findings':rows if applicable else [],'conflicts':[r['id'] for r in rows if r['conflict']],
        'missing_information':["Premenstrual "+r['id']+" remains unresolved; establish significant impact attributable to the premenstrual symptoms." for r in rows if r['finding'] is None] if applicable and criterion is None else [],
        'establishes_pmdd':False,'requires_clinician_validation':True}
