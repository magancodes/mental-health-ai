"""Shared symptom evidence for eleven premenstrual domains; no PMDD diagnosis.

Primary episode values and chronic findings remain independent. Each domain is
counted once regardless of how many sources or physical complaints support it.
"""
import re

from .causality import evidence_hash

SCHEMA = "menstrual_symptoms_v1"
DOMAINS = {
    "lability": ("Marked mood swings, sudden sadness/tearfulness or rejection sensitivity", True, ("PM05",), r"mood swing|labil|tearful|sudden.*sad|rejection"),
    "irritability": ("Marked irritability, anger or interpersonal conflict", True, ("B16",), r"irritab|anger|angry|conflict"),
    "depressed_mood": ("Marked depressed mood, hopelessness or self-deprecating thoughts", True, ("D01",), r"depress|low mood|hopeless|self.deprecat|sad"),
    "anxiety": ("Marked anxiety, tension or feeling keyed up/on edge", True, ("A01_DEP", "A01_ACT"), r"anxi|tense|tension|keyed up|on edge"),
    "interest": ("Decreased interest in usual activities", False, ("D02",), r"interest|enjoy|hobb|activities"),
    "concentration": ("Difficulty concentrating", False, ("D12",), r"concentrat|focus"),
    "energy": ("Lethargy, easy fatigue or marked lack of energy", False, ("D03",), r"fatigue|tired|letharg|low energy|lack of energy"),
    "appetite": ("Marked appetite change, overeating or specific food cravings", False, ("D10",), r"appetite|overeat|crav"),
    "sleep": ("Insomnia or excessive sleep", False, ("D04",), r"insomnia|sleep|waking"),
    "overwhelmed": ("Feeling overwhelmed or out of control", False, ("PM06",), r"overwhelm|out of control"),
    "physical": ("Breast tenderness/swelling, joint or muscle pain, bloating or weight gain", False, ("PM07",), r"breast|joint|muscle|bloat|weight gain"),
}
DEDICATED = {"PM05", "PM06", "PM07"}
VALUES = ("CYCLICAL", "CONFINED_TO_WINDOW", "PERSISTENT_WORSENING", "PERSISTS", "AFTER_UNCLEAR", "ABSENT", "UNCERTAIN")
POSITIVE_VALUES = {"CYCLICAL", "CONFINED_TO_WINDOW", "PERSISTENT_WORSENING", "PERSISTS", "AFTER_UNCLEAR"}
PRE_WINDOW = r"\bpremenstrual(?:ly)?\b|final week before (?:my |the )?(?:period|menstruation)|week before (?:my |the )?(?:period|menstruation)"
MARKED = r"marked|severe|intense|extreme|significant"


def _payload(answers, qid):
    value = answers.get(qid)
    return value if isinstance(value, dict) else {"value": value}


def active(answers, version):
    from .mood_mvp_questions import PMDD_SYMPTOM_ROUTES
    return (version in PMDD_SYMPTOM_ROUTES and _payload(answers,"PM00").get("value") in {"YES","UNSURE"}
        and _payload(answers,"PM01").get("value") in {"YES","UNSURE"})


def context_hash(answers):
    return evidence_hash({"schema": SCHEMA, **{qid: answers.get(qid) for qid in ("PM00","PM01","PM02","PM03")}})


