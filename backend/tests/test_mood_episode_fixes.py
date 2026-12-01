"""Core gate and separately preserved Bipolar I history/remission regressions."""
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch, AsyncMock, MagicMock
import httpx
from build_feature_demo import base_values
from karma.app import app, RECORD_CACHE
from karma.causality import evidence_hash
from karma.clinical import cds_from_session
from karma.mood_rules import mde_gate_criteria, features_from_answers
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, MDD_CONTEXT_ROUTE, get_question_spec
from karma.normalizer import normalize_answer, parse_normalize_payload
from karma.notes import _patient_provisional, _record, session_from_record
from karma.session import Session


def mania_session(**overrides):
    from karma.specifier_config import make_config
    from karma.mood_mvp_questions import DIAGNOSTIC_BOUNDARY_ROUTE
    s=Session(mood_route_version=CURRENT_MOOD_ROUTE, assigned_to='doctor', assessment_config=make_config(DIAGNOSTIC_BOUNDARY_ROUTE))
    values={**base_values(), 'B26':'YES','B03':14,'B20':'PRESENT','B23':'PAST','D01':'ABSENT','D02':'ABSENT',**overrides}
    for q,v in values.items():
        if not q.startswith(('__','SR')) and v is not None:
            s.store_normalized_answer(q,normalized=v,raw=str(v),evidence=str(v))
    return s


