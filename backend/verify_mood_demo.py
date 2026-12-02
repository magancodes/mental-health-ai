"""Regenerate and verify demo traces via the actual ASGI intake/review endpoints.

Auth, persistence and the external model are isolated; the application router,
normalizer validation, records, packets and review handlers run unchanged.
"""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
from build_feature_demo import base_values, build, explanation
from mood_demo_reviews import apply_actions
from tests.test_live_pathway_api import LivePathwayApiTests

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / 'public/mood-module-testing.html'


def actions_for(scenario):
    if scenario.get("first_review_only"):
        assert not scenario.get("actions") and not scenario.get("after"), "First-open cases must not contain clinician reviews"
        return []
    if scenario.get('actions'):
        return scenario['actions']
    review = (scenario.get('after') or {}).get('review')
    if not review:
        return []
    payload = {k: review[k] for k in ('decision', 'rationale')}
    if review.get('episode_scope'):
        payload.update(episode_scope=review['episode_scope'], source='substance')
        return [dict(endpoint='causality-review', payload=payload)]
    return [dict(endpoint='psychosis-review', payload=payload)]


def add_review_cases(data):
    def clone(source, title, actions, inputs=None, story=None):
        item = deepcopy(next(s for s in data['scenarios'] if s['title'] == source))
        item.update(title=title, actions=actions, expected_primary=None, after=None)
        if inputs:
            item['inputs'].update(deepcopy(inputs))
        if story:
            item['story']=story
        data['scenarios'].append(item)
    for decision in ('NO_BETTER_EXPLANATION', 'BETTER_EXPLANATION', 'UNRESOLVED'):
        clone('MDD · outside mood psychosis', 'MDD review · '+decision,
              [dict(endpoint='psychosis-review',payload=dict(decision=decision))])
    clone('MDD · psychosis timing conflict', 'MDD review · timing corrected',
          [dict(endpoint='psychosis-review',payload=dict(decision='NO_BETTER_EXPLANATION',timing_findings={'P02':'YES'}))])
    for finding in ('MOOD_CONGRUENT','MOOD_INCONGRUENT','UNCLEAR'):
        clone('MDD · depression psychosis', 'MDD review · P04 '+finding,
              [dict(endpoint='psychosis-review',payload=dict(decision='NO_BETTER_EXPLANATION')),
               dict(endpoint='psychosis-congruence',payload=dict(finding=finding))])
    for decision,source in (("PARTIAL","Remission · residual symptoms"),("FULL","Remission · mostly recovered"),("NOT_IN_REMISSION","Remission · most symptoms remain"),("UNRESOLVED","Remission · recovery uncertain")):
        clone(source, "Remission review · "+decision,
              [dict(endpoint='bipolar-remission-review',payload=dict(decision=decision,current_full_episode_absent=decision in {'PARTIAL','FULL'},residual_symptoms_absent=decision=='FULL'))])
    for decision in ('CONFIRM','NOT_SUPPORTED','DEFER'):
        clone('MDD · seasonal trigger', 'Seasonal review · '+decision,
              [dict(endpoint='mdd-context-specifier-review',payload=dict(specifier='seasonal_pattern',decision=decision))])
        clone('MDD · postpartum onset', 'Peripartum review · '+decision,
              [dict(endpoint='mdd-context-specifier-review',payload=dict(specifier='peripartum_onset',decision=decision,
                 onset_phase='POSTPARTUM',onset_interval=6,onset_unit='WEEKS'))])
    def chronic(source,decision):
        return dict(endpoint='causality-review',payload=dict(source=source,episode_scope='chronic_pattern',decision=decision))
    cleared=[chronic(source,'NO_BETTER_EXPLANATION' if source=='psychosis' else 'UNLIKELY') for source in ('substance','medication','medical','psychosis')]
    clone('PDD · pure dysthymic candidate','PDD review · whole-period exclusions cleared',cleared)
    for source in ('medication','medical','substance'):
        screen={'medication':'MED01_DEP','medical':'MEDC01_DEP','substance':'SUB01_DEP'}[source]
        timeline={'medication':'Medication exposure began before the three-year mood pattern and continued throughout it.',
            'medical':'The medical condition began before the chronic mood pattern; records support a linked longitudinal course.',
            'substance':'Sustained substance exposure began before the chronic mood symptoms and continued during the pattern.'}[source]
        action=chronic(source,'LIKELY')
        action['payload']['rationale']=f'Fictional clinician reviewed the full timeline, plausible mechanism and independence evidence for {source}. {timeline} Primary causal attribution was judged likely; secondary-pathway assessment is required.'
        clone('PDD · chronic medication exposure','PDD review · '+source+' causal alternative',[action],
            inputs={'__chronic_exposure':{screen:{'exposure':'YES','timeline':timeline}}},
            story=f'The chronic {source} exposure/condition is recorded in its own patient control and predates the mood pattern. A clinician adjudicates causation after reviewing the full timeline; exposure alone does not establish it.')
    clone('PDD · pure dysthymic candidate','PDD review · competing psychotic explanation',[chronic('psychosis','BETTER_EXPLANATION')])
    clone('PDD · chronic medication exposure','PDD review · cause unresolved',[chronic('medication','UNRESOLVED')])
    supported=dict(decision='SUPPORTED',stressor_description='Ongoing work difficulties',reaction_duration='8 months',chronic_reaction=True,
        onset='met',continuation='met',no_better_explanation=True,not_exacerbation=True,grief_trauma_reviewed=True,clinically_significant_reaction=True)
    for decision in ('SUPPORTED','NOT_SUPPORTED','DEFER'):
        clone('Adjustment · ongoing consequences','Adjustment review · '+decision,[dict(endpoint='adjustment-review',payload={**supported,'decision':decision})])
    clone('Adjustment · chronic review context','Adjustment review · changed cause invalidates determination',[
        dict(endpoint='adjustment-review',payload=supported),chronic('medication','LIKELY')])
    clone('MDD · current single episode','Clinician · MDD sign-off',[dict(endpoint='sign-off',payload=dict(decision='confirm',comment='Fictional clinician reviewed the supplied episode evidence and recorded this determination.',checklist=['episode criteria','safety','exclusions']))])

    for source in ('substance','medication','medical'):
        for decision in ('LIKELY','UNLIKELY','UNRESOLVED'):
            clone('PMDD · '+source+' exposure YES','PMDD review · '+source+' '+decision,
                [dict(endpoint='causality-review',payload=dict(source=source,episode_scope='menstrual_pattern',decision=decision))])
    clone('PMDD · provisional pattern','PMDD review · exclusions cleared',
        [dict(endpoint='causality-review',payload=dict(source=source,episode_scope='menstrual_pattern',decision='UNLIKELY')) for source in ('substance','medication','medical')])