def premenstrual_denial(quote, domain, *, single_context=False):
    """Reject positive labels contradicted by an explicit premenstrual denial.

    Keep postmenstrual absence separate: "fatigue before; no fatigue after"
    is positive premenstrual evidence. Ambiguous prose still needs review.
    """
    terms="(?:"+DOMAINS[domain][3]+")"+r"\w*"
    negative=re.compile(
        r"\b(?:no|without|only mild|never (?:have|get|feel|experience)|(?:do not|don't|don’t) (?:have|get|feel|experience))\s+"
        r"(?:(?:any|marked|severe|significant|intense|such|premenstrual)\s+)*"+terms
        +"|"+terms+r"(?:\s+\w+){0,3}\s+(?:absent|not present|never occur|does not occur|do not occur|not premenstrual|not (?:related|linked|tied) to (?:my |the )?period|below (?:the |described )?(?:threshold|level))",re.I)
    phase="pre" if single_context else None
    for clause in re.split(r"[;.!?,]|\bbut\b|\bwhereas\b|\band\s+(?=after|before|during|in the)",quote,flags=re.I):
        anchors=sorted([(m.start(),'pre') for m in re.finditer(PRE_WINDOW,clause,re.I)]
            +[(m.start(),'post') for m in re.finditer(r"after (?:my |the )?(?:period|menstruation)|postmenstrual|afterward",clause,re.I)])
        for match in negative.finditer(clause):
            following=[value for pos,value in anchors if pos>=match.start()]
            preceding=[value for pos,value in anchors if pos<match.start()]
            scope=following[0] if following else preceding[-1] if preceding else phase
            if scope=='pre':
                return True
        if anchors:
            phase=anchors[-1][1]
    return False


def _explicit_reuse(payload, domain, answers, qid):
    """Reuse only a positive, explicitly scoped/qualified source quote, never a bare score."""
    quote = payload.get("evidence")
    if payload.get("value") not in {"PRESENT","ABSENT"} or not isinstance(quote,str) or not quote.strip():
        return None
    label, core, _, terms = DOMAINS[domain]
    timing_qid = 'B23' if qid=='B16' or qid.endswith('_ACT') else 'D21'
    if _payload(answers,timing_qid).get('value')=='PAST' and not re.search(r"past year|previous year|current.*cycle|same.*premenstrual pattern",quote,re.I):
        return None
    if not re.search(PRE_WINDOW,quote,re.I) or not re.search(terms,quote,re.I):
        return None
    if payload.get("value")=="ABSENT":
        return {"value":"ABSENT","evidence":quote,"basis":"explicit_existing_quote"} if premenstrual_denial(quote,domain) else None
    if re.search(r"no (?:fatigue|anxiety|irritability|depressed mood|sleep problems).*before|not (?:depressed|irritable|anxious).*before",quote,re.I):
        return None
    if premenstrual_denial(quote,domain):
        return None
    if core and not re.search(MARKED,quote,re.I):
        return None
    if re.search(r"not sure|unsure|not (?:marked|severe|present)|only mild",quote,re.I):
        return None
    if domain == "appetite" and not re.search(r"crav|overeat|marked.*appetite",quote,re.I):
        return None
    after = bool(re.search(r"after (?:my |the )?(?:period|menstruation)|postmenstrual",quote,re.I))
    minimal = after and bool(re.search(r"minimal(?!\s+(?:improvement|change|relief|benefit|reduction))|absent|(?:almost |mostly |completely )?gone|symptom.free",quote,re.I)) and not re.search(r"not.{0,12}(?:minimal|absent|gone)|still significant",quote,re.I)
    persists = after and bool(re.search(r"still significant|persist|remain significant",quote,re.I))
    return {"value":"CYCLICAL" if minimal and not persists else "PERSISTS" if persists else "AFTER_UNCLEAR",
        "evidence":quote, "basis":"explicit_existing_quote"}


def sources(answers, domain, *, exclude=None):
    candidates=[]
    snap=context_hash(answers)
    qids=(*DOMAINS[domain][2], "PM_REVIEW")
    for qid in qids:
        if qid==exclude:
            continue
        payload=_payload(answers,qid)
        sidecar=payload.get("menstrual_symptoms")
        sidecar=sidecar if isinstance(sidecar,dict) else {}
        item=sidecar.get(domain)
        if isinstance(item,dict):
            # Old context must never be recovered by re-reading its original prose.
            if payload.get("menstrual_symptom_context_hash")==snap and item.get("value") in VALUES:
                checked=item
                if item['value'] in POSITIVE_VALUES and isinstance(item.get('evidence'),str) and premenstrual_denial(item['evidence'],domain):
                    checked={**item,'value':'UNCERTAIN','reported_value':item['value'],
                        'reason':'Positive finding conflicts with an explicit premenstrual denial; clinician clarification required.'}
                candidates.append({**checked,"question_id":qid,"basis":"scoped_answer"})
        elif qid in DOMAINS[domain][2]:
            reuse=_explicit_reuse(payload,domain,answers,qid)
            if reuse:
                candidates.append({**reuse,"question_id":qid})
    return candidates


