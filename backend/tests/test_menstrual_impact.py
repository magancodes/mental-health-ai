"""Independent F07/F08 contexts, explicit attribution and three-valued significance."""
from copy import deepcopy
from itertools import product
import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.chronic_features import period_answer_form,parse_form_reply,serialize_form
from karma.clinical import cds_from_session
from karma.interviewer import _normalize_current_only
from karma.menstrual_impact import assess_impact,interpret_quote,sources
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PMDD_SYMPTOM_ROUTE, is_answered, get_question_spec
from karma.normalizer import normalize_answer,parse_normalize_payload,build_normalize_json_schema
from karma.notes import _record,session_from_record
from karma.packet import build_doctor_packet,packet_markdown
from tests.test_menstrual_symptoms import session
from tests.test_menstrual_timing import select


def fresh(chronic=False):
    s=session(chronic)
    for qid in ('F07','F08'):
        s.answers.pop(qid,None)
    return s


def answer(s,qid,value,episode=None,chronic=None):
    form=period_answer_form(qid,s.answers,s.mood_route_version,s.patient_age)
    selections={}
    for field in form['fields']:
        if field.get('scope')=='menstrual_impact':
            selections[field['id']]=value
        elif field['id']=='episode':
            selections[field['id']]=episode or ('NONE_OR_MINIMAL' if qid=='F07' else 'NO')
        else:
            selections[field['id']]=chronic or ('NONE_OR_MINIMAL' if qid=='F07' else 'NO')
    raw=serialize_form(form,selections)
    result=parse_form_reply(form,raw)
    s.store_normalized_answer(qid,normalized=result['normalized'],evidence=result['evidence'],raw=raw,
        asked=form['question'],chronic_impact=result.get('chronic_impact'),menstrual_impact=result['menstrual_impact'])
    return form,raw


