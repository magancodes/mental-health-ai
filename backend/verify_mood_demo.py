"""Regenerate and verify demo traces via the actual ASGI intake/review endpoints.

Auth, persistence and the external model are isolated; the application router,
normalizer validation, records, packets and review handlers run unchanged.
"""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
from build_feature_demo import base_values, build, explanation
from mood_demo_reviews import apply_actions, clinician_snapshot
from tests.test_live_pathway_api import LivePathwayApiTests

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / 'public/mood-module-testing.html'


def actions_for(scenario):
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
    menstrual_clear=[dict(endpoint='causality-review',payload=dict(source=source,episode_scope='menstrual_pattern',decision='UNLIKELY')) for source in ('substance','medication','medical')]
    prospective=dict(decision='SUPPORTED',confirmed_symptomatic_cycles=2,daily_ratings_reviewed=True,
        daily_ratings_show_cyclical_pattern=True,ratings_record_reference='Fictional daily diary covering two symptomatic cycles; records reviewed across the full cycles.')
    for name, finding in (
        ('two cycles supported',prospective),
        ('records insufficient',{**prospective,'decision':'INSUFFICIENT_EVIDENCE','confirmed_symptomatic_cycles':1}),
        ('records contradict pattern',{**prospective,'decision':'NOT_SUPPORTED','daily_ratings_show_cyclical_pattern':False}),
    ):
        clone('PMDD · two tracked cycles pending record review','PMDD review · '+name,
              [*menstrual_clear,dict(endpoint='pmdd-prospective-review',payload=finding)])
    clone('PMDD · provisional pattern','PMDD review · records completed after intake',
          [*menstrual_clear,dict(endpoint='pmdd-prospective-review',payload={**prospective,'tracking_history_reconciled':True,
              'rationale':'Fictional daily records were completed after the intake and now support two symptomatic cycles. The original zero-cycle answer remains recorded.'})])
    clone('PMDD · MDD INDEPENDENT','PMDD review · supported alongside MDD',
          [*menstrual_clear,dict(endpoint='pmdd-prospective-review',payload=prospective)],inputs={'PM08':2,'PM09':'YES'})
    for decision, title in (('UNRESOLVED', 'psychosis unresolved'), ('BETTER_EXPLANATION', 'better psychotic explanation')):
        clone('Outside-mood psychosis review', 'BP II review · '+title,
              [dict(endpoint='psychosis-review', payload=dict(decision=decision))])
    for decision in ('NO_BETTER_EXPLANATION', 'BETTER_EXPLANATION', 'UNRESOLVED'):
        clone('MDD · outside mood psychosis', 'MDD review · '+decision,
              [dict(endpoint='psychosis-review',payload=dict(decision=decision))])
    clone('MDD · psychosis timing conflict', 'MDD review · timing corrected',
          [dict(endpoint='psychosis-review',payload=dict(decision='NO_BETTER_EXPLANATION',timing_findings={'P02':'YES'}))])
    def chronic(source,decision):
        return dict(endpoint='causality-review',payload=dict(source=source,episode_scope='chronic_pattern',decision=decision))
    cleared=[chronic(source,'NO_BETTER_EXPLANATION' if source=='psychosis' else 'UNLIKELY') for source in ('substance','medication','medical','psychosis')]
    clone('PDD · core symptoms and impact','PDD review · whole-period exclusions cleared',cleared)
    for source, title in (
        ('PDD · persistent full MDE', 'PDD review · persistent MDE exclusions cleared'),
        ('PDD · intermittent MDE current', 'PDD review · intermittent current exclusions cleared'),
        ('PDD · intermittent MDE without current', 'PDD review · intermittent without current exclusions cleared'),
        ('PDD · course uncertain', 'PDD review · uncertain course exclusions cleared'),
    ):
        clone(source, title, cleared)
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
    clone('PDD · core symptoms and impact','PDD review · competing psychotic explanation',[chronic('psychosis','BETTER_EXPLANATION')])
    clone('PDD · chronic medication exposure','PDD review · cause unresolved',[chronic('medication','UNRESOLVED')])
    supported=dict(decision='SUPPORTED',stressor_description='Ongoing work difficulties',reaction_duration='8 months',chronic_reaction=True,
        onset='met',continuation='met',no_better_explanation=True,not_exacerbation=True,grief_trauma_reviewed=True,clinically_significant_reaction=True)
    for decision in ('SUPPORTED','NOT_SUPPORTED','DEFER'):
        clone('Adjustment · ongoing consequences','Adjustment review · '+decision,[dict(endpoint='adjustment-review',payload={**supported,'decision':decision})])
    clone('Adjustment · chronic review context','Adjustment review · changed cause invalidates determination',[
        dict(endpoint='adjustment-review',payload=supported),chronic('medication','LIKELY')])
    clone('MDD · current depressive episode','Clinician · MDD sign-off',[dict(endpoint='sign-off',payload=dict(decision='confirm',comment='Fictional clinician reviewed the supplied episode evidence and recorded this determination.',checklist=['episode criteria','safety','exclusions']))])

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
    fallback_only &= registered-seen
    unvisited = registered-seen
    for q in data['catalog']:
        if q['id'] in fallback_only:q['coverage_note']='Compatibility fallback screen. Fresh intakes capture menstrual exposure in the shared depression/activation exposure turn.'
    data['coverage'].update(scenarios=len(data['scenarios']),demonstrated=len(seen),registered=len(registered),unvisited=sorted(unvisited),fallback_only=sorted(fallback_only),
        http_verified=True,answers=sum(len(s['steps']) for s in data['scenarios']),
        resumed_sessions=sum(bool(s.get('resumed')) for s in data['scenarios']),
        clinician_actions=sum(len((s.get('after') or {}).get('trail',[])) for s in data['scenarios']),
        categorical_controls=inventory(data['scenarios']))
    data['generated_at']=datetime.now(timezone.utc).isoformat()
    from karma.chronic_duration import reference_date
    data['assessment_date'] = reference_date()
    from mood_demo_client_cases import CLIENT_GROUPS, CLIENT_SCENARIOS
    assert len(CLIENT_SCENARIOS)==len(set(CLIENT_SCENARIOS))
    assert set(CLIENT_SCENARIOS)<={s['title'] for s in data['scenarios']}, 'Unverified client scenario'
    data['client_scenarios']=CLIENT_SCENARIOS
    data['default_scenario']='PMDD · provisional pattern'
    data['scenario_groups']={title: group for group, titles in CLIENT_GROUPS.items() for title in titles}
    data['coverage']['client_scenarios']=len(CLIENT_SCENARIOS)
    data['issues']=json.loads((ROOT/'docs/qa/mood-module-issues.json').read_text())
    baseline = json.loads((ROOT/'docs/qa/mood-module-primary-baseline.json').read_text())
    data['coverage']['baseline_route'] = baseline['route']
    (data['coverage']['baseline_cases_matched'], data['coverage']['intentional_pdd_changes'],
     data['coverage']['intentional_bipolar_changes'], data['coverage']['intentional_mdd_changes'],
     data['coverage']['intentional_pdd_provisional_changes']) = check_baseline(data, baseline)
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
    print('VERIFIED', {key: value for key, value in data['coverage'].items() if key != 'categorical_controls'}, flush=True)