def publication(data):
    from datetime import datetime,timezone
    from mood_demo_option_coverage import inventory
    seen={q['id'] for s in data['scenarios'] for q in s['steps']}
    registered={q['id'] for q in data['catalog']}
    assert not seen-registered, ("Live questions missing from catalog",sorted(seen-registered))
    # These compatibility screen IDs are shadowed by shared DEP/ACT exposure
    # controls in fresh current-route interviews. Never force extra questions
    # into a fixture merely to claim registry coverage.
    fallback_only={'SUB01_PM','MED01_PM','MEDC01_PM'}
    if not data.get('curated'):
        assert registered-seen==fallback_only, ('Unexpected live coverage gap',sorted(registered-seen))
    for q in data['catalog']:
        if q['id'] in fallback_only:q['coverage_note']='Compatibility fallback screen. Fresh intakes capture menstrual exposure in the shared depression/activation exposure turn.'
    data['coverage'].update(scenarios=len(data['scenarios']),demonstrated=len(seen),registered=len(registered),unvisited=sorted(registered-seen),fallback_only=sorted((registered-seen)&fallback_only),
        http_verified=True,answers=sum(len(s['steps']) for s in data['scenarios']),
        resumed_sessions=sum(bool(s.get('resumed')) for s in data['scenarios']),
        clinician_actions=sum(len((s.get('after') or {}).get('trail',[])) for s in data['scenarios']),
        categorical_controls=inventory(data['scenarios']))
    data['generated_at']=datetime.now(timezone.utc).isoformat()
    if data.get('curated'):
        assert 50 <= len(data['scenarios']) <= 100
        data['client_scenarios']=[s['title'] for s in data['scenarios']]
        data['coverage']['selection']='76 first-open clinician intakes; no clinician submissions'
        data['coverage']['first_review_only']=True
        data['coverage']['feature_counts']={tag:sum(tag in s.get('tags',[]) for s in data['scenarios'])
            for tag in sorted({t for s in data['scenarios'] for t in s.get('tags',[])})}
        data['issues']=json.loads((ROOT/'docs/qa/mood-module-curated-issues.json').read_text())
    else:
        from mood_demo_client_cases import CLIENT_SCENARIOS
        data['client_scenarios']=CLIENT_SCENARIOS
        data['default_scenario']='PMDD · provisional pattern'
        data['issues']=json.loads((ROOT/'docs/qa/mood-module-issues.json').read_text())
    data['coverage']['client_scenarios']=len(data['client_scenarios'])
    for scenario in data['scenarios']:
        for question in scenario['steps']:
            question['processing']=explanation(question['id'])
    template=(ROOT/'docs/qa/mood-module-testing.template.html').read_text()
    from mood_demo_data import pack,unpack
    packed=pack(data)
    assert json.dumps(unpack(packed),ensure_ascii=False,default=str)==json.dumps(data,ensure_ascii=False,default=str), 'Fixture dictionary must preserve every captured JSON value'
    output=template.replace('__DEMO_DATA__',json.dumps(packed,ensure_ascii=False,default=str,separators=(",",":")).replace('<','\\u003c'))
    temporary=PAGE.with_suffix('.html.tmp');temporary.write_text(output);temporary.replace(PAGE)
    (ROOT/'docs/qa/mood-module-test-results.json').write_text(json.dumps(dict(version=data['version'],coverage=data['coverage'],
        issues=data['issues'],scenarios=[dict(title=s['title'],primary=s['report']['primary'],questions=len(s['steps']),
        episode=s['report'].get('episode_classification'),pmdd=(s['report'].get('pmdd_assessment') or {}).get('status'),
        after=(s['after'] or {}).get('review',{}).get('decision')) for s in data['scenarios']]),indent=2)+'\n')
    print('VERIFIED',json.dumps({k:v for k,v in data['coverage'].items() if k not in {'categorical_controls','feature_counts'}},default=str),flush=True)