class MenstrualImpactTests(unittest.TestCase):
    def test_significance_truth_table_and_noticeable_mild_negative_options(self):
        functioning={'SIGNIFICANT_INTERFERENCE':True,'MAJOR_DISRUPTION':True,'NONE_OR_MINIMAL':False,'NOTICEABLE_NOT_SIGNIFICANT':False,'UNCERTAIN':None}
        distress={'YES':True,'NO':False,'MILD':False,'UNSURE':None}
        for f,d in product(functioning,distress):
            with self.subTest(functioning=f,distress=d):
                s=fresh()
                answer(s,'F07',f)
                answer(s,'F08',d)
                r=assess_impact(s.answers,s.mood_route_version)
                a,b=functioning[f],distress[d]
                expected=True if a is True or b is True else False if a is False and b is False else None
                self.assertIs(r['distress_or_impairment'],expected)
                self.assertEqual(r['status'],'met' if expected is True else 'not_met' if expected is False else 'unresolved')
                self.assertFalse(r['establishes_pmdd'])
                if expected is not None:
                    self.assertEqual(r['missing_information'],[])
                self.assertTrue(is_answered(s.answers,'F07',mood_route_version=s.mood_route_version))
                self.assertTrue(is_answered(s.answers,'F08',mood_route_version=s.mood_route_version))

    def test_three_contexts_and_two_contexts_open_independently(self):
        s=fresh(chronic=True)
        form,_=answer(s,'F07','NONE_OR_MINIMAL',episode='MAJOR_DISRUPTION',chronic='CLEAR_BUT_MANAGEABLE')
        self.assertEqual([f['id'] for f in form['fields']],['episode','functioning','menstrual_functioning'])
        answer(s,'F08','NO',episode='NO',chronic='YES')
        r=s.mood_assessment()
        self.assertEqual(r['features']['functional_impairment'],'MAJOR_DISRUPTION')
        self.assertTrue(r['chronic_mood']['impact']['distress_or_impairment'])
        self.assertFalse(r['menstrual_impact']['distress_or_impairment'])
        s=fresh()
        form,_=answer(s,'F08','YES',episode='NO')
        self.assertEqual([f['id'] for f in form['fields']],['episode','menstrual_distress'])
        self.assertEqual(s.answers['PDD01']['value'],'NO')
        self.assertEqual(s.answers['F08']['value'],'NO')
        self.assertTrue(s.mood_assessment()['menstrual_impact']['distress_or_impairment'])

    def test_only_menstrual_context_is_clarified_without_overwriting_original_evidence(self):
        s=session(chronic=True)
        originals={qid:deepcopy(s.answers[qid]) for qid in ('F07','F08')}
        self.assertFalse(is_answered(s.answers,'F07',mood_route_version=s.mood_route_version))
        form,_=answer(s,'F07','SIGNIFICANT_INTERFERENCE')
        self.assertTrue(form['preserve_primary'])
        self.assertEqual([f['id'] for f in form['fields']],['menstrual_functioning'])
        for key,value in originals['F07'].items():
            self.assertEqual(s.answers['F07'][key],value,key)
        self.assertTrue(is_answered(s.answers,'F07',mood_route_version=s.mood_route_version))
        answer(s,'F08','NO')
        self.assertTrue(assess_impact(s.answers,s.mood_route_version)['distress_or_impairment'])

    def test_changed_timing_reopens_only_menstrual_fields_and_preserves_chronic_findings(self):
        s=fresh(chronic=True)
        answer(s,'F07','SIGNIFICANT_INTERFERENCE',episode='MAJOR_DISRUPTION',chronic='MAJOR_DISRUPTION')
        answer(s,'F08','YES',episode='YES',chronic='YES')
        old=deepcopy(s.answers['F07'])
        select(s,'PM01','WORSEN_FINAL_WEEK')
        r=s.mood_assessment()
        self.assertTrue(r['chronic_mood']['impact']['distress_or_impairment'])
        self.assertEqual(r['menstrual_impact']['status'],'unresolved')
        self.assertTrue(r['menstrual_impact']['findings'][0]['stale'])
        form,_=answer(s,'F07','NOTICEABLE_NOT_SIGNIFICANT')
        self.assertTrue(form['preserve_primary'])
        for key in ('value','evidence','raw','asked','chronic_impact','chronic_impact_context_hash'):
            self.assertEqual(s.answers['F07'][key],old[key])
        answer(s,'F08','MILD')
        self.assertEqual(s.mood_assessment()['menstrual_impact']['status'],'not_met')

    def test_reuse_requires_explicit_attribution_and_significance_not_symptom_severity(self):
        s=fresh()
        quote='Premenstrual symptoms cause significant interference with my work.'
        s.answers['M00']['evidence']=quote
        self.assertEqual(sources(s.answers,'functioning')[0]['question_id'],'M00')
        form=period_answer_form('F07',s.answers,s.mood_route_version)
        self.assertIsNone(form)  # The ordinary episode question remains, without repeated menstrual attribution.
        self.assertTrue(assess_impact(s.answers,s.mood_route_version)['distress_or_impairment'])
        for quote in ('My work is difficult.','I have severe premenstrual mood symptoms.',
                      'My work problems are not due to premenstrual symptoms.',
                      'Premenstrual symptoms cause noticeable problems with my work.'):
            self.assertIsNone(interpret_quote('functioning',quote),quote)
        self.assertEqual(interpret_quote('functioning','Premenstrual symptoms are significant but do not cause interference with my work.')['value'],'NONE_OR_MINIMAL')
        self.assertEqual(interpret_quote('functioning','My premenstrual symptoms do not significantly affect my work.')['value'],'NONE_OR_MINIMAL')
        self.assertEqual(interpret_quote('functioning','My premenstrual symptoms are only mild but cause major impact on my work.')['value'],'SIGNIFICANT_INTERFERENCE')
        self.assertEqual(interpret_quote('functioning','Premenstrual mood symptoms severely disrupt my relationships.')['value'],'SIGNIFICANT_INTERFERENCE')
        self.assertEqual(interpret_quote('distress','My premenstrual symptoms cause emotional distress that is severe.')['value'],'YES')
        self.assertIsNone(interpret_quote('distress','I have severe premenstrual mood symptoms.'))
        self.assertEqual(interpret_quote('distress','Premenstrual symptoms cause only mild distress.')['value'],'NO')

    def test_absence_unknown_and_conflicting_explicit_sources_remain_distinct(self):
        s=fresh()
        r=assess_impact(s.answers,s.mood_route_version)
        self.assertEqual(r['status'],'unresolved')
        self.assertEqual({f['state'] for f in r['findings']},{'not_assessed'})
        s.answers['M00']['evidence']='Premenstrual symptoms cause significant interference with my work.'
        s.answers['PM04']['evidence']='Premenstrual symptoms do not interfere with my work.'
        r=assess_impact(s.answers,s.mood_route_version)
        self.assertEqual(r['status'],'unresolved')
        self.assertTrue(r['findings'][0]['conflict'])
        self.assertIsNone(r['impairment'])
        self.assertEqual(r['findings'][0]['state'],'uncertain')

    def test_save_reload_packet_and_clinician_projection_preserve_context(self):
        s=fresh(chronic=True)
        answer(s,'F07','MAJOR_DISRUPTION',episode='NONE_OR_MINIMAL',chronic='NONE_OR_MINIMAL')
        answer(s,'F08','NO')
        result=s.mood_assessment()['menstrual_impact']
        restored=session_from_record(_record(s))
        self.assertEqual(restored.answers['F07'],s.answers['F07'])
        self.assertEqual(restored.mood_route_version,s.mood_route_version)
        self.assertEqual(cds_from_session(restored)['menstrual_impact'],result)
        self.assertEqual(build_doctor_packet(restored)['menstrual_impact'],result)
        self.assertIn('Premenstrual distress and interference',packet_markdown(build_doctor_packet(restored)))

    def test_older_symptom_route_retains_original_impact_forms(self):
        s=fresh()
        s.mood_route_version=PMDD_SYMPTOM_ROUTE
        self.assertIsNone(period_answer_form('F07',s.answers,s.mood_route_version))
        self.assertFalse(assess_impact(s.answers,s.mood_route_version)['applicable'])
        s=fresh(chronic=True)
        s.mood_route_version=PMDD_SYMPTOM_ROUTE
        self.assertEqual(period_answer_form('F07',s.answers,s.mood_route_version,30)['kind'],'impact')


