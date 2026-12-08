"""Shared exposures, independent menstrual causality and review provenance."""
from copy import deepcopy
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch, AsyncMock, MagicMock
import unittest
import httpx

from karma.chronic_features import period_answer_form,serialize_form,parse_form_reply
from karma.causality import effective_reviews,scoped_evidence_hash
from karma.menstrual_exclusions import SCOPE,assess_exclusions,question_route,review_hash,known_records
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE,PMDD_DIFFERENTIATION_ROUTE,scoped_rule_out_route,get_question_spec,is_answered
from karma.notes import _record,session_from_record
from karma.packet import build_doctor_packet,packet_markdown
from karma.clinical import cds_from_session
from karma.normalizer import normalize_answer,parse_normalize_payload,build_normalize_json_schema
from karma.interviewer import _normalize_current_only
from karma.session import SESSIONS
from karma.app import app,RECORD_CACHE
from tests.test_pmdd_result import candidate
from tests.test_menstrual_timing import select


def session():
    s=candidate();s.mood_route_version=CURRENT_MOOD_ROUTE
    return s


def answer(s,qid,value='NO',**choices):
    form=period_answer_form(qid,s.answers,s.mood_route_version,s.patient_age)
    if form:
        selections={f['id']:choices.get(f['id'], 'None' if f.get('type')=='text' else value) for f in form['fields']}
        text=serialize_form(form,selections);r=parse_form_reply(form,text)
        s.store_normalized_answer(qid,normalized=r['normalized'],evidence=r['evidence'],raw=text,asked=form['question'],
            menstrual_exposure=r.get('menstrual_exposure'),chronic_exposure=r.get('chronic_exposure'))
    else:
        s.store_normalized_answer(qid,normalized=value,evidence=str(value),raw=str(value))
    return form


def negative(s):
    for q in ('SUB01_PM','MED01_PM','MEDC01_PM'):answer(s,q)


def review(s,source,decision):
    s.causality_reviews.setdefault(SCOPE,{})[source]={'source':'clinician','clinician_id':'doctor1','episode_scope':SCOPE,
        'decision':decision,'rationale':'Reviewed the menstrual pattern, exposure timeline and plausible causal mechanism.','evidence_hash':review_hash(s.answers)}


def result(s):
    return assess_exclusions(s.answers,s.mood_route_version,s.causality_reviews)