async def replay_case(tester,scenario,version):
    values={**base_values(), 'RC01':'FEWER_THAN_FOUR', **dict.fromkeys(('MEL01','MEL02','MEL03','AT01','AT04','AT05'),'NO'),
        **dict.fromkeys(('CAT01','CAT02','CAT03'),'ABSENT'),'CAT04':'UNCERTAIN',
        **scenario.get('inputs',{}),'__responses':scenario.get('responses',{})}
    # Supply unresolved defaults only for newly reachable conditional questions.
    from karma.mood_mvp_questions import MVP_QUESTIONS,chip_options_for
    for qid,spec in MVP_QUESTIONS.items():
        if qid not in values:
            options=list(chip_options_for(qid))
            values[qid]=next((v for _,v in options if v in ('UNSURE','UNCERTAIN')),options[0][1] if options else 'Not sure')
    actions=actions_for(scenario);trail=[]
    async def review(client,session):
        trail.extend(await apply_actions(client,session,actions))
    result=await tester.run_interview(values,scenario.get('expected_primary'),review=review if actions else None,
        resume_on_form=True if scenario['title'].startswith(('PDD','Adjustment','PMDD','Option')) else False,
        mood_route_version=version, assessment_overrides=scenario.get("assessment_overrides"), first_review_only=scenario.get("first_review_only",False))
    checked=result["reviewed_report"] if actions else result["report"]
    for assertion in scenario.get("checks", []):
        actual=checked
        for key in assertion["path"].split("."): actual=actual[key]
        assert actual==assertion["equals"], (scenario["title"], assertion, actual)
    for q in result['steps']:
        q['processing']=explanation(q['id'])
        assert q['text'] in q['prompt'], (scenario['title'],q['id'])
    if 'source_prefix' in scenario:
        actual=[(q['id'],q['selected']) for q in result['steps'][:len(scenario['source_prefix'])]]
        assert actual==scenario['source_prefix'],(scenario['title'],'Source prefix changed')
    scenario.update(inputs=values,steps=result['steps'],report=result['report'],patient_summary=result['patient_summary'],
        patient_view=result['patient_view'],resumed=result['resumed'],
        after=dict(review=trail[-1]['review'],report=result['reviewed_report'],trail=trail) if trail else None,
        actions=actions,verified_via='production ASGI HTTP endpoints; isolated external services')
    if scenario.get('first_review_only'):
        def non_ai(value):
            if isinstance(value,dict):return {k:non_ai(v) for k,v in value.items() if not k.lower().startswith(('ai_','llm_'))}
            if isinstance(value,list):return [non_ai(v) for v in value]
            return value
        scenario['clinician_snapshot']=non_ai(result['record_cds'])
        scenario['clinician_safety']=deepcopy(result.get('record_safety'))
        scenario.pop('patient_summary',None);scenario.pop('patient_view',None)
        assert not actions and scenario['after'] is None
    if scenario.get('coverage_target'):
        from mood_demo_option_coverage import choices
        target=scenario['coverage_target']
        assert any(c['question_id']==target['question_id'] and c['field']==target['field'] and json.dumps(target['value']) in c['selected'] for c in choices([scenario]).values()), (scenario['title'],'Target choice was not submitted')
    if not scenario['title'].startswith('Option'):
        check_chronic_outcomes(scenario)
    # Preserve endpoint differences as findings, never silently reconcile them.
    projection_keys=('pmdd_assessment','consolidated_formulation','menstrual_exclusions','episode_classification')
    projections={name:{key:result[name].get(key) for key in projection_keys} for name in ('record_cds','packet')}
    differences=[dict(endpoint=name,field=key) for name,projection in projections.items() for key,value in projection.items()
        if value!=result['report'].get(key)]
    if differences:
        scenario['endpoint_discrepancies']=differences
        scenario['endpoint_projections']=projections
    print(scenario['title']+': '+result['report']['primary']+f" ({result['questions']} questions)",flush=True)
    return scenario