def domains_for(qid, answers):
    if qid=="PM_REVIEW":
        return [domain for domain, (_,_,qids,_) in DOMAINS.items()
            if not set(qids)&DEDICATED and not sources(answers,domain,exclude=qid)]
    return [domain for domain, (_,_,qids,_) in DOMAINS.items()
        if qid in qids and not sources(answers,domain,exclude=qid)]


def _field(domain, answers, version):
    label=DOMAINS[domain][0]
    minimal=_payload(answers,"PM03").get("menstrual_timing",{}).get("value")=="MINIMAL_OR_ABSENT"
    cyclic=("Present in the final week before my period; follows the improvement/minimal-symptom pattern I described"
        if minimal else "Present in the final week before my period; becomes minimal or absent after my period")
    options=[(cyclic,"CYCLICAL"),
        ("Present in the final week before my period; stays significant afterward","PERSISTS"),
        ("Present in the final week before my period; not sure what happens afterward","AFTER_UNCLEAR"),
        ("Absent or below the described symptom level in the final week before my period","ABSENT"),
        ("Not sure whether this symptom occurs at that level before my period","UNCERTAIN")]
    from .mood_mvp_questions import PMDD_DIFFERENTIATION_ROUTES
    if version in PMDD_DIFFERENTIATION_ROUTES and domain != "physical":
        options.insert(0,("Present in the final week before my period; limited to the premenstrual/early-menstrual window and minimal throughout the rest of the cycle","CONFINED_TO_WINDOW"))
        options.insert(1,("Clinically important throughout the rest of the cycle, and worse in the final week before my period","PERSISTENT_WORSENING"))
    return {"id":"menstrual_"+domain,"domain":domain,"scope":"premenstrual",
        "label":"Premenstrual pattern — "+label.lower(),
        "options":[{"label":text,"value":value} for text,value in options]}


def shared_form(qid, answers, version, base_form=None):
    if not active(answers,version):
        return base_form
    domains=domains_for(qid,answers)
    if not domains:
        return base_form
    from .mood_mvp_questions import MVP_QUESTIONS
    if base_form is None and qid not in DEDICATED|{"PM_REVIEW"}:
        from .chronic_features import symptom_form
        if qid in {"D01","D02","D03","D04","D10","D12"}:
            base_form=symptom_form(qid,answers,version,episode_only=True)
        else:
            spec=MVP_QUESTIONS[qid]
            activation=qid=="B16"
            primary="Particular high-energy or irritable period" if activation or qid.endswith("_ACT") else "Particular low-mood period"
            base_form={"question_id":qid,"synthetic_primary":True,"question":spec.text,
                "fields":[{"id":"episode","label":primary+" — "+("irritability" if activation else "tension or anxiety"),
                    "options":[{"label":text,"value":value,"episode_value":value} for text,value in
                        (("Present in that period" if activation else "Present on most days of that period","PRESENT"),
                         ("Absent or not at the described frequency","ABSENT"),("Not sure","UNCERTAIN"))]}]}
    if base_form and not base_form.get("kind"):
        base_form={**base_form,"synthetic_primary":not any(f['id']!='episode' for f in base_form['fields'])}
    fields=list(base_form["fields"]) if base_form else []
    fields.extend(_field(domain,answers,version) for domain in domains)
    return {"kind":"shared_symptoms","question_id":qid,"base_form":base_form,
        "context_hash":evidence_hash({"menstrual":{"value":context_hash(answers)},
            "base":{"value":base_form.get("context_hash") if base_form else None}}),
        "question":(base_form["question"] + " Separately, rate " + "; ".join(DOMAINS[d][0].lower() for d in domains)
            + " in the final week before your period, and what happens afterward. Keep each context separate."
            if base_form else "In the final week before your period, do you experience "
            + "; ".join(DOMAINS[d][0].lower() for d in domains) + "? What happens to these symptoms after your period?"),
        "fields":fields}


