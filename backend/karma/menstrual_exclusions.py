"""Shared exposure facts and causal findings scoped to the menstrual presentation."""
import re
from .causality import SOURCES, evidence_hash, evaluate_exclusions, effective_reviews
from .menstrual_symptoms import active as symptom_active, context_hash as window_hash

SCOPE='menstrual_pattern'
SCHEMA='menstrual_exclusions_v1'
SCREEN_SOURCES={v[0]:key for key,v in SOURCES.items()}
DETAIL_IDS={'substance':'SUB05','medication':'MED05','medical':'MEDC06'}
PM_KEYS=('menstrual_exposure','menstrual_exposure_context_hash')


def active(answers,version):
    from .mood_mvp_questions import PMDD_EXCLUSIONS_ROUTES
    return version in PMDD_EXCLUSIONS_ROUTES and symptom_active(answers,version)


def _p(answers,qid):
    p=answers.get(qid)
    return p if isinstance(p,dict) else {}


def known_records(answers,source):
    """Reuse names/dates verbatim, never transfer another period's causal conclusion."""
    base=DETAIL_IDS[source]
    result=[]
    for qid in (base,base+'_ACT',base+'_DEP'):
        p=_p(answers,qid)
        value=p.get('value')
        if isinstance(value,str) and value.strip() and value.upper() not in {'UNSURE','UNKNOWN','NOT SURE','NONE'}:
            result.append({'question_id':qid,'value':value,'evidence':str(p.get('evidence') or value)[:400]})
    from .chronic_features import context_hash
    for qid in (SOURCES[source][0]+'_DEP',):
        p=_p(answers,qid)
        if p.get('chronic_exposure_context_hash')==context_hash(answers):
            item=(p.get('chronic_exposure') or {}).get('timeline') or {}
            value=item.get('value')
            if isinstance(value,str) and value.strip() and value.upper() not in {'NONE','UNSURE','NOT SURE'}:
                result.append({'question_id':qid,'value':value,'evidence':item.get('evidence') or value,'basis':'chronic_timeline'})
    # Same exact record need not be offered twice; the original sources remain stored.
    return list({r['value']:r for r in result}.values())


def context_hash(answers,base):
    source=next((source for prefix,source in (('MEDC','medical'),('MED','medication'),('SUB','substance')) if base.startswith(prefix)),None)
    if source is None:
        raise ValueError('Unsupported menstrual causal question: '+str(base))
    parents={'window':{'value':window_hash(answers)}}
    if base not in SCREEN_SOURCES:
        parents['screen']={'value':screen_sources(answers,source)}
    if base==DETAIL_IDS[source]:
        parents['known']={'value':known_records(answers,source)}
    for dependent,parent in {'SUB06':'SUB04','MED06':'MED03','MEDC04':'MEDC10','MEDC08':'MEDC11'}.items():
        if base==dependent:
            parents[parent]=_p(answers,parent+'_PM')
    return evidence_hash(parents)


def screen_sources(answers,source):
    base=SOURCES[source][0]
    result=[]
    for qid in (base+'_PM',base+'_ACT',base+'_DEP'):
        p=_p(answers,qid)
        item=(p.get('menstrual_exposure') or {}).get('exposure')
        if isinstance(item,dict) and p.get('menstrual_exposure_context_hash')==context_hash(answers,base):
            result.append({**item,'question_id':qid})
    return result


def screen_value(answers,source):
    known={s['value'] for s in screen_sources(answers,source) if s.get('value') in {'YES','NO'}}
    return next(iter(known)) if len(known)==1 else 'UNSURE' if screen_sources(answers,source) else None


def _opts():
    return [{'value':value,'label':label} for label,value in [('Yes','YES'),('No','NO'),('Not sure','UNSURE')]]


def exposure_form(qid,answers,version,base_form=None):
    if not active(answers,version):
        return base_form
    base=qid.rsplit('_',1)[0]
    if base not in SCREEN_SOURCES:
        return base_form
    source=SCREEN_SOURCES[base]
    if not qid.endswith('_PM') and screen_sources(answers,source):
        return base_form
    if not qid.endswith(('_PM','_ACT','_DEP')):
        return base_form
    previous=_p(answers,qid)
    preserve=bool(previous.get('value') not in (None,'','unknown')) and not qid.endswith('_PM')
    if preserve:
        base_form=None
    elif not base_form and not qid.endswith('_PM'):
        from .mood_mvp_questions import get_question_spec
        spec=get_question_spec(qid)
        base_form={'kind':'exposure','question_id':qid,'question':spec.text,'fields':[{'id':'episode','label':'Particular assessed period — '+source+' exposure or condition','options':_opts()}]}
    field={'id':'menstrual_exposure','scope':'menstrual_exposure','key':'exposure',
        'label':'Menstrual presentation — '+{'substance':'alcohol or other substance exposure','medication':'medication use or changes (including hormonal medicines)','medical':'medical, endocrine or menopause-transition condition'}[source],
        'options':_opts()}
    question='During the menstrual symptom pattern we discussed, was there '+field['label'].split(' — ')[1]+'? Exposure or overlap alone does not establish causation.'
    return {'kind':'shared_exposure','question_id':qid,'source':source,'base_id':base,'base_form':base_form,
        'preserve_primary':preserve,'primary_value':previous.get('value') if preserve else None,'primary_evidence':previous.get('evidence','') if preserve else '',
        'question':base_form['question']+' Separately, '+question[0].lower()+question[1:] if base_form else question,
        'fields':[*base_form['fields'],field] if base_form else [field], 'context_hash':context_hash(answers,base)}