def check_baseline(data, baseline):
    by_title = {scenario['title']: scenario for scenario in data['scenarios']}
    changes = []
    bipolar_changes = []
    mdd_changes = []
    pdd_provisional_changes = []
    def retained_mdd(report):
        assert report['primary'] == 'MDD' and report['criteria']['major_depressive_episode']['symptom_met']
        assert not report['criteria']['manic_episode']['met'] and not report['criteria']['hypomanic_episode']['met']
        assert not report['criteria']['major_depressive_episode']['exclusions']['blocks_primary_mood_diagnosis']
        assert not report['psychosis_timing']['blocks_mdd']
        assert report['missing_information'], 'Retained provisional MDD must expose its unresolved findings'
    for title, expected in baseline['scenarios'].items():
        scenario = by_title[title]
        report = scenario['report']
        if title == 'Outside-mood psychosis review':
            assert expected['primary'] == 'Psychosis review' and report['primary'] == 'Bipolar II', title
            assert report['psychosis_timing']['requires_clinician_review'] and not report['psychosis_timing']['blocks_bipolar_ii'], title
            assert report['psychosis_timing']['differential'], title
            bipolar_changes.append(title)
        else:
            if report['primary'] != expected['primary'] and expected['primary'] in {'Complete bipolar assessment', 'Causality hold', 'Psychosis review'}:
                retained_mdd(report)
                mdd_changes.append(title)
            else:
                assert report['primary'] == expected['primary'], (title, expected['primary'], report['primary'])
        if 'reviewed_primary' in expected:
            after = scenario['after']['report']
            if title == 'PDD review · whole-period exclusions cleared':
                assert expected['reviewed_primary'] == 'Criteria not established' and after['primary'] == 'PDD', title
                assert all(row['state']=='met' for row in after['pdd_assessment']['criteria']), title
                assert after['pdd_assessment']['status']=='provisional_diagnosis' and not after['pdd_assessment']['diagnosis_confirmed'], title
                pdd_provisional_changes.append(title)
            elif expected['reviewed_primary'] == 'Psychosis review' and after['primary'] == 'MDD':
                retained_mdd(after)
                assert after['psychosis_timing']['requires_clinician_review'], title
                mdd_changes.append(title + ' (reviewed)')
            else:
                assert after['primary'] == expected['reviewed_primary'], title
        if 'pmdd_status' in expected:
            assert report['pmdd_assessment']['status'] == expected['pmdd_status'], title
        if 'pdd_status' in expected and report['pdd_assessment']['status'] != expected['pdd_status']:
            assert expected['pdd_status'] == 'insufficient_information', (title, expected['pdd_status'])
            assert report['pdd_assessment']['status'] == 'candidate_requires_clinician_review', title
            assert report['pdd_assessment']['core_criteria_met'] and not report['pdd_assessment']['diagnosis_confirmed'], title
            changes.append(title)
    return len(baseline['scenarios']), changes, bipolar_changes, mdd_changes, pdd_provisional_changes