def primary_spec(spec, form):
    """Retain the existing normalizer/schema for the episode and chronic contexts."""
    base=form.get('base_form')
    metadata={**spec.metadata,'period_form':base if base and not base.get('synthetic_primary') else None}
    return spec.model_copy(update={'text':base['question'] if base else spec.text,'metadata':metadata})


def field_schema(form):
    fields=[f for f in form["fields"] if f.get("scope")=="premenstrual"]
    return {"type":"object","additionalProperties":False,"required":[f['domain'] for f in fields],
        "properties":{f['domain']:{"type":"object","additionalProperties":False,"required":["value","evidence"],
            "properties":{"value":{"type":"string","enum":[o["value"] for o in f["options"]]},"evidence":{"type":"string"}}} for f in fields}}


def validate_findings(form, findings, reply, *, selected=False):
    findings=findings if isinstance(findings,dict) else {}
    out={}
    single_context = not form.get('base_form') and len(form['fields']) == 1
    for field in form['fields']:
        if field.get('scope')!='premenstrual':
            continue
        domain=field['domain']
        item=findings.get(domain)
        item=item if isinstance(item,dict) else {}
        value,quote=item.get('value'),item.get('evidence')
        valid=isinstance(value,str) and value in {o['value'] for o in field['options']} and isinstance(quote,str) and bool(quote.strip()) and quote in reply
        if valid and not selected and value!='UNCERTAIN':
            affirmation = quote.strip().lower().strip(" .!?") in {"yes","yes, i do","i do"}
            denial = quote.strip().lower().strip(" .!?") in {"no","no, i don't","i don't"}
            valid=bool((single_context or re.search(PRE_WINDOW,quote,re.I))
                and (re.search(DOMAINS[domain][3],quote,re.I) or single_context and (affirmation or denial)))
            if value=='ABSENT' and not (single_context and denial or premenstrual_denial(quote,domain,single_context=single_context)):
                valid=False
            if value in {'CONFINED_TO_WINDOW','PERSISTENT_WORSENING'}:
                from .menstrual_differentiation import _outside_quote
                expected='CLEAR' if value=='CONFINED_TO_WINDOW' else 'PERSISTENT_WORSENING'
                if _outside_quote(quote,domain)!=expected:
                    value='AFTER_UNCLEAR'
            if value!='ABSENT':
                if premenstrual_denial(quote,domain,single_context=single_context):
                    valid=False
                if DOMAINS[domain][1] and not (re.search(MARKED,quote,re.I) or single_context and affirmation):
                    valid=False
                if re.search(r"only mild|not (?:marked|severe)|not sure|unsure",quote,re.I):
                    valid=False
                if domain=='appetite' and not re.search(r"crav|overeat|marked.*appetite",quote,re.I):
                    valid=False
                if value=='CYCLICAL' and not (re.search(r"after (?:my |the )?(?:period|menstruation)|postmenstrual",quote,re.I)
                    and re.search(r"minimal(?!\s+(?:improvement|change|relief|benefit|reduction))|absent|(?:almost |mostly |completely )?gone|symptom.free",quote,re.I)
                    and not re.search(r"not.{0,12}(?:minimal|absent|gone)|still significant",quote,re.I)):
                    value='AFTER_UNCLEAR'
                if value=='PERSISTS' and not (re.search(r"after (?:my |the )?(?:period|menstruation)|postmenstrual",quote,re.I)
                    and re.search(r"still significant|persist|remain significant",quote,re.I)):
                    value='AFTER_UNCLEAR'
        out[domain]={"value":value if valid else "UNCERTAIN","evidence":quote if valid else ""}
    return out


def primary_value(findings):
    values=[item['value'] for item in findings.values()]
    return 'PRESENT' if any(v in POSITIVE_VALUES for v in values) else 'ABSENT' if values and all(v=='ABSENT' for v in values) else 'UNCERTAIN'


