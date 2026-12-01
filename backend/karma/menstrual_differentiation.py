"""Cycle comparison of existing mood findings. Routes are review directions, never diagnoses."""
import re

from .causality import evidence_hash
from .menstrual_symptoms import DOMAINS, active as symptom_active, sources as symptom_sources, context_hash as window_hash

SCHEMA = "menstrual_differentiation_v1"
MOOD_DOMAINS = tuple(d for d in DOMAINS if d!='physical')
RELATIONS = {'PM_DEP_REL':'depression','PM_ACT_REL':'activation','PM_CHRONIC_REL':'chronic'}
OUTSIDE_OPTIONS = (
    ("Minimal or absent outside the premenstrual/early-menstrual symptom window", "CLEAR"),
    ("Clinically important throughout the rest of the cycle, and worse premenstrually", "PERSISTENT_WORSENING"),
    ("Clinically important throughout the rest of the cycle, without extra premenstrual worsening", "PERSISTENT_NO_WORSENING"),
    ("Clinically important throughout the rest of the cycle; worsening relationship unclear", "PERSISTENT_UNCLEAR"),
    ("Clinically important in separate periods outside that window", "SEPARATE_EPISODES"),
    ("Not sure about the outside-window pattern", "UNSURE"),
)
RELATION_OPTIONS = (
    ("That same assessed period also occurred outside the menstrual symptom window", "INDEPENDENT"),
    ("That assessed period appeared confined to the menstrual symptom window", "CONFINED"),
    ("Menstrual timing was unavailable or could not be compared for that period", "NO_TIMING"),
    ("Not sure whether that assessed period was independent of the window", "UNSURE"),
)


def _payload(answers,qid):
    value=answers.get(qid)
    return value if isinstance(value,dict) else {'value':value}


def active(answers,version):
    from .mood_mvp_questions import PMDD_DIFFERENTIATION_ROUTES
    return version in PMDD_DIFFERENTIATION_ROUTES and symptom_active(answers,version)


def eligibility(answers,version):
    from .mood_rules import features_from_answers, _episode_bundle
    from .chronic_duration import assess_duration
    from .demographics import known_age
    bundle=_episode_bundle(features_from_answers(answers),mood_route_version=version)
    selected=_payload(answers,'B03').get('value') not in (None,'','unknown')
    return {'depression':bool(bundle['mde']['symptom_met']),
        'activation':bool(selected and (bundle['mania']['met'] or bundle['hypomania']['met'] or bundle['mania']['core'] or bundle['hypomania']['core'])),
        'chronic':assess_duration(answers,enabled=True,patient_age=known_age(answers))['status']=='met'}


def _primary(answers,qids):
    return {qid:{k:(p[k][:400] if k in {'evidence','asked'} and isinstance(p[k],str) else p[k]) for k in ('value','evidence','asked','details') if k in p}
        for qid in qids if isinstance((p:=answers.get(qid)),dict)}


def parent_hash(answers,qid):
    from .mood_mvp_questions import MDE_DOMAINS, ACTIVATION_PERIOD_QUESTION_IDS
    if qid=='PM_COMPARE':
        qids={q for domain in MOOD_DOMAINS for q in DOMAINS[domain][2]}|{'PM_REVIEW','PDD01','PDD02'}
        basis={q:{k:p[k] for k in ('value','menstrual_symptoms','menstrual_symptom_context_hash','chronic_features','chronic_context_hash') if k in p}
            for q in qids if isinstance((p:=answers.get(q)),dict)}
    elif qid=='PM_DEP_REL':
        basis=_primary(answers,{q for ids in MDE_DOMAINS.values() for q in ids}|{'D19','D20','D21','D22','F07','F08'})
    elif qid=='PM_ACT_REL':
        basis=_primary(answers,set(ACTIVATION_PERIOD_QUESTION_IDS)|{'B01','B23','B26','B27','B28'})
    else:
        qids={'PDD01','PDD02','PDD03','PDD04','D03','D04','D10','D12','D14','F07','F08'}
        basis={q:{k:p[k] for k in ('value','chronic_features','chronic_impact','chronic_context_hash','chronic_impact_context_hash','timeline_text') if k in p}
            for q in qids if isinstance((p:=answers.get(q)),dict)}
    return evidence_hash({'basis':{'value':basis},'window':{'value':window_hash(answers)},'schema':SCHEMA})