async def replay_case(tester,scenario,version):
    values={**base_values(),**scenario.get('inputs',{}),'__responses':scenario.get('responses',{})}
    if values.get('B01') == 'NO' and 'B31' not in scenario.get('inputs', {}):
        values['B31'] = 'NO'
    # Supply unresolved defaults only for newly reachable conditional questions.
    from karma.mood_mvp_questions import MVP_QUESTIONS,chip_options_for
    for qid,spec in MVP_QUESTIONS.items():
        if qid not in values:
            options=list(chip_options_for(qid))
            values[qid]=next((v for _,v in options if v in ('UNSURE','UNCERTAIN')),options[0][1] if options else 'Not sure')
    actions=actions_for(scenario);trail=[]
    async def review(client,session):
        trail.extend(await apply_actions(client,session,actions))
    resume_on_form=scenario['title'].startswith(('PDD','Adjustment','PMDD','Option'))
    result=await tester.run_interview(values,scenario.get('expected_primary'),review=review if actions else None,
        resume_on_form=resume_on_form,
        mood_route_version=version)
    for q in result['steps']:
        q['processing']=explanation(q['id'])
        assert q['text'] in q['prompt'], (scenario['title'],q['id'])
    if 'source_prefix' in scenario:
        actual=[(q['id'],q['selected']) for q in result['steps'][:len(scenario['source_prefix'])]]
        assert actual==scenario['source_prefix'],(scenario['title'],'Source prefix changed')
    scenario.update(inputs=values,steps=result['steps'],report=result['report'],patient_summary=result['patient_summary'],
        patient_view=result['patient_view'],resumed=result['resumed'],
        final_response=result['final_response'], intake={'age':None,'resume_on_form':resume_on_form},
        clinician_view=clinician_snapshot(result['record_cds'], result['packet']),
        after=dict(review=trail[-1]['review'],report=result['reviewed_report'],trail=trail) if trail else None,
        actions=actions,verified_via='production ASGI HTTP endpoints; isolated external services')
    if scenario.get('coverage_target'):
        from mood_demo_option_coverage import choices
        target=scenario['coverage_target']
        assert any(c['question_id']==target['question_id'] and c['field']==target['field'] and json.dumps(target['value']) in c['selected'] for c in choices([scenario]).values()), (scenario['title'],'Target choice was not submitted')
    if not scenario['title'].startswith('Option'):
        check_chronic_outcomes(scenario)
    # Preserve endpoint differences as findings, never silently reconcile them.
    projection_keys=('pmdd_assessment','consolidated_formulation','menstrual_exclusions','episode_classification','pdd_assessment','chronic_mood','episode_diagnosis')
    projections={name:{key:result[name].get(key) for key in projection_keys} for name in ('record_cds','packet')}
    differences=[dict(endpoint=name,field=key) for name,projection in projections.items() for key,value in projection.items()
        if value!=result['report'].get(key)]
    assert not differences, (scenario['title'], differences)
    scenario['endpoint_projections']=projections
    assert result['packet']['provisional_diagnosis']['primary'] == result['report']['primary']
    assert result['record_cds']['diagnosis_label'] == result['packet']['diagnosis_label'] == result['report']['diagnosis_label']
    print(scenario['title']+': '+result['report']['primary']+f" ({result['questions']} questions)",flush=True)
    return scenario


