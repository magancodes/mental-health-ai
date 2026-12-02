"""Exact retrospective timing, ambiguous evidence, and saved-screen compatibility."""
from copy import deepcopy
import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.chronic_features import period_answer_form, serialize_form, parse_form_reply
from karma.menstrual_timing import ITEMS, assess_timing
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PMDD_INTAKE_ROUTE, get_question_spec, patient_facing_text, is_answered
from karma.normalizer import build_normalize_json_schema, parse_normalize_payload, normalize_answer
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from karma.clinical import cds_from_session
from karma.session import Session


def timing_session():
    s = Session(mood_route_version=CURRENT_MOOD_ROUTE)
    s.store_normalized_answer('PM00', normalized='YES', raw='Yes', evidence='Yes')
    return s


def select(s, qid, value):
    form = period_answer_form(qid, s.answers, s.mood_route_version)
    text = serialize_form(form, {'timing': value})
    result = parse_form_reply(form, text)
    s.store_normalized_answer(qid, normalized=result['normalized'], evidence=result['evidence'],
                              raw=text, menstrual_timing=result['menstrual_timing'])
    return text


def complete_timing(s):
    for qid, code in [('PM01','ONSET_FINAL_WEEK'), ('PM02','WITHIN_FEW_DAYS'),
                      ('PM03','MINIMAL_OR_ABSENT'), ('PM04','MAJORITY')]:
        select(s, qid, code)


class MenstrualTimingTests(unittest.TestCase):
    def test_supported_timing_preserves_evidence_and_does_not_establish_diagnosis(self):
        s = timing_session()
        complete_timing(s)
        finding = s.mood_assessment()['menstrual_context']
        self.assertEqual(finding['status'], 'supported')
        self.assertEqual({row['state'] for row in finding['findings']}, {'met'})
        self.assertFalse(finding['establishes_pmdd'])
        self.assertFalse(finding['prospectively_confirmed'])
        self.assertNotIn('PMDD', s.mood_assessment()['diagnosis_label'])
        restored = session_from_record(_record(s))
        self.assertEqual(restored.answers, s.answers)
        self.assertRegex(restored.answers['PM04']['menstrual_timing_reference_date'], r'^\d{4}-\d{2}-\d{2}$')
        self.assertEqual(restored.mood_route_version, CURRENT_MOOD_ROUTE)
        self.assertEqual(restored.mood_assessment()['menstrual_context'], finding)
        self.assertEqual(cds_from_session(restored)['menstrual_context'], finding)
        self.assertEqual(build_doctor_packet(restored)['menstrual_context'], finding)
        self.assertIn('Retrospective menstrual timing', packet_markdown(build_doctor_packet(restored)))

    def test_each_explicit_failed_requirement_prevents_supported_timing(self):
        for qid, code in [('PM01','OTHER_TIMING'), ('PM02','LATER'), ('PM02','NO_IMPROVEMENT'),
                          ('PM03','MILDER_BUT_SIGNIFICANT'), ('PM03','PERSISTENT'), ('PM04','HALF_OR_FEWER')]:
            with self.subTest(qid=qid, code=code):
                s = timing_session()
                complete_timing(s)
                select(s,qid,code)
                context = assess_timing(s.answers,s.mood_route_version)
                self.assertEqual(context['status'],'not_met')
                row = next(r for r in context['findings'] if r['question_id']==qid)
                self.assertEqual(row['state'],'not_met')
                self.assertEqual(row['reported_value'],code)

    def test_unknown_and_too_few_cycles_remain_unresolved_but_answered(self):
        for qid, code in [('PM01','UNSURE'), ('PM02','UNSURE'), ('PM03','UNSURE'),
                          ('PM04','UNSURE'), ('PM04','INSUFFICIENT_CYCLES')]:
            s = timing_session()
            complete_timing(s)
            select(s,qid,code)
            self.assertTrue(is_answered(s.answers,qid))
            context=assess_timing(s.answers,s.mood_route_version)
            self.assertEqual(context['status'],'unresolved')
            self.assertTrue(context['missing_information'])

    def test_changed_anchor_invalidates_followups_without_erasing_evidence(self):
        s=timing_session()
        complete_timing(s)
        previous=deepcopy(s.answers['PM03'])
        select(s,'PM01','WORSEN_FINAL_WEEK')
        self.assertEqual(s.answers['PM03'],previous)
        self.assertFalse(is_answered(s.answers,'PM03'))
        context=assess_timing(s.answers,s.mood_route_version)
        self.assertEqual(context['status'],'unresolved')
        self.assertTrue(next(r for r in context['findings'] if r['question_id']=='PM03')['stale'])
        self.assertEqual(next(r for r in context['findings'] if r['question_id']=='PM01')['value'],'WORSEN_FINAL_WEEK')

    def test_legacy_wording_and_yes_answers_are_never_upgraded(self):
        s=Session(mood_route_version=PMDD_INTAKE_ROUTE)
        for qid in ('PM00','PM01','PM02','PM03','PM04'):
            s.store_normalized_answer(qid, normalized='YES', raw='Yes', evidence='Yes')
        old=deepcopy(s.answers)
        self.assertIn('much milder',patient_facing_text('PM03',mood_route_version=s.mood_route_version))
        self.assertIsNone(period_answer_form('PM03',s.answers,s.mood_route_version))
        restored=session_from_record(_record(s))
        self.assertEqual(restored.answers,old)
        self.assertEqual(restored.mood_route_version,PMDD_INTAKE_ROUTE)
        context=assess_timing(restored.answers,restored.mood_route_version)
        self.assertEqual(context['status'],'legacy_screen_only')
        self.assertFalse(any(r['state']=='met' for r in context['findings']))
        # Even if evidence is explicitly transferred, broad YES never supplies exact timing.
        self.assertEqual(assess_timing(old,CURRENT_MOOD_ROUTE)['status'],'unresolved')

    def test_normalizer_requires_detail_and_does_not_upgrade_vague_or_negated_replies(self):
        cases=[('PM01','ONSET_FINAL_WEEK','It happens before my period.'),
               ('PM01','ONSET_FINAL_WEEK','It does not start in the final week.'),
               ('PM02','WITHIN_FEW_DAYS','It improves soon after my period starts.'),
               ('PM02','WITHIN_FEW_DAYS','It does not improve within the first few days.'),
               ('PM03','MINIMAL_OR_ABSENT','They are much milder afterward.'),
               ('PM03','MINIMAL_OR_ABSENT','They are not minimal, still significant.'),
               ('PM04','MAJORITY','It happens most months.'),
               ('PM04','MAJORITY','It did not happen in most cycles last year.')]
        s=timing_session()
        for qid,code,reply in cases:
            form=period_answer_form(qid,s.answers,s.mood_route_version)
            spec=get_question_spec(qid).model_copy(update={'metadata':{'period_form':form}})
            schema=build_normalize_json_schema(spec)['schema']
            self.assertIn('menstrual_timing',schema['required'])
            parsed=parse_normalize_payload(spec,{'normalized':'YES','evidence':reply,
                'menstrual_timing':{'value':code,'evidence':reply}},reply)
            self.assertEqual(parsed['normalized'],'UNSURE',reply)
            self.assertEqual(parsed['menstrual_timing']['value'],'UNSURE',reply)
        spec=get_question_spec('PM03').model_copy(update={'metadata':{'period_form':period_answer_form('PM03',s.answers,s.mood_route_version)}})
        parsed=parse_normalize_payload(spec,{'normalized':'YES','evidence':'Yes'},'Yes')
        self.assertEqual(parsed['normalized'],'UNSURE')

    def test_current_question_supplies_year_context_but_recent_only_evidence_does_not(self):
        s=timing_session()
        form=period_answer_form('PM04',s.answers,s.mood_route_version)
        spec=get_question_spec('PM04').model_copy(update={'text':form['question'],'metadata':{'period_form':form}})
        for reply, expected in [('Most of my cycles.', 'YES'), ('More than half.', 'YES'),
                                ('Most cycles in the last three months.', 'UNSURE')]:
            result=parse_normalize_payload(spec,{'normalized':'YES','evidence':reply,
                'menstrual_timing':{'value':'MAJORITY','evidence':reply}},reply)
            self.assertEqual(result['normalized'],expected)
        self.assertEqual(assess_timing({'PM00':'YES','PM01':'YES'},PMDD_INTAKE_ROUTE)['status'],'legacy_screen_only')