def _outside_quote(quote,domain):
    if not isinstance(quote,str) or not quote.strip():
        return None
    outside=bool(re.search(r'rest of (?:my |the )?cycle|outside (?:the |my )?(?:premenstrual|menstrual).*window|between (?:the |my )?(?:premenstrual|menstrual).*windows',quote,re.I))
    if not outside:
        return None
    terms=DOMAINS[domain][3] if domain in DOMAINS else r'mood|anxiety'
    if not re.search(terms,quote,re.I) or re.search(r'not sure|unsure|cannot tell',quote,re.I):
        return None
    clear=re.search(r'minimal(?!\s+(?:improvement|change|relief|benefit|reduction))|absent|no (?:clinically important |significant )?(?:mood|anxiety|symptoms)|symptom.free|only.*before.*period',quote,re.I)
    contradictory_clear=bool(re.search(r'(?:not|never) (?:minimal|absent)|not only|not confined|not limited|still significant',quote,re.I))
    mixed_severity=bool(re.search(r'clinically important|significant|marked|severe',quote,re.I) and re.search(r'throughout|persist|ongoing',quote,re.I))
    if clear and not contradictory_clear and not mixed_severity:
        if domain=='other_mood' and not re.search(r'other mood|other.*anxiety|mood (?:or|and) anxiety|all.*(?:mood|anxiety)',quote,re.I):
            return None
        return 'CLEAR'
    important=bool(re.search(r'clinically important|significant|marked|severe',quote,re.I))
    persistent=bool(re.search(r'throughout|persist|ongoing|all.*cycle',quote,re.I))
    if important and persistent:
        if re.search(r'not worse|no (?:extra |additional )?premenstrual worsening|without.*worsen',quote,re.I):
            return 'PERSISTENT_NO_WORSENING'
        if re.search(r'worse|worsen|intensif',quote,re.I) and re.search(r'premenstrual|before.*period',quote,re.I):
            return 'PERSISTENT_WORSENING'
        return 'PERSISTENT_UNCLEAR'
    if important and re.search(r'separate (?:periods|episodes)',quote,re.I):
        return 'SEPARATE_EPISODES'
    return None


def relevant_domains(answers):
    result=[]
    for domain in MOOD_DOMAINS:
        menstrual=symptom_sources(answers,domain)
        present=any(i['value'] not in {'ABSENT','UNCERTAIN'} for i in menstrual)
        episode=any(_payload(answers,q).get('value')=='PRESENT' for q in DOMAINS[domain][2]) or (domain=='depressed_mood' and _payload(answers,'PDD01').get('value')=='YES')
        chronic_key={'depressed_mood':'hopelessness','interest':None}.get(domain,domain)
        chronic=any(((_payload(answers,q).get('chronic_features') or {}).get(chronic_key) or {}).get('state')=='PRESENT'
            for q in ('D03','D04','D10','D12','D14')) if chronic_key else False
        if present or episode or chronic:
            result.append(domain)
    return (*result,'other_mood')


def outside_sources(answers,domain,*,exclude_comparison=False):
    result=[]
    saved=_payload(answers,'PM_COMPARE')
    item=(saved.get('menstrual_comparison') or {}).get(domain)
    if not exclude_comparison and isinstance(item,dict) and saved.get('menstrual_comparison_context_hash')==parent_hash(answers,'PM_COMPARE'):
        result.append({**item,'question_id':'PM_COMPARE','basis':'focused_comparison'})
    if domain in MOOD_DOMAINS:
        for source in symptom_sources(answers,domain):
            value={'CONFINED_TO_WINDOW':'CLEAR','PERSISTENT_WORSENING':'PERSISTENT_WORSENING'}.get(source['value'])
            value=value or _outside_quote(source.get('evidence'),domain)
            if value:
                result.append({'value':value,'evidence':source['evidence'],'question_id':source['question_id'],'basis':'existing_symptom_evidence'})
    else:
        # Only an explicit whole-cycle statement can resolve the catch-all field.
        for qid in ('M00','PM01','PM03'):
            quote=_payload(answers,qid).get('evidence')
            value=_outside_quote(quote,domain)
            if value:
                result.append({'value':value,'evidence':quote,'question_id':qid,'basis':'explicit_existing_quote'})
    return result