def replay_worker(scenario,version):
    # Each process owns its application state and patched external services.
    return asyncio.run(replay_case(LivePathwayApiTests(),scenario,version))


async def verify(*, extend=False, option_coverage=True):
    import re,hashlib
    from mood_demo_option_coverage import variants
    if extend:
        from mood_demo_data import read_page
        data=read_page(PAGE)
        from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE
        assert data['version']==CURRENT_MOOD_ROUTE, 'Refresh seed scenarios before extending an older route'
    else:
        from mood_demo_curated_cases import curated_data
        data=curated_data()
    if data.get('curated'): option_coverage=False
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing
    executor=ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context("spawn"))
    # Interrupted verification can resume completed cases only under identical
    # production code, test adapter, inputs, route and assessment date.
    from karma.chronic_duration import reference_date
    source_files=sorted((ROOT/'backend/karma').glob('*.py'))+[ROOT/'backend/tests/test_live_pathway_api.py',
        *[ROOT/'backend'/name for name in ('verify_mood_demo.py','build_feature_demo.py','mood_demo_curated_cases.py',
            'mood_demo_chronic_cases.py','mood_demo_menstrual_cases.py','mood_demo_reviews.py')]]
    fingerprint=hashlib.sha256(b''.join(p.read_bytes() for p in source_files)+reference_date().encode()).hexdigest()
    cache_path=Path('/private/tmp/mood-demo-http-checkpoints')/fingerprint
    cache_path.mkdir(parents=True,exist_ok=True)
    async def cached(s):
        token=hashlib.sha256(json.dumps(dict(title=s['title'],inputs=s['inputs'],responses=s.get('responses'),actions=actions_for(s),checks=s.get('checks'),overrides=s.get('assessment_overrides'),version=data['version']),sort_keys=True,default=str).encode()).hexdigest()
        saved=cache_path/(token+'.json')
        if saved.exists():
            print('Cached verified: '+s['title'],flush=True)
            return json.loads(saved.read_text())
        result=await asyncio.get_running_loop().run_in_executor(executor,replay_worker,s,data['version'])
        temp=saved.with_suffix('.tmp');temp.write_text(json.dumps(result,default=str));temp.replace(saved)
        return result
    async def batch(cases):
        results=[]
        for index in range(0,len(cases),8):
            results.extend(await asyncio.gather(*(cached(s) for s in cases[index:index+8])))
        return results
    try:
        if not extend:
            data['scenarios']=await batch(data['scenarios'])
        if option_coverage:
            attempted=set()
            for sweep in range(4):
                additions=list(variants(data['scenarios'],attempted))
                if not additions:break
                print(f'Categorical coverage sweep {sweep+1}: {len(additions)} additional cases',flush=True)
                data['scenarios'].extend(await batch(additions))
    finally:
        executor.shutdown(wait=True,cancel_futures=True)
    publication(data)
    return data