class MoodEpisodeFixesTests(unittest.TestCase):
    def test_all_16_core_states_distinguish_negative_uncertain_and_unasked(self):
        states=('PRESENT','ABSENT','UNCERTAIN',None)
        for a,b in product(states,repeat=2):
            f=features_from_answers({**base_values(),'D01':a,'D02':b})
            r=mde_gate_criteria(f)
            expected='met' if 'PRESENT' in (a,b) else 'not_met' if a==b=='ABSENT' else 'unresolved'
            self.assertEqual(r['core_status'],expected,(a,b))
            if expected=='not_met': self.assertEqual(r['status'],'not_met')
        unknown=mde_gate_criteria(features_from_answers({'D01':'ABSENT'}))
        self.assertEqual(unknown['core_findings'],{'D01':'absent','D02':'not_assessed'})

    def test_negative_core_remains_a_failed_gate_despite_other_missing_criteria(self):
        for q in ('D19','D20','F07','F08','D10'):
            v={**base_values(),'D01':'ABSENT','D02':'ABSENT',q:None}
            self.assertEqual(mde_gate_criteria(features_from_answers(v))['status'],'not_met')

    def test_lifetime_mania_and_historical_period_are_not_erased_by_negative_core(self):
        r=mania_session().mood_assessment()
        self.assertEqual(r['primary'],'Bipolar I')
        self.assertEqual(r['assessed_activation_episode']['type'],'manic')
        self.assertEqual(r['assessed_activation_episode']['temporal_status'],'historical')
        self.assertEqual(r['episode_classification']['type'],'not_yet_determined')
        self.assertEqual(r['anxious_distress']['status'],'episode_not_identified')
        self.assertFalse(r['remission_assessment']['remission'])
        self.assertTrue(r['remission_assessment']['applicable'])

    def test_remission_questions_only_for_historical_mania_without_established_current_episode(self):
        for overrides,expected in (({},True),({'B23':'CURRENT'},False),({'D01':'PRESENT','D02':'PRESENT','D21':'CURRENT'},False),({'B20':'ABSENT','B26':'NO'},False)):
            s=mania_session(**overrides);s.answers.pop('REM01',None);s.answers.pop('REM02',None)
            self.assertEqual('REM01' in s.required_ids(),expected,overrides)
        old=mania_session();old.mood_route_version=MDD_CONTEXT_ROUTE
        self.assertNotIn('REM01',old.required_ids())

    def test_residual_symptoms_only_open_duration_when_relevant(self):
        for answer,expected in (('MOST_REMAIN',False),('SOME_REMAIN',True),('MOSTLY_USUAL',True),('UNSURE',False)):
            s=mania_session(REM01=answer)
            self.assertEqual('REM02' in s.required_ids(),expected)
            self.assertIsNone(s.mood_assessment()['remission_assessment']['remission'])
            self.assertFalse(any(q.startswith('CURRENT_') for q in s.required_ids()))

    def test_duration_is_invalidated_when_residual_answer_changes(self):
        s=mania_session(REM01='SOME_REMAIN',REM02='A few weeks')
        self.assertEqual(s.mood_assessment()['remission_assessment']['duration'],'A few weeks')
        s.store_normalized_answer('REM01',normalized='MOSTLY_USUAL',raw='Mostly back to normal')
        self.assertIsNone(s.mood_assessment()['remission_assessment']['duration'])
        self.assertEqual(s.answers['REM02']['value'],'A few weeks')
        from karma.mood_mvp_questions import is_answered
        self.assertFalse(is_answered(s.answers,'REM02'))

    def test_explicit_recovery_duration_is_reused_with_quoted_source(self):
        s=mania_session(REM01='MOSTLY_USUAL')
        raw='Mostly back to normal for three months'
        s.store_normalized_answer('REM01',normalized='MOSTLY_USUAL',raw=raw,details={'recovery_duration':{'value':'for three months','evidence':'for three months'}})
        self.assertNotIn('REM02',s.required_ids())
        r=s.mood_assessment()['remission_assessment']
        self.assertEqual(r['duration'],'for three months')
        self.assertEqual(r['duration_source_question_id'],'REM01')
        s.store_normalized_answer('REM01',normalized='MOSTLY_USUAL',raw=raw,details={'recovery_duration':{'value':'a year','evidence':'a year'}})
        self.assertIn('REM02',s.required_ids())

    def test_evidence_survives_round_trip(self):
        s=mania_session(REM01='MOSTLY_USUAL',REM02='A few months')
        restored=session_from_record(_record(s))
        self.assertEqual(restored.mood_assessment()['remission_assessment']['duration'],'A few months')
        self.assertEqual(restored.answers,s.answers)

    def test_current_full_mania_precedes_current_full_depression(self):
        s=mania_session(B23='CURRENT',D01='PRESENT',D02='PRESENT',D21='CURRENT')
        original=deepcopy(s.answers)
        report=s.mood_assessment()
        self.assertEqual(report['episode_classification']['type'],'manic')
        self.assertEqual(report['episode_classification']['temporal_status'],'current')
        self.assertEqual(report['episode_classification']['reason'],'current_mania_precedes_current_depression')
        self.assertEqual(report['primary'],'Bipolar I')
        self.assertTrue(report['criteria']['major_depressive_episode']['symptom_met'])
        self.assertEqual(report['episode_context']['depression_timing'],'current')
        self.assertEqual(report['anxious_distress']['episode_scope'],'assessed_activation')
        self.assertEqual(report['mixed_features']['episode_scope'],'assessed_activation')
        self.assertEqual(s.answers,original)


class RemissionApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_confirmation_requires_evidence_preserves_history_and_goes_stale(self):
        s=mania_session(REM01='MOSTLY_USUAL',REM02='A few months')
        original=deepcopy(s.answers)
        user=SimpleNamespace(id='doctor',name='Doctor',role='clinician')
        with TemporaryDirectory() as directory,patch('karma.app.require_staff',return_value=user),patch('karma.app._load_session',return_value=s),patch('karma.db.db_available',return_value=False),patch('karma.notes._use_file_store',return_value=True),patch('karma.notes.STORE',Path(directory)/'notes.json'):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
                url=f'/api/clinician/session/{s.id}/bipolar-remission-review'
                p={'decision':'FULL','rationale':'Reviewed current full episode absence, residual symptoms and recovery duration against clinical criteria','evidence_hash':evidence_hash(s.answers)}
                r=await client.post(url,json=p);self.assertEqual(r.status_code,400)
                p.update(current_full_episode_absent=True,residual_symptoms_absent=True)
                r=await client.post(url,json={**p,'evidence_hash':'stale'});self.assertEqual(r.status_code,409)
                r=await client.post(url,json=p);self.assertEqual(r.status_code,200,r.text)
                self.assertEqual(s.diagnosis_report['primary'],'Bipolar I')
                self.assertEqual(s.diagnosis_report['episode_classification']['type'],'remission')
                self.assertEqual(s.diagnosis_report['remission_assessment']['remission'],'full')
                self.assertIn('full remission',_patient_provisional(s)['impression_sentence'])
                self.assertIn('full remission',cds_from_session(s)['current_state'])
                self.assertEqual(s.answers,original)
                self.assertEqual(len(s.causality_reviews['_bipolar_remission_history']),1)
                s.store_normalized_answer('REM02',normalized='Not sure',raw='Not sure')
                self.assertIsNone(s.mood_assessment()['remission_assessment']['remission'])
                self.assertTrue(s.mood_assessment()['remission_assessment']['review']['stale'])
        RECORD_CACHE.pop(s.id,None)

    async def test_failed_persistence_does_not_apply_review(self):
        s=mania_session(REM01='SOME_REMAIN',REM02='A few weeks')
        original=deepcopy(s.causality_reviews)
        with patch('karma.app.require_staff',return_value=SimpleNamespace(id='doctor',role='clinician',name='Doctor')),patch('karma.app._load_session',return_value=s),patch('karma.notes.refresh_and_save',side_effect=RuntimeError('failed')):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
                r=await client.post(f'/api/clinician/session/{s.id}/bipolar-remission-review',json={'decision':'PARTIAL','rationale':'Reviewed duration and clinical criteria','current_full_episode_absent':True,'evidence_hash':evidence_hash(s.answers)})
                self.assertEqual(r.status_code,503)
                self.assertEqual(s.causality_reviews,original)

    async def test_full_remission_cannot_override_residual_symptoms_or_old_route(self):
        s=mania_session(REM01='SOME_REMAIN',REM02='A few months')
        with patch('karma.app.require_staff',return_value=SimpleNamespace(id='doctor',role='clinician',name='Doctor')),patch('karma.app._load_session',return_value=s):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
                url=f'/api/clinician/session/{s.id}/bipolar-remission-review'
                p={'decision':'FULL','rationale':'Reviewed','current_full_episode_absent':True,'residual_symptoms_absent':True,'evidence_hash':evidence_hash(s.answers)}
                r=await client.post(url,json=p);self.assertEqual(r.status_code,400)
                s.mood_route_version=MDD_CONTEXT_ROUTE
                r=await client.post(url,json=p);self.assertEqual(r.status_code,409)

    async def test_non_clinician_cannot_determine_remission(self):
        s=mania_session(REM01='MOSTLY_USUAL',REM02='A few months')
        with patch('karma.app.require_staff',return_value=SimpleNamespace(id='admin',role='admin',name='Admin')),patch('karma.app._load_session',return_value=s):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
                r=await client.post(f'/api/clinician/session/{s.id}/bipolar-remission-review',json={'decision':'FULL'})
                self.assertEqual(r.status_code,403)

    async def test_remission_normalization_quotes_and_fails_to_unknown(self):
        client=MagicMock();client.chat_json=AsyncMock(side_effect=RuntimeError('offline'))
        for label,expected in (('Most symptoms remain','MOST_REMAIN'),('Some remaining symptoms','SOME_REMAIN'),('Mostly back to normal','MOSTLY_USUAL'),('Not sure','UNSURE')):
            result=await normalize_answer(get_question_spec('REM01'),label,client)
            self.assertEqual(result['normalized'],expected)
        client.chat_json.assert_not_called()
        result=await normalize_answer(get_question_spec('REM01'),'I am uncertain what is happening',client)
        self.assertEqual(result['normalized'],'UNSURE')
        result=parse_normalize_payload(get_question_spec('REM01'),{'normalized':'FULL','evidence':'back to normal'},'back to normal')
        self.assertEqual(result['normalized'],'UNSURE')