class MenstrualExclusionTests(unittest.TestCase):
    def test_real_scope_does_not_fall_back_to_depression(self):
        s=session();qs=scoped_rule_out_route(s.answers,SCOPE,mood_route_version=s.mood_route_version)
        self.assertEqual(qs,['SUB01_PM','MED01_PM','MEDC01_PM'])
        self.assertTrue(all(q.endswith('_PM') for q in qs))
        for f in (scoped_rule_out_route,scoped_evidence_hash):
            with self.assertRaises(ValueError):f(s.answers,'typo_scope')

    def test_episode_negatives_cannot_clear_menstrual_exclusions(self):
        s=session();self.assertEqual(result(s)['causal_state'],'unresolved')
        self.assertEqual(s.answers['MED01_DEP']['value'],'NO')
        negative(s)
        r=s.mood_assessment()
        self.assertEqual(r['menstrual_exclusions']['causal_state'],'met')
        self.assertEqual(r['pmdd_assessment']['exclusions_state'],'met')
        self.assertTrue(r['pmdd_assessment']['retrospective_support']['full_criteria_met'])
        self.assertFalse(r['pmdd_assessment']['diagnosis_established'])
        self.assertIsNone(r['pmdd_assessment']['prospective_support']['confirmed_symptomatic_cycles'])
        self.assertNotIn('causal review',r['consolidated_formulation']['summary'])

    def test_three_context_screen_controls_are_independent_and_only_asked_once(self):
        from tests.test_menstrual_symptoms import session as shared_session
        s=shared_session(chronic=True)
        s.answers.pop('MED01_DEP',None)
        f=answer(s,'MED01_DEP',episode='NO',exposure='YES',timeline='A medication was used during the longer-term mood pattern',menstrual_exposure='UNSURE')
        self.assertEqual([field['id'] for field in f['fields']],['episode','exposure','timeline','menstrual_exposure'])
        self.assertEqual(s.answers['MED01_DEP']['value'],'NO')
        self.assertEqual(s.answers['MED01_DEP']['chronic_exposure']['exposure']['value'],'YES')
        self.assertEqual(result(s)['details']['medication']['exposure'],'UNSURE')
        self.assertNotIn('MED01_PM',question_route(s.answers,s.mood_route_version))
        f=period_answer_form('MED01_ACT',s.answers,s.mood_route_version,s.patient_age)
        self.assertIsNone(f)
        self.assertIn('MED05_PM',question_route(s.answers,s.mood_route_version))

    def test_recorded_names_and_dates_are_referenced_without_reentry(self):
        s=session()
        s.store_normalized_answer('MED05_DEP',normalized='Sertraline 50 mg; started 2024-02-01',evidence='Sertraline 50 mg; started 2024-02-01')
        original=deepcopy(s.answers['MED05_DEP'])
        answer(s,'MED01_PM','YES')
        f=answer(s,'MED05_PM',known_0='APPLIES',additional_details='None')
        self.assertEqual(f['kind'],'menstrual_exposure_details')
        self.assertEqual(f['context_evidence'][0]['value'],original['value'])
        self.assertEqual(s.answers['MED05_DEP'],original)
        self.assertEqual(s.answers['MED05_PM']['menstrual_reused_records'][0]['question_id'],'MED05_DEP')
        self.assertEqual(result(s)['details']['medication']['state'],'unresolved')
        self.assertNotIn('name',[field['id'] for field in f['fields']])

    def test_chronology_response_and_independent_cycles_never_assign_causation(self):
        s=session();negative(s);answer(s,'MED01_PM','YES')
        for q,v in (('MED05_PM','Medication started 2024-02'),('MED07_PM','AFTER'),('MED03_PM','IMPROVED'),('MED04_PM','YES'),('MED06_PM','YES')):answer(s,q,v)
        detail=result(s)['details']['medication']
        self.assertEqual(detail['state'],'unresolved')
        self.assertTrue(detail['temporal_association_evidence'])
        self.assertTrue(detail['independence_evidence'])
        primary=s.mood_assessment()['primary']
        review(s,'medication','LIKELY')
        r=s.mood_assessment()
        self.assertEqual(r['pmdd_assessment']['status'],'secondary_pathway_review')
        self.assertFalse(r['pmdd_assessment']['retrospective_pattern_supported'])
        self.assertEqual(r['pmdd_assessment']['exclusions_state'],'not_met')
        self.assertEqual(r['primary'],primary)
        self.assertEqual(r['consolidated_formulation']['selected_focus'],'secondary')
        review(s,'medication','UNLIKELY')
        self.assertEqual(result(s)['details']['medication']['state'],'cleared')
        self.assertTrue(s.mood_assessment()['pmdd_assessment']['retrospective_pattern_supported'])

    def test_conditional_questions_follow_previous_changes_or_medical_recovery(self):
        s=session();negative(s)
        answer(s,'SUB01_PM','YES');answer(s,'SUB04_PM','NOT_STOPPED')
        answer(s,'MED01_PM','YES');answer(s,'MED03_PM','NOT_STOPPED')
        answer(s,'MEDC01_PM','YES');answer(s,'MEDC10_PM','NO');answer(s,'MEDC11_PM','NO')
        route=question_route(s.answers,s.mood_route_version)
        self.assertTrue(set(route).isdisjoint({'SUB06_PM','MED06_PM','MEDC04_PM','MEDC08_PM','MED02_PM'}))
        answer(s,'MED03_PM','UNCHANGED');answer(s,'MEDC10_PM','YES');answer(s,'MEDC11_PM','YES')
        route=question_route(s.answers,s.mood_route_version)
        self.assertTrue({'MED06_PM','MEDC04_PM','MEDC08_PM'}<=set(route))

    def test_review_scope_and_hash_isolation(self):
        from tests.test_chronic_exclusions import reviewed
        from karma.chronic_exclusions import review_hash as chronic_hash
        s=session();negative(s)
        ep_hash=scoped_evidence_hash(s.answers,'assessed_depression');ch_hash=chronic_hash(s.answers)
        review(s,'medication','UNLIKELY')
        answer(s,'SUB01_PM','YES');answer(s,'SUB02_PM','BEFORE')
        self.assertEqual(scoped_evidence_hash(s.answers,'assessed_depression'),ep_hash)
        self.assertEqual(chronic_hash(s.answers),ch_hash)
        self.assertTrue(effective_reviews(s.answers,s.causality_reviews)[SCOPE]['medication']['stale'])
        # An unrelated depressive-period duration does not invalidate menstrual review.
        review(s,'medication','UNLIKELY');before=review_hash(s.answers)
        s.answers['D19']['evidence']='Updated depressive-period duration evidence'
        self.assertEqual(review_hash(s.answers),before)
        review(s,'medication','UNLIKELY')
        s.answers['D03']['menstrual_symptoms']['energy']['evidence']='Changed description of menstrual fatigue'
        self.assertTrue(effective_reviews(s.answers,s.causality_reviews)[SCOPE]['medication']['stale'])
        # Nor does an episode-only review clear the menstrual presentation.
        s.causality_reviews={'assessed_depression':{'medication':{'source':'clinician','clinician_id':'doctor1','rationale':'Episode reviewed','episode_scope':'assessed_depression','decision':'UNLIKELY','evidence_hash':scoped_evidence_hash(s.answers,'assessed_depression')}}}
        answer(s,'MED01_PM','YES')
        self.assertEqual(result(s)['details']['medication']['state'],'unresolved')

    def test_source_record_or_window_edits_invalidate_relationship_and_review(self):
        s=session();negative(s)
        s.store_normalized_answer('MED05_DEP',normalized='Medication A started January',evidence='Medication A started January')
        answer(s,'MED01_PM','YES');answer(s,'MED05_PM',known_0='APPLIES',additional_details='None')
        review(s,'medication','UNLIKELY')
        old=deepcopy(s.answers['MED05_PM'])
        s.answers['MED05_DEP']['value']='Medication A started March'
        self.assertFalse(is_answered(s.answers,'MED05_PM',mood_route_version=s.mood_route_version))
        self.assertTrue(result(s)['details']['medication']['review']['stale'])
        self.assertEqual(s.answers['MED05_PM'],old)
        select(s,'PM01','WORSEN_FINAL_WEEK')
        self.assertEqual(result(s)['causal_state'],'unresolved')

    def test_save_reload_and_packet_keep_original_records_and_review_evidence(self):
        s=session();negative(s)
        text='Medication A started 2024-02-01. '+('Long source details '*40)
        s.store_normalized_answer('MED05_DEP',normalized=text,evidence=text)
        answer(s,'MED01_PM','YES');answer(s,'MED05_PM',known_0='APPLIES',additional_details='None')
        review(s,'medication','UNLIKELY')
        restored=session_from_record(_record(s))
        self.assertEqual(result(restored),result(s))
        self.assertEqual(review_hash(restored.answers),review_hash(s.answers))
        self.assertEqual(cds_from_session(restored)['menstrual_exclusions'],result(s))
        packet=build_doctor_packet(restored)
        self.assertEqual(packet['menstrual_exclusions'],result(s))
        self.assertIn('Previously recorded MED05_DEP',packet_markdown(packet))

    def test_unknown_answers_can_complete_intake_without_clearing_causality(self):
        s=session()
        for _ in range(40):
            q=s.next_question_id()
            if q is None:break
            if q == 'PM08':
                s.store_normalized_answer(q, normalized='UNSURE', raw='Not sure', evidence='Not sure')
                continue
            self.assertTrue(q.endswith('_PM'),q)
            answer(s,q,'UNSURE')
        self.assertIsNone(s.next_question_id())
        self.assertTrue(s.mood_assessment()['pmdd_assessment']['interview_complete'])
        self.assertEqual(result(s)['causal_state'],'unresolved')
        self.assertTrue(result(s)['missing_information'])
        self.assertFalse(s.mood_assessment()['pmdd_assessment']['diagnostically_complete'])

    def test_negative_screen_does_not_silently_discard_retained_menstrual_exposure(self):
        s=session();negative(s)
        answer(s,'MED01_PM','YES')
        self.assertEqual(s.answers['MED01_PM']['value'],'YES')
        self.assertIn(': Yes',s.answers['MED01_PM']['evidence'])
        answer(s,'MED05_PM','Medication A during the menstrual pattern')
        retained=deepcopy(s.answers['MED05_PM'])
        answer(s,'MED01_PM','NO')
        self.assertEqual(s.answers['MED01_PM']['value'],'NO')
        self.assertIn(': No',s.answers['MED01_PM']['evidence'])
        self.assertEqual(result(s)['details']['medication']['state'],'unresolved')
        self.assertEqual(s.answers['MED05_PM'],retained)
        self.assertTrue(result(s)['unsure'])

    def test_legacy_route_retains_previous_intake_and_exclusion_meanings(self):
        s=session();s.mood_route_version=PMDD_DIFFERENTIATION_ROUTE
        self.assertEqual(question_route(s.answers,s.mood_route_version),[])
        self.assertFalse(result(s)['applicable'])
        self.assertEqual(s.mood_assessment()['pmdd_assessment']['exclusions_state'],'unresolved')


class MenstrualExposureNormalizerTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_shared_selections_are_deterministic_and_scoped(self):
        s=session();s.answers.pop('MED01_DEP',None)
        form=period_answer_form('MED01_DEP',s.answers,s.mood_route_version)
        raw=serialize_form(form,{'episode':'YES','menstrual_exposure':'NO'})
        spec=get_question_spec('MED01_DEP').model_copy(update={'metadata':{'period_form':form}})
        client=MagicMock();client.chat_json=AsyncMock(side_effect=AssertionError('No model for selections'))
        r=await normalize_answer(spec,raw,client)
        self.assertEqual(r['normalized'],'YES')
        self.assertEqual(r['menstrual_exposure']['exposure']['value'],'NO')
        schema=build_normalize_json_schema(spec)['schema']
        self.assertIn('menstrual_exposure',schema['required'])
        client.chat_json.assert_not_called()
        parsed=parse_normalize_payload(spec,{'normalized':'YES','evidence':'Yes','menstrual_exposure':{'exposure':{'value':'YES','evidence':'Yes'}}},'Yes')
        self.assertEqual(parsed['normalized'],'UNSURE')
        self.assertEqual(parsed['menstrual_exposure']['exposure']['value'],'UNSURE')

    async def test_both_is_ambiguous_when_three_contexts_are_shown(self):
        from tests.test_menstrual_symptoms import session as shared_session
        s=shared_session(chronic=True);s.answers.pop('MED01_DEP',None)
        form=period_answer_form('MED01_DEP',s.answers,s.mood_route_version,s.patient_age)
        spec=get_question_spec('MED01_DEP').model_copy(update={'metadata':{'period_form':form}})
        parsed=parse_normalize_payload(spec,{'normalized':'YES','evidence':'Both',
            'chronic_exposure':{'exposure':{'value':'YES','evidence':'Both'}},
            'menstrual_exposure':{'exposure':{'value':'YES','evidence':'Both'}}},'Both')
        self.assertEqual(parsed['normalized'],'UNSURE')
        self.assertEqual(parsed['chronic_exposure'],{})
        self.assertEqual(parsed['menstrual_exposure']['exposure']['value'],'UNSURE')

    async def test_activation_form_retains_activation_scope_in_model_instructions(self):
        from karma.normalizer import _kind_instructions
        s=session()
        form=period_answer_form('MED01_ACT',s.answers,s.mood_route_version)
        spec=get_question_spec('MED01_ACT').model_copy(update={'metadata':{**get_question_spec('MED01_ACT').metadata,'period_form':form}})
        instructions=_kind_instructions(spec)
        self.assertIn('activation-period exposure',instructions)
        self.assertNotIn('depressive-period exposure',instructions)

    async def test_typed_scope_does_not_write_episode_or_other_question(self):
        s=session();s.current_qid='MED01_PM';original=deepcopy(s.answers)
        quote='Medication use overlapped my menstrual symptom pattern.'
        client=MagicMock();client.chat_json=AsyncMock(return_value={'normalized':'YES','evidence':quote,
            'menstrual_exposure':{'exposure':{'value':'YES','evidence':quote},'medication_cause':{'value':'LIKELY','evidence':quote}},
            'MED01_DEP':{'normalized':'YES'}})
        await _normalize_current_only(client,s,quote)
        self.assertEqual(s.answers['MED01_PM']['value'],'YES')
        self.assertEqual(set(s.answers['MED01_PM']['menstrual_exposure']),{'exposure'})
        self.assertEqual({q:s.answers[q] for q in original},original)
        self.assertEqual(result(s)['details']['medication']['state'],'unresolved')


class MenstrualExclusionApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_positive_shared_exposure_reuse_and_independent_clinician_review(self):
        from tests import test_live_pathway_api as live
        async def clinician_review(client,s):
            baseline=s.mood_assessment()['primary']
            before_answers=deepcopy(s.answers)
            snapshot=review_hash(s.answers)
            body={'source':'medication','episode_scope':SCOPE,'decision':'LIKELY',
                'rationale':'Reviewed the menstrual timeline and medication mechanism.','evidence_hash':snapshot}
            response=await client.post(f'/api/clinician/session/{s.id}/causality-review',json=body)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['assessment']['pmdd_assessment']['status'],'secondary_pathway_review')
            self.assertEqual(s.mood_assessment()['primary'],baseline)
            self.assertEqual(s.answers,before_answers)
            body['decision']='UNLIKELY'
            response=await client.post(f'/api/clinician/session/{s.id}/causality-review',json=body)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['assessment']['menstrual_exclusions']['details']['medication']['state'],'cleared')
            self.assertGreaterEqual(len(s.causality_reviews['_history']),2)
            saved=deepcopy(s.causality_reviews)
            with patch('karma.notes.refresh_and_save',side_effect=RuntimeError('storage offline')):
                response=await client.post(f'/api/clinician/session/{s.id}/causality-review',json=body)
                self.assertEqual(response.status_code,503)
            self.assertEqual(s.causality_reviews,saved)
            with patch('karma.app.require_staff',return_value=SimpleNamespace(id='nurse1',name='Nurse',role='nurse')):
                response=await client.post(f'/api/clinician/session/{s.id}/causality-review',json=body)
                self.assertEqual(response.status_code,403)
            body['evidence_hash']='outdated'
            response=await client.post(f'/api/clinician/session/{s.id}/causality-review',json=body)
            self.assertEqual(response.status_code,409)
        values=live.interview_values(PM00='YES',PM01='YES',PM02='YES',PM03='YES',PM04='YES',
            MED01_ACT='YES',MED05_ACT='Medication A, 10 mg, started 2024-01-01',
            MED07_ACT='BEFORE',MED03_ACT='NOT_STOPPED',MED04_ACT='YES',
            MED07_PM='AFTER',MED03_PM='NOT_STOPPED',MED04_PM='UNSURE')
        values['__menstrual_exposure']={'MED01_ACT':{'exposure':'YES'},'MED01_DEP':{'exposure':'YES'},
            'MED05_PM':{'known_0':'APPLIES','additional_details':'None'}}
        result=await live.LivePathwayApiTests().run_interview(values,None,review=clinician_review,resume_on_form='MED05_PM')
        ids=[step['id'] for step in result['steps']]
        self.assertEqual(ids.count('MED05_ACT'),1)
        self.assertEqual(ids.count('MED05_PM'),1)
        self.assertNotIn('MED06_PM',ids)
        form=next(step['answer_form'] for step in result['steps'] if step['id']=='MED05_PM')
        self.assertEqual(form['context_evidence'][0]['question_id'],'MED05_ACT')
        self.assertIn('2024-01-01',form['context_evidence'][0]['value'])
        self.assertEqual(result['reviewed_report']['menstrual_exclusions']['details']['medication']['review']['episode_scope'],SCOPE)