class TimingNormalizerTests(unittest.IsolatedAsyncioTestCase):
    async def test_structured_options_are_deterministic_and_free_text_stays_scoped(self):
        s=timing_session()
        client=MagicMock()
        client.chat_json=AsyncMock(side_effect=AssertionError('Buttons must not call the model'))
        for qid in ITEMS:
            form=period_answer_form(qid,s.answers,s.mood_route_version)
            spec=get_question_spec(qid).model_copy(update={'text':form['question'],'metadata':{'period_form':form}})
            for option in form['fields'][0]['options']:
                reply=serialize_form(form,{'timing':option['value']})
                result=await normalize_answer(spec,reply,client)
                self.assertEqual(result['menstrual_timing']['value'],option['value'])
        client.chat_json.assert_not_called()
        reply='They start in the final week before my period.'
        client.chat_json=AsyncMock(return_value={'normalized':'YES','evidence':reply,
            'menstrual_timing':{'value':'ONSET_FINAL_WEEK','evidence':reply}})
        form=period_answer_form('PM01',s.answers,s.mood_route_version)
        spec=get_question_spec('PM01').model_copy(update={'text':form['question'],'metadata':{'period_form':form}})
        result=await normalize_answer(spec,reply,client)
        self.assertEqual(result['menstrual_timing']['value'],'ONSET_FINAL_WEEK')
        self.assertEqual(result['question_id'],'PM01')
        self.assertNotIn('PM02',s.answers)