def _relation_quote(quote,kind):
    if not isinstance(quote,str) or not quote.strip():
        return None
    subject={'depression':r'low.mood period|depressive (?:period|episode)|depressed episode',
        'activation':r'high.energy period|irritable period|activation period|manic (?:period|episode)|hypomanic (?:period|episode)',
        'chronic':r'chronic|longer.term mood pattern'}[kind]
    if not re.search(subject,quote,re.I):
        return None
    if re.search(r'timing.*(?:unavailable|unknown)|not sure|unsure',quote,re.I):
        return None
    if re.search(r'not independent|cannot establish independence',quote,re.I):
        return None
    if re.search(r'not limited.*(?:premenstrual|menstrual)|also occurred outside.*(?:menstrual|premenstrual)|independent of.*(?:menstrual|premenstrual)',quote,re.I):
        return 'INDEPENDENT'
    if re.search(r'(?:only|confined|limited).*(?:menstrual|premenstrual).*window',quote,re.I):
        return 'CONFINED'
    return None


def relation_sources(answers,qid,*,exclude_comparison=False):
    kind=RELATIONS[qid]
    payload=_payload(answers,qid)
    item=(payload.get('menstrual_comparison') or {}).get('relation')
    result=[]
    if not exclude_comparison and isinstance(item,dict) and payload.get('menstrual_comparison_context_hash')==parent_hash(answers,qid):
        result.append({**item,'question_id':qid,'basis':'focused_comparison'})
    source_ids={'depression':('D19','D20','D21','D22'), 'activation':('B03','B23','B28','B30'), 'chronic':('PDD01','PDD02','PDD04')}[kind]
    for source_id in source_ids:
        quote=_payload(answers,source_id).get('evidence')
        value=_relation_quote(quote,kind)
        if value:
            result.append({'value':value,'evidence':quote,'question_id':source_id,'basis':'explicit_existing_period_relation'})
    return result


def comparison_form(qid,answers,version):
    if not active(answers,version) or qid not in {'PM_COMPARE',*RELATIONS}:
        return None
    if qid=='PM_COMPARE':
        fields=[{'id':domain,'scope':'menstrual_comparison','comparison_key':domain,
            'label':DOMAINS[domain][0] if domain in DOMAINS else 'Other clinically important mood or anxiety symptoms',
            'options':[{'label':label,'value':value} for label,value in OUTSIDE_OPTIONS]}
            for domain in relevant_domains(answers) if len({s['value'] for s in outside_sources(answers,domain,exclude_comparison=True) if s['value']!='UNSURE'})!=1]
        question='Outside the premenstrual/early-menstrual symptom window, which descriptions fit the mood or anxiety symptoms shown? Rate whether they remain clinically important and whether they worsen premenstrually.'
    else:
        kind=RELATIONS[qid]
        if not eligibility(answers,version)[kind] or len({s['value'] for s in relation_sources(answers,qid,exclude_comparison=True) if s['value'] not in {'UNSURE','NO_TIMING'}})==1:
            return None
        period={'depression':'particular low-mood period','activation':'particular high-energy or irritable period','chronic':'longer-term mood pattern'}[kind]
        fields=[{'id':'relation','scope':'menstrual_comparison','comparison_key':'relation',
            'label':'Cycle independence of the '+period,
            'options':[{'label':label,'value':value} for label,value in RELATION_OPTIONS]}]
        question=f'Thinking about the {period} we already assessed, did that same period also occur outside the premenstrual/early-menstrual symptom window, or did it appear confined to that window?'
    if not fields:
        return None
    return {'kind':'menstrual_comparison','question_id':qid,'context_hash':parent_hash(answers,qid),'question':question,'fields':fields}


def question_route(answers,version):
    if not active(answers,version):
        return []
    return [qid for qid in ('PM_COMPARE',*RELATIONS) if comparison_form(qid,answers,version)]


def scope_answered(answers,qid,version):
    form=comparison_form(qid,answers,version)
    if form is None:
        return True
    payload=_payload(answers,qid)
    findings=payload.get('menstrual_comparison') or {}
    return payload.get('menstrual_comparison_context_hash')==parent_hash(answers,qid) and all(f['id'] in findings for f in form['fields'])


