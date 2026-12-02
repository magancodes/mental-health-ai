"""Independently replay published forms, evidence and outcomes without cache."""
import asyncio
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime,timezone
import json
import multiprocessing
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo


def stable(value):
    if isinstance(value,dict):
        return {k:stable(v) for k,v in value.items() if k not in {'evidence_hash','context_hash','reviewed_at','causality_evidence_hash'}}
    if isinstance(value,list):return [stable(v) for v in value]
    return value


def check_one(scenario,version,reference):
    from tests import test_live_pathway_api as live
    result=asyncio.run(live.LivePathwayApiTests().replay_published_scenario(scenario,version,reference_date=reference))
    for actual,expected in zip(result['steps'],scenario['steps'],strict=True):
        for key in ('answer_form','stored','next_question_id','selected'):
            assert stable(actual.get(key))==stable(expected.get(key)),(scenario['title'],actual['id'],key)
    if scenario.get('first_review_only'):
        actual={k:v for k,v in result['record_cds'].items() if not k.lower().startswith(('ai_','llm_'))}
        assert stable(actual)==stable(scenario['clinician_snapshot']),(scenario['title'],'first-open clinician snapshot')
        assert stable(result.get('record_safety'))==stable(scenario.get('clinician_safety')),(scenario['title'],'record safety')
    for endpoint,projection in scenario.get('endpoint_projections',{}).items():
        for key,expected in projection.items():
            assert stable(result[endpoint].get(key))==stable(expected),(scenario['title'],endpoint,key)
    return scenario['title']


def record_success(root,data):
    import hashlib
    target=root/'docs/qa/mood-module-test-results.json'
    summary=json.loads(target.read_text())
    summary['independent_replay']={
        'scenarios':len(data['scenarios']),'passed':True,'checked_at':datetime.now(timezone.utc).isoformat(),
        'fixture_sha256':hashlib.sha256((root/'public/mood-module-testing.html').read_bytes()).hexdigest(),
        'checks':['question order and prompts','answer options and forms','stored answers and quoted evidence',
            'complete diagnostic reports','first-open clinician snapshots','no clinician submissions','record/packet discrepancies preserved'],
        'environment':'production ASGI handlers; isolated external services, synthetic authentication and temporary persistence'}
    target.write_text(json.dumps(summary,indent=2)+'\n')


def main():
    root=Path(__file__).resolve().parents[1]
    from mood_demo_data import read_page
    data=read_page(root/'public/mood-module-testing.html')
    reference=datetime.fromisoformat(data['generated_at']).astimezone(ZoneInfo('Asia/Kolkata')).date().isoformat()
    cases=data['scenarios']
    if '--case' in sys.argv:
        title=sys.argv[sys.argv.index('--case')+1];cases=[s for s in cases if s['title']==title]
        assert cases, 'Unknown case'
    with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('spawn')) as executor:
        for offset in range(0,len(cases),8):
            futures=[executor.submit(check_one,s,data['version'],reference) for s in cases[offset:offset+8]]
            for index,future in enumerate(futures,offset+1):
                print(f'{index}/{len(cases)} PASS: {future.result()}',flush=True)
    print(f'INDEPENDENT REPLAY PASSED: {len(cases)} scenarios',flush=True)
    if '--case' not in sys.argv:record_success(root,data)


if __name__=='__main__':main()