def details_form(qid,answers,version):
    if not qid.endswith('_PM') or not active(answers,version):
        return None
    base=qid[:-3]
    source=next((s for s,q in DETAIL_IDS.items() if q==base),None)
    if not source:
        return None
    records=known_records(answers,source)
    if not records:
        return None
    fields=[{'id':'known_'+str(i),'scope':'menstrual_exposure','key':'known_'+str(i),
        'label':'Recorded '+source+' details '+str(i+1)+' — overlap with the menstrual symptom pattern',
        'reference':r,'options':[{'label':label,'value':v} for label,v in (
            ('This recorded exposure/condition overlapped the menstrual pattern','APPLIES'),
            ('This recorded exposure/condition did not overlap that pattern','DOES_NOT_APPLY'),
            ('Not sure whether it overlapped','UNSURE'))]} for i,r in enumerate(records)]
    fields.append({'id':'additional_details','scope':'menstrual_exposure','key':'additional_details','type':'text',
        'label':'Additional or corrected exposure/condition details for the menstrual pattern','placeholder':'New details only, None, or Not sure'})
    return {'kind':'menstrual_exposure_details','question_id':qid,'base_id':base,'source':source,'fields':fields,
        'context_evidence':records,'context_hash':context_hash(answers,base),
        'question':'These exposure details and dates were already recorded. Which overlapped the menstrual symptom pattern? Add only missing or corrected details; this does not assign causation.'}


def validate_findings(form,findings,reply,*,selected=False):
    findings=findings if isinstance(findings,dict) else {}
    result={}
    fields=[f for f in form['fields'] if f.get('scope')=='menstrual_exposure']
    for field in fields:
        item=findings.get(field['key']);item=item if isinstance(item,dict) else {}
        value,quote=item.get('value'),item.get('evidence')
        valid=isinstance(value,str) and isinstance(quote,str) and bool(quote.strip()) and quote in reply
        if field.get('type')!='text':
            valid=valid and value in {o['value'] for o in field['options']}
        else:
            valid=valid and value in quote
        if valid and not selected and value!='UNSURE':
            scoped=bool(re.search(r'menstrual|before.*period',quote,re.I))
            if field['key']=='exposure' and not form.get('base_form') and quote.strip().lower().strip(' .!?') in {'yes','no'}:
                scoped=value==('YES' if quote.strip().lower().strip(' .!?')=='yes' else 'NO')
            if field.get('reference'):
                scoped=scoped and (field['reference']['question_id'] in quote or bool(re.search(r'all (?:the )?recorded',quote,re.I)))
            valid=scoped
        result[field['key']]={'value':value if valid else 'UNSURE','evidence':quote if valid else ''}
    return result


def parse_selection(form,reply):
    lines=reply.strip().splitlines()
    if len(lines)!=len(form['fields']):return None
    findings={};base_lines=[]
    for field,line in zip(form['fields'],lines):
        if field.get('scope')!='menstrual_exposure':
            base_lines.append(line);continue
        prefix=field['label']+': '
        if field.get('type')=='text':
            if not line.startswith(prefix) or not line[len(prefix):].strip():return None
            value=line[len(prefix):].strip()
        else:
            option=next((o for o in field['options'] if line==prefix+o['label']),None)
            if not option:return None
            value=option['value']
        findings[field['key']]={'value':value,'evidence':line}
    if form.get('base_form'):
        from .chronic_features import parse_form_reply
        result=parse_form_reply(form['base_form'],'\n'.join(base_lines))
        if result is None:return None
    else:
        result={'question_id':form['question_id'],'normalized':form.get('primary_value') or findings.get('exposure',{}).get('value') or reply,
            'evidence':form.get('primary_evidence') or reply}
    result['menstrual_exposure']=validate_findings(form,findings,reply,selected=True)
    return result


def field_schema(form):
    fields=[f for f in form['fields'] if f.get('scope')=='menstrual_exposure']
    return {'type':'object','additionalProperties':False,'required':[f['key'] for f in fields],
        'properties':{f['key']:{'type':'object','additionalProperties':False,'required':['value','evidence'],
            'properties':{'value':{'type':'string',**({'enum':[o['value'] for o in f['options']]} if f.get('type')!='text' else {})},'evidence':{'type':'string'}}} for f in fields}}


