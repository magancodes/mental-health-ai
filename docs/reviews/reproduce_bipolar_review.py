import asyncio
import copy
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock
from unittest.mock import patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2] if Path(__file__).parent.name == 'reviews' else Path('/Users/home/Desktop/mental-health-ai-1')
sys.path.insert(0, str(ROOT / 'backend'))
from karma.mood_rules import build_diagnosis_report, build_clinician_cds
from karma.mood_mvp_questions import MVP_QUESTIONS
from karma.session import Session
from karma.safety_scan import scan_turn_for_safety

reference = Path(sys.argv[1]).resolve()
base = {
    'mania': {
        'elevatedMood': 'present', 'irritableMood': 'absent', 'increasedEnergy': 'present',
        'durationDays': 8, 'hospitalization': 'absent', 'psychosis': 'absent',
        'markedImpairment': 'present', 'clearChangeFromBaseline': 'present',
        'features': {'grandiosity': 'present', 'decreasedNeedForSleep': 'present',
            'pressuredSpeech': 'present', 'racingThoughts': 'absent', 'distractibility': 'absent',
            'increasedGoalDirectedActivity': 'present', 'riskyActivity': 'absent'}},
    'exclusions': {'substanceOrMedicationLikely': 'absent', 'medicalConditionLikely': 'absent',
        'psychosisOutsideMoodEpisodes': 'absent'},
    'currentEpisode': {'type': 'manic', 'psychosis': 'absent'},
    'safety': {'currentSuicidalIntent': 'absent', 'currentSuicidalPlan': 'absent',
        'unableToMaintainSafety': 'absent', 'severeAgitationOrDanger': 'absent'}}

def case(name, **changes):
    e = copy.deepcopy(base)
    for path, value in changes.items():
        parts = path.split('__')
        target = e
        for part in parts[:-1]:
            target = target[part]
        target[parts[-1]] = value
    return {'name': name, 'reference_input': e}

cases = [
    case('clear_lifetime_mania'),
    case('short_activation', mania__durationDays=3, mania__markedImpairment='absent'),
    case('short_hospitalized_mania', mania__durationDays=3, mania__hospitalization='present'),
    case('irritable_only_four_features', mania__elevatedMood='absent', mania__irritableMood='present'),
    case('irritable_only_three_features', mania__elevatedMood='absent', mania__irritableMood='present', mania__features__increasedGoalDirectedActivity='absent'),
    case('substance_causal', exclusions__substanceOrMedicationLikely='present'),
    case('medical_causal', exclusions__medicalConditionLikely='present'),
    case('psychosis_outside_mood', exclusions__psychosisOutsideMoodEpisodes='present'),
    case('suicidal_intent_and_reports_able_to_stay_safe', safety__currentSuicidalIntent='present'),
    case('unable_to_stay_safe', safety__currentSuicidalIntent='present', safety__unableToMaintainSafety='present'),
    case('baseline_change_denied', mania__clearChangeFromBaseline='absent'),
    case('baseline_change_unknown', mania__clearChangeFromBaseline='unknown'),
    case('baseline_change_not_asked', mania__clearChangeFromBaseline='not_asked'),
    case('short_psychosis', mania__durationDays=3, mania__psychosis='present', currentEpisode__psychosis='present'),
    case('causality_unknown', exclusions__substanceOrMedicationLikely='unknown', exclusions__medicalConditionLikely='unknown'),
    case('causality_not_asked', exclusions__substanceOrMedicationLikely='not_asked', exclusions__medicalConditionLikely='not_asked'),
    case('elevated_unknown_irritable_present_three_features', mania__elevatedMood='unknown', mania__irritableMood='present', mania__features__increasedGoalDirectedActivity='absent'),
    case('unknown_current_psychosis', currentEpisode__psychosis='unknown'),
]

symptom_map = {
    'elevatedMood': 'elevated_or_expansive_mood', 'irritableMood': 'irritable_mood',
    'increasedEnergy': 'increased_energy_or_activity', 'durationDays': 'activation_duration_days',
    'hospitalization': 'activation_hospitalization', 'psychosis': 'activation_psychosis',
    'markedImpairment': 'activation_marked_impairment', 'clearChangeFromBaseline': 'activation_baseline_change'}
feature_map = {
    'grandiosity': 'grandiosity', 'decreasedNeedForSleep': 'decreased_need_for_sleep',
    'pressuredSpeech': 'pressured_or_increased_speech', 'racingThoughts': 'racing_thoughts_or_flight_of_ideas',
    'distractibility': 'distractibility', 'increasedGoalDirectedActivity': 'increased_goal_directed_activity',
    'riskyActivity': 'risky_or_high_consequence_activity'}

def state(value, tri=False):
    if value == 'present': return 'YES' if tri else 'PRESENT'
    if value == 'absent': return 'NO' if tri else 'ABSENT'
    if value in ('unknown', 'not_asked'): return 'UNSURE' if tri else 'UNCERTAIN'
    return value