class MenstrualImpactNormalizerTests(unittest.IsolatedAsyncioTestCase):
    async def test_three_context_button_replies_are_deterministic_and_schema_separates_fields(self):
        s=fresh(chronic=True)
        form=period_answer_form('F08',s.answers,s.mood_route_version,30)
        raw=serialize_form(form,{'episode':'NO','distress':'NO','menstrual_distress':'YES'})
        spec=get_question_spec('F08').model_copy(update={'text':form['question'],'metadata':{'period_form':form}})
        client=MagicMock()
        client.chat_json=AsyncMock(side_effect=AssertionError('No model needed for exact selections'))
        r=await normalize_answer(spec,raw,client)
        self.assertEqual(r['normalized'],'NO')
        self.assertEqual(r['chronic_impact']['distress']['value'],'NO')
        self.assertEqual(r['menstrual_impact']['distress']['value'],'YES')
        schema=build_normalize_json_schema(spec)['schema']
        self.assertIn('menstrual_impact',schema['required'])
        self.assertIn('chronic_impact',schema['required'])
        self.assertEqual(set(schema['properties']['menstrual_impact']['properties']),{'distress'})
        client.chat_json.assert_not_called()

    async def test_menstrual_only_quote_does_not_populate_episode_or_chronic_or_other_question(self):
        s=fresh(chronic=True)
        s.current_qid='F08'
        quote='Premenstrual symptoms cause significant emotional distress.'
        client=MagicMock()
        client.chat_json=AsyncMock(return_value={'normalized':'YES','evidence':quote,
            'chronic_impact':{'distress':{'value':'YES','evidence':quote}},
            'menstrual_impact':{'distress':{'value':'YES','evidence':quote},'functioning':{'value':'SIGNIFICANT_INTERFERENCE','evidence':quote}}})
        await _normalize_current_only(client,s,quote)
        self.assertEqual(s.answers['F08']['value'],'UNSURE')
        self.assertEqual(s.answers['F08']['chronic_impact'],{})
        self.assertEqual(s.answers['F08']['menstrual_impact']['distress']['value'],'YES')
        self.assertEqual(set(s.answers['F08']['menstrual_impact']),{'distress'})
        self.assertNotIn('F07',s.answers)

    async def test_mild_unattributed_or_unquoted_evidence_cannot_be_model_positive(self):
        s=fresh()
        form=period_answer_form('F08',s.answers,s.mood_route_version)
        spec=get_question_spec('F08').model_copy(update={'metadata':{'period_form':form}})
        for reply,quote in [('Premenstrual symptoms cause only mild distress.','Premenstrual symptoms cause only mild distress.'),
                            ('Severe distress.','Severe distress.'),('Yes','invented evidence')]:
            r=parse_normalize_payload(spec,{'normalized':'YES','evidence':reply,
                'menstrual_impact':{'distress':{'value':'YES','evidence':quote}}},reply)
            self.assertEqual(r['menstrual_impact']['distress']['value'],'UNSURE')