def question_route(answers,version):
    if not active(answers,version):return []
    from .mood_mvp_questions import scoped_rule_out_route
    virtual=dict(answers)
    for source,(base,_,_) in SOURCES.items():
        value=screen_value(answers,source)
        if value is not None:virtual[base+'_PM']={'value':value}
    route=scoped_rule_out_route(virtual,SCOPE,mood_route_version=version)
    return [q for q in route if not (q[:-3] in SCREEN_SOURCES and screen_sources(answers,SCREEN_SOURCES[q[:-3]]))]


def review_hash(answers):
    from .mood_mvp_questions import SCOPED_RULE_OUT_QUESTIONS
    rows={q:p for q,p in answers.items() if q in SCOPED_RULE_OUT_QUESTIONS and q.endswith('_PM')}
    shared={q:{k:p[k] for k in PM_KEYS if k in p} for q,p in answers.items() if isinstance(p,dict) and p.get('menstrual_exposure') and not q.endswith('_PM')}
    known={s:known_records(answers,s) for s in SOURCES}
    clinical={qid:{k:v for k,v in p.items() if k.startswith(('menstrual_symptom','menstrual_impact','menstrual_comparison'))} for qid,p in answers.items() if isinstance(p,dict) and any(k.startswith(('menstrual_symptom','menstrual_impact','menstrual_comparison')) for k in p)}
    return evidence_hash({'pattern':{'value':window_hash(answers)},'answers':{'value':evidence_hash(rows)},
        'shared':{'value':shared},'known_records':{'value':known},'clinical_context':{'value':clinical}})


def assess_exclusions(answers,version,reviews=None):
    enabled=active(answers,version)
    from .mood_mvp_questions import SCOPED_RULE_OUT_QUESTIONS
    features={'_causal_episode_scope':SCOPE,'_causal_timeline':True}
    evidence=[];stale_sources=set()
    for qid,spec in SCOPED_RULE_OUT_QUESTIONS.items():
        if not qid.endswith('_PM'):continue
        base=spec.metadata['base_question_id'];p=_p(answers,qid)
        if base in SCREEN_SOURCES:
            value=screen_value(answers,SCREEN_SOURCES[base]) if enabled else None
            if value is not None:features[spec.feature.split('__',1)[1]]=value
            for source in screen_sources(answers,SCREEN_SOURCES[base]) if enabled else ():
                evidence.append({**source,'base_question_id':base})
        elif enabled and p:
            fresh=p.get('menstrual_exposure_context_hash')==context_hash(answers,base)
            source='medical' if base.startswith('MEDC') else 'medication' if base.startswith('MED') else 'substance'
            evidence.append({'question_id':qid,'base_question_id':base,'value':p.get('value'),'evidence':p.get('evidence',''),'stale':not fresh,
                'reused_records':p.get('menstrual_reused_records',[]),'menstrual_exposure':p.get('menstrual_exposure')})
            if fresh:features[spec.feature.split('__',1)[1]]=p.get('value')
            else:stale_sources.add(source)
    result=evaluate_exclusions(features,effective_reviews(answers,reviews).get(SCOPE),scope=SCOPE)
    for source,detail in result['details'].items():
        detail['evidence']=[r for r in evidence if r['base_question_id'].startswith({'substance':'SUB','medication':'MED','medical':'MEDC'}[source]) and not (source=='medication' and r['base_question_id'].startswith('MEDC'))]
        if enabled and source in stale_sources and not (detail.get('review') or {}).get('valid'):
            detail.update(state='unresolved',reason='Menstrual evidence changed; retained findings require clarification or clinician re-review.')
            detail['missing_information'].append(source.capitalize()+': menstrual relationship evidence is stale; review the retained answers.')
    blocked=any(d['state']=='likely_causal' for d in result['details'].values())
    unresolved=[s for s,d in result['details'].items() if d['state']=='unresolved']
    result.update(applicable=enabled,schema_version=SCHEMA,evidence_hash=review_hash(answers),scope=SCOPE,evidence_scope=SCOPE,
        status='not_assessed' if not enabled else 'likely_causal' if blocked else 'unresolved' if unresolved else 'cleared',
        causal_state='not_assessed' if not enabled else 'not_met' if blocked else 'unresolved' if unresolved else 'met',
        cleared=enabled and not blocked and not unresolved,blocks_primary_mood_diagnosis=enabled and blocked,
        blocks_primary_pmdd=enabled and blocked,unresolved=unresolved,unsure=enabled and bool(unresolved),
        missing_information=list(dict.fromkeys(item for d in result['details'].values() for item in d['missing_information'])) if enabled else [],
        evidence=evidence,requires_clinician_validation=True)
    return result