def replay_worker(scenario,version):
    # Each process owns its application state and patched external services.
    return asyncio.run(replay_case(LivePathwayApiTests(),scenario,version))


async def verify(*, extend=False, option_coverage=False):
    import hashlib
    from mood_demo_option_coverage import variants
    if extend:
        from mood_demo_data import read_page
        data=read_page(PAGE)
        from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE
        assert data['version']==CURRENT_MOOD_ROUTE, 'Refresh seed scenarios before extending an older route'
    else:
        from mood_demo_client_cases import CLIENT_SCENARIOS
        data=build(publish_seed=False);add_review_cases(data)
        by_title = {scenario['title']: scenario for scenario in data['scenarios']}
        qa = ('PDD review · medication causal alternative', 'PDD review · competing psychotic explanation',
              'PDD review · substance causal alternative', 'PDD review · medical causal alternative',
              'Adjustment review · SUPPORTED', 'Adjustment review · changed cause invalidates determination',
              'MDD review · BETTER_EXPLANATION', 'MDD review · timing corrected',
              'PMDD review · exclusions cleared', 'PMDD · safety interrupts',
              'Safety · ability to stay safe UNCERTAIN')
        data['scenarios'] = [by_title[title] for title in (*CLIENT_SCENARIOS, *qa)]
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing
    executor=ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context("spawn"))
    # Interrupted verification can resume completed cases only under identical
    # production code, test adapter, inputs, route and assessment date.
    from karma.chronic_duration import reference_date
    source_files=(sorted((ROOT/'backend/karma').glob('*.py'))
                  + sorted((ROOT/'backend').glob('*demo*.py'))
                  + [ROOT/'backend/build_feature_demo.py', ROOT/'backend/tests/test_live_pathway_api.py'])
    fingerprint=hashlib.sha256(b''.join(p.read_bytes() for p in source_files)+reference_date().encode()).hexdigest()
    cache_path=Path('/private/tmp/mood-demo-http-checkpoints')/fingerprint
    cache_path.mkdir(parents=True,exist_ok=True)
    async def cached(s):
        token=hashlib.sha256(json.dumps(dict(title=s['title'],inputs=s['inputs'],responses=s.get('responses'),actions=actions_for(s),version=data['version']),sort_keys=True,default=str).encode()).hexdigest()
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
    prospective_expected={
        'PMDD review · two cycles supported':'provisional_diagnosis',
        'PMDD review · records completed after intake':'provisional_diagnosis',
        'PMDD review · supported alongside MDD':'provisional_diagnosis',
        'PMDD review · records insufficient':'provisional_pattern_pending_confirmation',
        'PMDD review · records contradict pattern':'prospective_pattern_requires_review',
    }
    if title in prospective_expected:
        after=s['after']['report'];p=after['pmdd_assessment']
        assert p['status']==prospective_expected[title], title
        if p['diagnosis_established']:
            assert p['prospective_support']['prospectively_confirmed'] and p['prospective_support']['confirmed_symptomatic_cycles']>=2, title
            assert not p['diagnosis_confirmed'], title
            assert after['primary']==('MDD' if title.endswith('alongside MDD') else 'PMDD'), title
        else:
            assert after['primary']!='PMDD', title
        if title.endswith('after intake'):
            assert 'PM09' not in ids and p['prospective_support']['patient_reported_cycle_count']==0, title
    if title in {'MDD · recurrent', 'MDD · uncertain separation', 'MDD · unresolved contributors'}:
        assert r['primary'] == 'MDD', title
        expected = 'recurrent' if title == 'MDD · recurrent' else 'not_yet_determined' if title == 'MDD · uncertain separation' else 'single_episode'
        assert r['course'] == expected and 'E04' in ids, title
    if title == 'MDD review · BETTER_EXPLANATION':
        after = s['after']['report']
        assert after['primary'] == 'MDD' and after['psychosis_timing']['requires_clinician_review'], title
        assert after['psychosis_timing']['competing_explanation_status'] == 'better_explanation' and not after['psychosis_timing']['blocks_mdd'], title
    if title == 'BP II · both periods current':
        assert r['primary'] == 'Bipolar II' and r['episode_classification']['type'] == 'hypomanic', title
        assert r['episode_classification']['temporal_status'] == 'current' and r['criteria']['major_depressive_episode']['symptom_met'], title
    if title.startswith('BP II review · '):
        assert r['primary'] == 'Bipolar II' and r['psychosis_timing']['requires_clinician_review'], title
        expected = 'Psychosis review' if title.endswith('better psychotic explanation') else 'Bipolar II'
        assert s['after']['report']['primary'] == expected, title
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
    if title=='PDD · core symptoms and impact':
        assert r['pdd_assessment']['core_criteria_met'] and r['pdd_assessment']['status']=='candidate_requires_clinician_review'
        assert not r['criteria']['major_depressive_episode']['symptom_met']
    if title=='PMDD · menstrual anxiety in focused review':
        anxiety = next(row for row in r['menstrual_symptoms']['domains'] if row['id'] == 'anxiety')
        assert anxiety['state']=='present' and {item['question_id'] for item in anxiety['evidence']}=={'PM_REVIEW'}
        assert r['pmdd_assessment']['status']=='provisional_pattern_pending_confirmation'
    if title in {'PDD · adult below duration','PDD · age unknown','PDD · vague duration'}:
        assert 'PDD03' not in ids and 'PDD04' not in ids
    if title=='PDD · adolescent duration boundary':
        assert r['chronic_mood']['duration']['required_years']==1
        assert 'irritability' in next(q['answer_form']['fields'][1]['label'] for q in s['steps'] if q['id']=='D03')
    if title=='PDD · longest gap over two months':
        assert r['chronic_mood']['persistence']['status']=='not_met'
    if title.startswith('PDD review · ') and title.endswith('exclusions cleared'):
        assert s['after']['report']['chronic_exclusions']['status']=='met'
        after=s['after']['report']
        assert after['primary']=='PDD' and after['assessment_status']=='PROVISIONAL_DIAGNOSIS', title
        assert after['pdd_assessment']['status']=='provisional_diagnosis' and not after['pdd_assessment']['diagnosis_confirmed'], title
        if title=='PDD review · uncertain course exclusions cleared':
            assert after['pdd_assessment']['course_pattern']['pattern']=='not_yet_determined', title
        else:
            assert after['pdd_assessment']['course_pattern']['status']=='supported', title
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
    asyncio.run(verify(extend='--extend' in sys.argv,option_coverage='--options' in sys.argv))