def parse_shared_selection(form, reply):
    lines=reply.strip().splitlines()
    if len(lines)!=len(form['fields']):
        return None
    findings={}
    base_lines=[]
    for field,line in zip(form['fields'],lines):
        if field.get('scope')!='premenstrual':
            base_lines.append(line)
            continue
        found=next((o for o in field['options'] if line.strip()==f"{field['label']}: {o['label']}"),None)
        if found is None:
            return None
        findings[field['domain']]={"value":found['value'],"evidence":line.strip()}
    base=form.get('base_form')
    if base:
        from .chronic_features import parse_form_reply
        result=parse_form_reply(base,'\n'.join(base_lines))
        if result is None:
            return None
    else:
        result={"question_id":form['question_id'],"normalized":primary_value(findings),'evidence':reply}
    result['menstrual_symptoms']=validate_findings(form,findings,reply,selected=True)
    return result


def supplemental_route(answers, version):
    if not active(answers,version):
        return []
    route=['PM05','PM06','PM07']
    if domains_for('PM_REVIEW',answers):
        route.append('PM_REVIEW')
    return route


def scope_answered(answers, qid):
    """Only menstrual-only turns need scope-level completion; episode turns stay answered."""
    if qid not in DEDICATED|{'PM_REVIEW'}:
        return True
    domains=domains_for(qid,answers)
    payload=_payload(answers,qid)
    findings=payload.get('menstrual_symptoms') or {}
    return payload.get('menstrual_symptom_context_hash')==context_hash(answers) and all(domain in findings for domain in domains)


def assess_symptoms(answers,version):
    enabled=active(answers,version)
    rows=[]
    for domain,(label,core,qids,_) in DOMAINS.items():
        evidence=sources(answers,domain) if enabled else []
        known={item['value']=='ABSENT' for item in evidence if item['value']!='UNCERTAIN'}
        values={item["value"] for item in evidence}
        conflict=len(known)>1 or bool(values & {"CYCLICAL","CONFINED_TO_WINDOW"} and values & {"PERSISTS","PERSISTENT_WORSENING"})
        present=[item for item in evidence if item['value'] in POSITIVE_VALUES]
        state=('uncertain' if conflict else 'present' if present else 'absent' if any(item['value']=='ABSENT' for item in evidence)
            else 'uncertain' if any(item.get('evidence') for item in evidence) else 'not_assessed')
        stale=any((_payload(answers,qid).get('menstrual_symptoms') or {}).get(domain)
            and _payload(answers,qid).get('menstrual_symptom_context_hash')!=context_hash(answers) for qid in (*qids,'PM_REVIEW'))
        rows.append({'id':domain,'label':label,'core':core,'state':state,'evidence':evidence,
            'postmenstrual_states':sorted({item['value'] for item in present}),'conflict':conflict,'stale':stale})
    confirmed=sum(r['state']=='present' for r in rows)
    core_count=sum(r['state']=='present' and r['core'] for r in rows)
    possible=sum(r['state']!='absent' for r in rows)
    possible_core=sum(r['state']!='absent' and r['core'] for r in rows)
    status=('not_applicable' if not enabled else 'met' if confirmed>=5 and core_count>=1
        else 'not_met' if possible<5 or possible_core<1 else 'unresolved')
    minimal=(_payload(answers,'PM03').get('menstrual_timing') or {}).get('value')=='MINIMAL_OR_ABSENT'
    conflicts=[r['id'] for r in rows if r['conflict'] or (minimal and bool({'PERSISTS','PERSISTENT_WORSENING'} & set(r['postmenstrual_states'])))]
    return {'cyclical_count':sum(r['state']=='present' and bool({'CYCLICAL','CONFINED_TO_WINDOW'} & set(r['postmenstrual_states'])) for r in rows),
        'schema_version':SCHEMA,'scope':'retrospective_premenstrual_symptoms','applicable':enabled,
        'status':status,'confirmed_count':confirmed,'core_count':core_count,
        'possible_count':possible if enabled else None,'possible_core_count':possible_core if enabled else None,
        'required_count':5,'required_core_count':1,'domains':rows if enabled else [],
        'missing_information':([r['label'] for r in rows if r['state'] in {'uncertain','not_assessed'}] +
            ['Postmenstrual course of '+r['label'].lower() for r in rows if r['state']=='present' and r['postmenstrual_states']==['AFTER_UNCLEAR']]) if enabled else [],
        'conflicts':conflicts,'establishes_pmdd':False,'requires_clinician_validation':True}