for c in cases:
    e = c['reference_input']
    features = {'lifetime_activation_history': 'YES'}
    for key, name in symptom_map.items():
        if e['mania'][key] != 'not_asked':
            features[name] = state(e['mania'][key], key == 'clearChangeFromBaseline')
    for key, name in feature_map.items():
        features[name] = state(e['mania']['features'][key])
    for key, name in [('substanceOrMedicationLikely', 'possible_substance_contribution'), ('medicalConditionLikely', 'possible_medical_condition_contribution')]:
        if e['exclusions'][key] != 'not_asked': features[name] = state(e['exclusions'][key], True)
    features['possible_medication_contribution'] = 'NO'
    if e['safety']['currentSuicidalIntent'] == 'present':
        features.update({'death_or_self_harm_thoughts': 'PRESENT', 'suicidal_intent': 'PRESENT',
            'able_to_keep_safe_now': 'ABSENT' if e['safety']['unableToMaintainSafety'] == 'present' else 'PRESENT'})
    c['platform_features'] = features
    c['platform_report'] = build_diagnosis_report(features)
    # No invented quotations: these probes begin with synthetic structured inputs.
    answers = {qid: {'feature': spec.feature, 'value': features[spec.feature]}
        for qid, spec in MVP_QUESTIONS.items() if spec.feature in features}
    cds = build_clinician_cds(answers)
    c['platform_cds'] = {key: cds[key] for key in ('direction', 'statuses', 'confidence', 'safety', 'unresolved', 'criteria')}
    s = Session()
    s.answers = answers
    c['platform_finalize'] = s.finalize_diagnosis()
    c['platform_safety_disposition'] = s.safety_disposition

node = '''import fs from 'node:fs';
import {pathToFileURL} from 'node:url';
const root=process.argv[1];
const {assessBipolarOne,applyClinicianValidation}=await import(pathToFileURL(root+'/src/engine.js'));
const cases=JSON.parse(fs.readFileSync(0,'utf8'));
const out=cases.map(c=>({...c,reference_output:assessBipolarOne(c.reference_input,{generatedAt:'2026-11-03T00:00:00.000Z'})}));
const clear=out[0].reference_output;
console.log(JSON.stringify({cases:out,reference_validation:['CONFIRM','CORRECT','REJECT','DEFER'].map(decision=>applyClinicianValidation(clear,{validatorId:'synthetic-reviewer',decision,rationale:'Synthetic probe',validatedAt:'2026-11-03T00:00:00.000Z'}))}));'''
result = subprocess.run(['node', '--input-type=module', '-e', node, str(reference)], input=json.dumps(cases), text=True, capture_output=True, check=True)
out = json.loads(result.stdout)

async def error_probe():
    client = type('Client', (), {'chat_json': AsyncMock(side_effect=RuntimeError('synthetic provider outage'))})()
    return await scan_turn_for_safety(client, 'synthetic risk utterance')

out['scanner_provider_error'] = asyncio.run(error_probe())
# The depression domain renderer is also inspected for loss of UNCERTAIN.
out['uncertain_depression_domain'] = next(r for r in build_clinician_cds({'D01': {'value': 'UNCERTAIN', 'feature': 'depressed_mood'}})['mde']['domains'] if r['id'] == 'depressed_mood')
async def review_action_probes():
    from karma.app import clinician_signoff
    from fastapi import HTTPException
    results = []
    for decision in ['confirm', 'modify', 'reject', 'defer']:
        with patch('karma.app.require_staff', return_value=SimpleNamespace(id='synthetic-reviewer', name='Synthetic Reviewer')), patch('karma.app._load_session', return_value=SimpleNamespace(id='synthetic-session')), patch('karma.app._clinician_owns'), patch('karma.notes.save_signoff', side_effect=lambda p: p):
            try:
                result = await clinician_signoff('synthetic-session', {'decision': decision, 'comment': 'Synthetic review', 'final_diagnosis': 'Synthetic correction' if decision == 'modify' else ''})
                results.append({'decision': decision, 'accepted': True, 'result': result})
            except HTTPException as e:
                results.append({'decision': decision, 'accepted': False, 'status': e.status_code, 'detail': e.detail})
    return results
out['platform_validation_actions_mocked_storage'] = asyncio.run(review_action_probes())
out['scope'] = 'Synthetic structured-input comparison; no live patient interview, network model call, API persistence, or clinical validation.'
dest = ROOT / 'docs/reviews/2026-11-03-bipolar-I-probes.json'
dest.parent.mkdir(parents=True, exist_ok=True)
dest.write_text(json.dumps(out, indent=2) + '\n')
for c in out['cases']:
    print(c['name'], '| platform:', c['platform_report']['primary'], '| mania:', c['platform_report']['criteria']['manic_episode']['met'], '| reference:', c['reference_output']['status'], '| code:', c['reference_output']['diagnosis']['code'], '| safety:', c['platform_safety_disposition'])
print('Scanner error:', out['scanner_provider_error'])
print('Uncertain domain:', out['uncertain_depression_domain']['status'])