def check_chronic_outcomes(s):
    r=s['report']; title=s['title']; ids={q['id'] for q in s['steps']}
    assert not (r.get('adjustment_assessment') or {}).get('conflicts'),(title,'Unexpected conflict in the synthetic stressor timeline')
    if title.startswith('PMDD · ') and ' exposure ' in title:
        source,expected=title.removeprefix('PMDD · ').split(' exposure ')
        assert r['menstrual_exclusions']['details'][source]['exposure']==expected,(title,'Menstrual exposure must be captured through the live shared control')
    if title.startswith('PMDD review · ') and any(source+' ' in title for source in ('substance','medication','medical')):
        source=title.removeprefix('PMDD review · ').split()[0]
        assert r['menstrual_exclusions']['details'][source]['exposure']=='YES',(title,'Review must match a recorded positive menstrual exposure')
    if title.startswith('PDD review · ') and title.endswith(' causal alternative'):
        source=title.removeprefix('PDD review · ').removesuffix(' causal alternative')
        row=s['after']['report']['chronic_exclusions']['details'][source]
        assert row['exposure']=='YES' and row['state']=='not_met',(title,'Causal review must match the recorded exposure domain')
    if title=='PDD · pure dysthymic candidate':
        assert r['pdd_assessment']['core_criteria_met'] and r['pdd_assessment']['status']=='candidate_requires_clinician_review'
        assert not r['criteria']['major_depressive_episode']['symptom_met']
    if title in {'PDD · adult below duration','PDD · age unknown','PDD · vague duration'}:
        assert 'PDD03' not in ids and 'PDD04' not in ids
    if title=='PDD · adolescent duration boundary':
        assert r['chronic_mood']['duration']['required_years']==1
        assert 'irritability' in next(q['answer_form']['fields'][1]['label'] for q in s['steps'] if q['id']=='D03')
    if title=='PDD · longest gap over two months':
        assert r['chronic_mood']['persistence']['status']=='not_met'
    if title=='PDD · typed twelve-week interval':
        assert r['chronic_mood']['course_assessment']['status']=='supported'
    if title=='PDD review · whole-period exclusions cleared':
        assert s['after']['report']['chronic_exclusions']['status']=='met'
        assert not s['after']['report']['pdd_assessment']['diagnosis_confirmed']
    if title=='Adjustment review · SUPPORTED':
        assert s['after']['report']['adjustment_assessment']['route_ready']
        from datetime import date
        from karma.adjustment import _months
        from karma.chronic_duration import reference_date
        onset=date.fromisoformat(s['inputs']['__stressor']['ST02']['symptom_start'])
        assert abs((onset-_months(date.fromisoformat(reference_date()),-8)).days)<=3
    if title=='Adjustment review · changed cause invalidates determination':
        a=s['after']['report']['adjustment_assessment']
        assert a['review']['stale'] and not a['route_ready']


if __name__=='__main__':
    import sys
    asyncio.run(verify(extend='--extend' in sys.argv,option_coverage='--no-options' not in sys.argv))