def field_schema(form):
    return {'type':'object','additionalProperties':False,'required':[f['id'] for f in form['fields']],
        'properties':{f['id']:{'type':'object','additionalProperties':False,'required':['value','evidence'],
            'properties':{'value':{'type':'string','enum':[o['value'] for o in f['options']]},'evidence':{'type':'string'}}} for f in form['fields']}}


def validate_findings(form,findings,reply,*,selected=False):
    findings=findings if isinstance(findings,dict) else {}
    result={}
    qid=form['question_id']
    for field in form['fields']:
        item=findings.get(field['id'])
        item=item if isinstance(item,dict) else {}
        value,quote=item.get('value'),item.get('evidence')
        valid=isinstance(value,str) and value in {o['value'] for o in field['options']} and isinstance(quote,str) and bool(quote.strip()) and quote in reply
        if valid and not selected and value not in {'UNSURE','NO_TIMING'}:
            if qid=='PM_COMPARE':
                valid=_outside_quote(quote,field['id'])==value
            else:
                valid=_relation_quote(quote,RELATIONS[qid])==value
        result[field['id']]={'value':value if valid else 'UNSURE','evidence':quote if valid else ''}
    return result


def parse_selection(form,reply):
    lines=reply.strip().splitlines()
    if len(lines)!=len(form['fields']):
        return None
    result={}
    for field,line in zip(form['fields'],lines):
        option=next((o for o in field['options'] if line.strip()==f"{field['label']}: {o['label']}"),None)
        if option is None:
            return None
        result[field['id']]={'value':option['value'],'evidence':line.strip()}
    return {'question_id':form['question_id'],'normalized':'RECORDED','evidence':reply,
        'menstrual_comparison':validate_findings(form,result,reply,selected=True)}


