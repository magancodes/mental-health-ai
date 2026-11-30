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


async def verify():
    data = build(publish_seed=False)
    add_review_cases(data)
    tester = LivePathwayApiTests()
    seen = set()
    total = resumed = 0
    for i,s in enumerate(data['scenarios']):
        values = {q['id']:q['value'] for q in s['steps']}
        # The HTTP safety handler can interrupt beyond the direct router replay.
        values = {**base_values(),**values,**s.get('inputs',{}),'__responses':s.get('responses',{})}
        actions = actions_for(s)
        trail = []
        async def review(client,session):
            trail.extend(await apply_actions(client,session,actions))
        result = await tester.run_interview(values, s.get('expected_primary'), review=review if actions else None,
            resume_on_form=True if s['title'].startswith(('PDD','Adjustment')) else False)
        for q in result['steps']:
            q['processing'] = explanation(q['id'])
            q.setdefault("stored", {"value": result["report"].get("features", {}).get(q["feature"], q["value"])})
            assert q['text'] in q['prompt'], (s['title'],q['id'],q['text'],q['prompt'])
            seen.add(q['id'])
        s.update(steps=result['steps'],report=result['report'],patient_summary=result['patient_summary'],
                 patient_view=result['patient_view'],
                 after=dict(review=trail[-1]['review'], report=result['reviewed_report'], trail=trail) if trail else None,
                 actions=actions, verified_via='production ASGI HTTP endpoints; isolated external services')
        total += result['questions']; resumed += result['resumed']
        check_chronic_outcomes(s)
        print(f'{i+1}/{len(data["scenarios"])} {s["title"]}: {result["report"]["primary"]} ({result["questions"]} questions)',flush=True)
    assert set(seen) == {q["id"] for q in data["catalog"]}, "Uncovered registered question"
    data['coverage'].update(scenarios=len(data['scenarios']),demonstrated=len(seen),
        unvisited=[q['id'] for q in data['catalog'] if q['id'] not in seen],
        http_verified=True,answers=total,resumed_sessions=resumed)
    data['coverage']['clinician_actions']=sum(len((s.get('after') or {}).get('trail',[])) for s in data['scenarios'])
    from datetime import datetime,timezone
    data['generated_at']=datetime.now(timezone.utc).isoformat()
    data['default_scenario']='PDD · pure dysthymic candidate'
    issues_file=ROOT/'docs/qa/mood-module-issues.json'
    data['issues']=json.loads(issues_file.read_text()) if issues_file.exists() else []
    template=(ROOT/'docs/qa/mood-module-testing.template.html').read_text()
    PAGE.write_text(template.replace('__DEMO_DATA__',json.dumps(data,ensure_ascii=False,default=str,separators=(",",":")).replace('<','\\u003c')))
    (ROOT/'docs/qa/mood-module-test-results.json').write_text(json.dumps(dict(version=data['version'],coverage=data['coverage'],
        issues=data['issues'],scenarios=[dict(title=s['title'],primary=s['report']['primary'],questions=len(s['steps']),
        episode=s['report'].get('episode_classification'),after=(s['after'] or {}).get('review',{}).get('decision')) for s in data['scenarios']]),indent=2)+'\n')
    print('VERIFIED',data['coverage'])
    return data


def check_chronic_outcomes(s):
    r=s['report']; title=s['title']; ids={q['id'] for q in s['steps']}
    assert not (r.get('adjustment_assessment') or {}).get('conflicts'),(title,'Unexpected conflict in the synthetic stressor timeline')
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
    asyncio.run(verify())
