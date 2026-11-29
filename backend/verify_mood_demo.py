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
    def clone(source, title, actions):
        item = deepcopy(next(s for s in data['scenarios'] if s['title'] == source))
        item.update(title=title, actions=actions, expected_primary=None, after=None)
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
        result = await tester.run_interview(values, s.get('expected_primary'), review=review if actions else None)
        for q in result['steps']:
            q['processing'] = explanation(q['id'])
            q.setdefault("stored", {"value": result["report"].get("features", {}).get(q["feature"], q["value"])})
            assert q['text'] in q['prompt'], (s['title'],q['id'],q['text'],q['prompt'])
            seen.add(q['id'])
        s.update(steps=result['steps'],report=result['report'],patient_summary=result['patient_summary'],
                 after=dict(review=trail[-1]['review'], report=result['reviewed_report'], trail=trail) if trail else None,
                 actions=actions, verified_via='production ASGI HTTP endpoints; isolated external services')
        total += result['questions']; resumed += result['resumed']
        print(f'{i+1}/{len(data["scenarios"])} {s["title"]}: {result["report"]["primary"]} ({result["questions"]} questions)',flush=True)
    assert set(seen) == {q["id"] for q in data["catalog"]}, "Uncovered registered question"
    data['coverage'].update(scenarios=len(data['scenarios']),demonstrated=len(seen),
        unvisited=[q['id'] for q in data['catalog'] if q['id'] not in seen],
        http_verified=True,answers=total,resumed_sessions=resumed)
    issues_file=ROOT/'docs/qa/mood-module-issues.json'
    data['issues']=json.loads(issues_file.read_text()) if issues_file.exists() else []
    template=(ROOT/'docs/qa/mood-module-testing.template.html').read_text()
    PAGE.write_text(template.replace('__DEMO_DATA__',json.dumps(data,ensure_ascii=False,default=str).replace('<','\\u003c')))
    (ROOT/'docs/qa/mood-module-test-results.json').write_text(json.dumps(dict(version=data['version'],coverage=data['coverage'],
        issues=data['issues'],scenarios=[dict(title=s['title'],primary=s['report']['primary'],questions=len(s['steps']),
        episode=s['report'].get('episode_classification'),after=(s['after'] or {}).get('review',{}).get('decision')) for s in data['scenarios']]),indent=2)+'\n')
    print('VERIFIED',data['coverage'])


if __name__=='__main__':
    asyncio.run(verify())