def assess_differentiation(answers,version,*,bundle,chronic,pdd,primary,episode_exclusions,timing):
    enabled=active(answers,version)
    rows=[]
    for domain in relevant_domains(answers) if enabled else ():
        evidence=outside_sources(answers,domain)
        known={s['value'] for s in evidence if s['value']!='UNSURE'}
        conflict=len(known)>1
        value=next(iter(known)) if len(known)==1 else 'UNSURE'
        saved=_payload(answers,'PM_COMPARE')
        stale=bool((saved.get('menstrual_comparison') or {}).get(domain)) and saved.get('menstrual_comparison_context_hash')!=parent_hash(answers,'PM_COMPARE')
        rows.append({'id':domain,'label':DOMAINS[domain][0] if domain in DOMAINS else 'Other mood or anxiety symptoms',
            'value':value,'state':'unresolved' if value=='UNSURE' else 'supported','sources':evidence,'conflict':conflict,'stale':stale})
    periods=[]
    eligible=eligibility(answers,version) if enabled else {}
    for qid,kind in RELATIONS.items():
        if not eligible.get(kind):
            continue
        evidence=relation_sources(answers,qid)
        known={s['value'] for s in evidence if s['value'] not in {'UNSURE','NO_TIMING'}}
        value=next(iter(known)) if len(known)==1 else 'NO_TIMING' if not known and any(s['value']=='NO_TIMING' for s in evidence) else 'UNSURE'
        saved=_payload(answers,qid)
        periods.append({'id':kind,'question_id':qid,'value':value,'independent':True if value=='INDEPENDENT' else False if value=='CONFINED' else None,
            'sources':evidence,'conflict':len(known)>1,'stale':bool(saved.get('menstrual_comparison')) and saved.get('menstrual_comparison_context_hash')!=parent_hash(answers,qid)})
    persistent=[r for r in rows if r['value'].startswith('PERSISTENT_')]
    outside=[r for r in rows if r['value'] not in {'CLEAR','UNSURE'}]
    unresolved=[r['label'] for r in rows if r['value']=='UNSURE']
    independent={p['id']:p['independent'] for p in periods}
    worsening=any(r['value']=='PERSISTENT_WORSENING' for r in persistent)
    pme=bool(persistent and worsening)
    persistent_state=True if persistent else None if unresolved else False if rows else None
    worsening_state=True if worsening else None if unresolved or not persistent or any(r['value']=='PERSISTENT_UNCLEAR' for r in persistent) else False
    pme_state=True if pme else False if persistent_state is False or worsening_state is False else None
    outside_present=True if outside else None if unresolved else False if rows else None
    activation_qualifies=bundle['mania']['met'] or bundle['hypomania']['met']
    routes=[]
    if activation_qualifies or independent.get('activation') is True:
        routes.append({'pathway':'bipolar','status':'existing_criteria_supported' if activation_qualifies and independent.get('activation') is True else 'existing_criteria_cycle_relation_pending' if activation_qualifies else 'assessment_required',
            'reason':'Cycle-independent activation was reported; retain the existing activation criteria.' if independent.get('activation') is True else 'Existing qualifying activation criteria are retained; the menstrual relationship remains for review.','automatic_diagnosis':False})
    if bundle['mde']['symptom_met'] or pdd['core_criteria_met'] or independent.get('depression') is True or independent.get('chronic') is True:
        routes.append({'pathway':'MDD_PDD','status':'existing_assessments_retained',
            'reason':'Existing depressive/chronic criteria and exclusions are retained; cycle independence is reported separately and does not establish MDD or PDD.','automatic_diagnosis':False})
    if pme:
        routes.append({'pathway':'premenstrual_exacerbation','status':'pattern_supported_underlying_disorder_requires_review',
            'reason':'Clinically important symptoms persist through the rest of the cycle and worsen premenstrually.','automatic_diagnosis':False})
    elif outside:
        routes.append({'pathway':'underlying_disorder_review','status':'cycle_relation_requires_review',
            'reason':'Symptoms occur outside the menstrual window; persistence alone or separate episodes do not establish PME or a particular disorder.','automatic_diagnosis':False})
    period_unclear=[p['id'] for p in periods if p['independent'] is None]
    confined=[p['id'] for p in periods if p['independent'] is False]
    conflicts=[r['id'] for r in rows if r['conflict']]+[p['id'] for p in periods if p['conflict']]
    status=('not_applicable' if not enabled else 'bipolar_pathway' if activation_qualifies and independent.get('activation') is True
        else 'premenstrual_exacerbation_pattern' if pme else 'underlying_disorder_review' if outside
        else 'episode_cycle_relation_requires_review' if confined or period_unclear
        else 'discrete_cyclical_pattern' if outside_present is False and timing['status']=='supported'
        else 'unresolved')
    if enabled and outside_present is False and not confined and not period_unclear and timing['status']=='supported':
        routes.append({'pathway':'continue_PMDD_assessment','status':'differentiation_compatible',
            'reason':'The reported current symptoms are minimal outside the window; remaining PMDD requirements still need assessment.','automatic_diagnosis':False})
    missing=['Outside-window relation unresolved: '+s for s in unresolved]
    missing.extend('Premenstrual worsening of persistent '+r['label'].lower()+' remains unresolved' for r in persistent if r['value']=='PERSISTENT_UNCLEAR')
    missing.extend('Cycle independence of assessed '+s+' period remains unresolved' for s in period_unclear)
    missing.extend('Review the cycle-confined report against the existing '+s+' assessment; do not discard existing episode evidence' for s in confined)
    return {'schema_version':SCHEMA,'applicable':enabled,'status':status,'outside_window_symptoms':outside_present,
        'persistent_outside_window':persistent_state,'premenstrual_worsening':worsening_state,
        'premenstrual_exacerbation_pattern':pme_state,'symptom_comparisons':rows,'period_relations':periods,'routes':routes if enabled else [],
        'existing_assessments':{'primary':primary,'mde':bundle['mde']['status'],'mania':bundle['mania']['status'],
            'hypomania':bundle['hypomania']['status'],'chronic_frequency':chronic['status'],'chronic_duration':chronic['duration']['status'],
            'pdd_status':pdd['status'],'pdd_core_criteria_met':pdd['core_criteria_met'],'episode_exclusions':episode_exclusions},
        'conflicts':conflicts,'missing_information':missing if enabled else [],'establishes_pmdd':False,
        'establishes_underlying_disorder':False,'requires_clinician_validation':True}
