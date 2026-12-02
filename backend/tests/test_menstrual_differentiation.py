"""Cycle comparisons reuse assessed symptoms without inventing diagnoses or independence."""
from copy import deepcopy
import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.chronic_features import period_answer_form, serialize_form, parse_form_reply
from karma.clinical import cds_from_session
from karma.menstrual_differentiation import (
    comparison_form, question_route, scope_answered, validate_findings, parent_hash,
)
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PMDD_IMPACT_ROUTE, get_question_spec
from karma.normalizer import normalize_answer, build_normalize_json_schema
from karma.interviewer import _normalize_current_only
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from tests.test_menstrual_symptoms import session, fill, answer
from tests.test_menstrual_timing import complete_timing, select
from tests.test_episode_causality_psychosis import assessed_session


def compare(s, qid='PM_COMPARE', value='CLEAR', **overrides):
    form=period_answer_form(qid,s.answers,s.mood_route_version,s.patient_age)
    if not form:
        raise AssertionError(qid)
    raw=serialize_form(form,{field['id']:overrides.get(field['id'],value) for field in form['fields']})
    result=parse_form_reply(form,raw)
    s.store_normalized_answer(qid,normalized=result['normalized'],evidence=raw,raw=raw,
        asked=form['question'],menstrual_comparison=result['menstrual_comparison'])
    return form


def result(s):
    return s.mood_assessment()['menstrual_differentiation']


def clinical_findings(value):
    # Global review hashes track all answers; compare the clinical criteria themselves.
    if isinstance(value,dict):
        return {k:clinical_findings(v) for k,v in value.items() if k not in {'evidence_hash','context_hash'}}
    if isinstance(value,list):
        return [clinical_findings(v) for v in value]
    return value


class MenstrualDifferentiationTests(unittest.TestCase):
    def test_postmenstrual_minimal_does_not_establish_rest_of_cycle(self):
        s=session()
        fill(s,{'depressed_mood','energy'})
        form=comparison_form('PM_COMPARE',s.answers,s.mood_route_version)
        self.assertEqual({f['id'] for f in form['fields']},{'depressed_mood','energy','other_mood'})
        self.assertIsNone(result(s)['persistent_outside_window'])
        compare(s)
        r=result(s)
        self.assertEqual(r['status'],'discrete_cyclical_pattern')
        self.assertFalse(r['premenstrual_exacerbation_pattern'])
        self.assertFalse(r['establishes_pmdd'])
        self.assertIn('continue_PMDD_assessment',[r['pathway'] for r in r['routes']])

    def test_explicit_shared_options_reuse_whole_cycle_evidence_only_in_new_route(self):
        s=session()
        fill(s,{'energy'})
        answer(s,'D03',menstrual='CONFINED_TO_WINDOW',episode='ABSENT')
        form=comparison_form('PM_COMPARE',s.answers,s.mood_route_version)
        self.assertNotIn('energy',{f['id'] for f in form['fields']})
        self.assertEqual(s.mood_assessment()['menstrual_symptoms']['confirmed_count'],1)
        answer(s,'D03',menstrual='PERSISTENT_WORSENING',episode='ABSENT')
        r=result(s)
        self.assertTrue(r['premenstrual_exacerbation_pattern'])
        self.assertEqual(next(row for row in r['symptom_comparisons'] if row['id']=='energy')['sources'][0]['question_id'],'D03')
        s.mood_route_version=PMDD_IMPACT_ROUTE
        self.assertEqual(question_route(s.answers,s.mood_route_version),[])
        self.assertFalse(result(s)['applicable'])
        self.assertEqual(result(s)['routes'],[])
        field=next(f for f in period_answer_form('D03',s.answers,s.mood_route_version,s.patient_age)['fields'] if f.get('scope')=='premenstrual')
        self.assertNotIn('CONFINED_TO_WINDOW',{o['value'] for o in field['options']})

    def test_persistence_worsening_and_separate_episodes_are_distinct(self):
        for value,expected in [('PERSISTENT_WORSENING',True),('PERSISTENT_NO_WORSENING',False),
                              ('PERSISTENT_UNCLEAR',None),('SEPARATE_EPISODES',False),('UNSURE',None)]:
            with self.subTest(value=value):
                s=session()
                fill(s,{'energy'})
                before=s.mood_assessment()
                compare(s,energy=value)
                after=s.mood_assessment()
                r=after['menstrual_differentiation']
                self.assertIs(r['premenstrual_exacerbation_pattern'],expected)
                self.assertEqual(after['primary'],before['primary'])
                self.assertEqual(clinical_findings(after['criteria']),clinical_findings(before['criteria']))
                self.assertFalse(r['establishes_underlying_disorder'])
                self.assertTrue(scope_answered(s.answers,'PM_COMPARE',s.mood_route_version))
                if expected is True:
                    self.assertEqual(r['status'],'premenstrual_exacerbation_pattern')
                if value in {'PERSISTENT_NO_WORSENING','SEPARATE_EPISODES'}:
                    self.assertIn('underlying_disorder_review',[r['pathway'] for r in r['routes']])

    def test_existing_bipolar_assessment_is_preserved_but_independence_is_not_inferred(self):
        for relation in ('INDEPENDENT','CONFINED','UNSURE','NO_TIMING'):
            with self.subTest(relation=relation):
                s=assessed_session()
                s.mood_route_version=CURRENT_MOOD_ROUTE
                s.store_normalized_answer('PM00',normalized='YES',evidence='Yes')
                complete_timing(s)
                before=s.mood_assessment()
                original=deepcopy(s.answers)
                self.assertIn('PM_ACT_REL',question_route(s.answers,s.mood_route_version))
                compare(s)
                compare(s,'PM_ACT_REL',relation)
                if comparison_form('PM_DEP_REL',s.answers,s.mood_route_version):
                    compare(s,'PM_DEP_REL','INDEPENDENT')
                after=s.mood_assessment()
                r=after['menstrual_differentiation']
                self.assertEqual(after['primary'],before['primary'])
                self.assertEqual(clinical_findings(after['criteria']),clinical_findings(before['criteria']))
                self.assertEqual(after['episode_exclusions'],before['episode_exclusions'])
                self.assertEqual({q:s.answers[q] for q in original},original)
                row=next(p for p in r['period_relations'] if p['id']=='activation')
                self.assertEqual(row['value'],relation)
                self.assertIs(row['independent'],True if relation=='INDEPENDENT' else False if relation=='CONFINED' else None)
                self.assertEqual(r['status'],'bipolar_pathway' if relation=='INDEPENDENT' else 'episode_cycle_relation_requires_review')
                self.assertTrue(scope_answered(s.answers,'PM_ACT_REL',s.mood_route_version))

    def test_depressive_and_chronic_comparisons_reuse_eligibility_and_do_not_assign_pdd(self):
        s=session(chronic=True)
        fill(s,{'energy'},episode='PRESENT')
        self.assertIn('PM_CHRONIC_REL',question_route(s.answers,s.mood_route_version))
        self.assertIn('PM_DEP_REL',question_route(s.answers,s.mood_route_version))
        before=s.mood_assessment()
        compare(s)
        compare(s,'PM_CHRONIC_REL','INDEPENDENT')
        compare(s,'PM_DEP_REL','INDEPENDENT')
        r=result(s)
        self.assertIn('MDD_PDD',[route['pathway'] for route in r['routes']])
        self.assertEqual(clinical_findings(s.mood_assessment()['pdd_assessment']),clinical_findings(before['pdd_assessment']))
        self.assertFalse(r['establishes_underlying_disorder'])
        s.store_normalized_answer('PDD02',normalized='1 month',evidence='1 month',raw='1 month')
        self.assertNotIn('PM_CHRONIC_REL',question_route(s.answers,s.mood_route_version))

    def test_unknown_and_changed_parent_remain_unresolved_without_rewriting_old_evidence(self):
        s=session()
        fill(s,{'energy'})
        compare(s,energy='UNSURE')
        old=deepcopy(s.answers['PM_COMPARE'])
        self.assertTrue(scope_answered(s.answers,'PM_COMPARE',s.mood_route_version))
        self.assertIsNone(result(s)['outside_window_symptoms'])
        answer(s,'D03',menstrual='PERSISTS',episode='ABSENT')
        self.assertFalse(scope_answered(s.answers,'PM_COMPARE',s.mood_route_version))
        self.assertEqual(s.answers['PM_COMPARE'],old)
        self.assertTrue(next(r for r in result(s)['symptom_comparisons'] if r['id']=='energy')['stale'])
        compare(s)
        select(s,'PM01','WORSEN_FINAL_WEEK')
        self.assertFalse(scope_answered(s.answers,'PM_COMPARE',s.mood_route_version))

    def test_period_edit_invalidates_only_its_saved_comparison(self):
        s=assessed_session()
        s.mood_route_version=CURRENT_MOOD_ROUTE
        s.store_normalized_answer('PM00',normalized='YES',evidence='Yes')
        complete_timing(s)
        compare(s)
        compare(s,'PM_ACT_REL','INDEPENDENT')
        before=parent_hash(s.answers,'PM_ACT_REL')
        s.answers['B23']['evidence']='Changed assessed activation period description'
        self.assertNotEqual(parent_hash(s.answers,'PM_ACT_REL'),before)
        self.assertFalse(scope_answered(s.answers,'PM_ACT_REL',s.mood_route_version))
        self.assertTrue(scope_answered(s.answers,'PM_COMPARE',s.mood_route_version))
        self.assertIsNone(next(p for p in result(s)['period_relations'] if p['id']=='activation')['independent'])

    def test_saved_cycle_evidence_matches_cds_and_packet(self):
        s=session()
        fill(s,{'energy'})
        compare(s,energy='PERSISTENT_WORSENING')
        r=result(s)
        restored=session_from_record(_record(s))
        self.assertEqual(result(restored),r)
        self.assertEqual(cds_from_session(restored)['menstrual_differentiation'],r)
        packet=build_doctor_packet(restored)
        self.assertEqual(packet['menstrual_differentiation'],r)
        self.assertIn('Menstrual relationship',packet_markdown(packet))

    def test_typed_claim_requires_exact_whole_cycle_quote_and_current_field(self):
        s=session()
        fill(s,{'energy'})
        form=comparison_form('PM_COMPARE',s.answers,s.mood_route_version)
        for quote in ('My fatigue is minimal after my period.','Yes','Minimal improvement for fatigue throughout the rest of my cycle.',
                      'Fatigue is not only before my period, it persists throughout the rest of my cycle.',
                      'Fatigue is never absent throughout the rest of my cycle.',
                      'Fatigue is severe throughout the rest of my cycle, but my mood is minimal.'):
            findings={'energy':{'value':'CLEAR','evidence':quote},'invented':{'value':'CLEAR','evidence':quote}}
            parsed=validate_findings(form,findings,quote)
            self.assertEqual(parsed['energy']['value'],'UNSURE')
            self.assertNotIn('invented',parsed)
        quote='My fatigue is clinically important throughout the rest of my cycle and worse premenstrually.'
        parsed=validate_findings(form,{'energy':{'value':'PERSISTENT_WORSENING','evidence':quote}},quote)
        self.assertEqual(parsed['energy']['value'],'PERSISTENT_WORSENING')
        self.assertEqual(validate_findings(form,{'energy':{'value':'PERSISTENT_WORSENING','evidence':quote}},'Something else')['energy']['value'],'UNSURE')

    def test_explicit_existing_period_relation_can_be_reused_but_history_cannot(self):
        s=session()
        fill(s,episode='PRESENT')
        self.assertIsNotNone(comparison_form('PM_DEP_REL',s.answers,s.mood_route_version))
        s.answers['D19']['evidence']='That depressive episode also occurred outside the menstrual symptom window.'
        self.assertIsNone(comparison_form('PM_DEP_REL',s.answers,s.mood_route_version))
        self.assertTrue(next(p for p in result(s)['period_relations'] if p['id']=='depression')['independent'])

    def test_stale_period_answer_does_not_hide_explicit_current_source(self):
        s=session()
        fill(s,episode='PRESENT')
        compare(s,'PM_DEP_REL','UNSURE')
        s.answers['D19']['evidence']='The depressive episode also occurred outside the menstrual symptom window.'
        self.assertIsNone(comparison_form('PM_DEP_REL',s.answers,s.mood_route_version))
        row=next(p for p in result(s)['period_relations'] if p['id']=='depression')
        self.assertTrue(row['independent'])
        self.assertEqual(row['sources'][0]['question_id'],'D19')

    def test_malformed_model_fields_remain_unknown(self):
        s=session()
        fill(s,{'energy'})
        form=comparison_form('PM_COMPARE',s.answers,s.mood_route_version)
        for item in ('wrong shape',{'value':[],'evidence':'quote'},None):
            self.assertEqual(validate_findings(form,{'energy':item},'quote')['energy']['value'],'UNSURE')

    def test_conflicting_whole_cycle_sources_stay_unresolved(self):
        s=session()
        fill(s,{'energy'})
        compare(s,energy='PERSISTENT_WORSENING')
        # Existing source evidence becomes explicit without changing its saved option.
        s.answers['D03']['menstrual_symptoms']['energy']['evidence']='Fatigue is minimal throughout the rest of my cycle.'
        # Bind comparison to this current parent to exercise contradictory current evidence.
        s.answers['PM_COMPARE']['menstrual_comparison_context_hash']=parent_hash(s.answers,'PM_COMPARE')
        r=result(s)
        row=next(row for row in r['symptom_comparisons'] if row['id']=='energy')
        self.assertTrue(row['conflict'])
        self.assertEqual(row['value'],'UNSURE')
        self.assertIsNone(r['premenstrual_exacerbation_pattern'])


class MenstrualComparisonNormalizerTests(unittest.IsolatedAsyncioTestCase):
    async def test_selected_comparisons_need_no_model_and_have_per_field_enums(self):
        s=session()
        fill(s,{'energy'})
        form=period_answer_form('PM_COMPARE',s.answers,s.mood_route_version,s.patient_age)
        spec=get_question_spec('PM_COMPARE').model_copy(update={'text':form['question'],'metadata':{'period_form':form}})
        raw=serialize_form(form,{f['id']:'PERSISTENT_WORSENING' if f['id']=='energy' else 'CLEAR' for f in form['fields']})
        client=MagicMock()
        client.chat_json=AsyncMock(side_effect=AssertionError('Selections are deterministic'))
        parsed=await normalize_answer(spec,raw,client)
        self.assertEqual(parsed['menstrual_comparison']['energy']['value'],'PERSISTENT_WORSENING')
        schema=build_normalize_json_schema(spec)['schema']
        self.assertIn('menstrual_comparison',schema['required'])
        self.assertEqual(set(schema['properties']['menstrual_comparison']['properties']),{f['id'] for f in form['fields']})
        client.chat_json.assert_not_called()

    async def test_typed_comparison_is_scoped_and_cannot_write_disorder_answers(self):
        s=session()
        fill(s,{'energy'})
        s.current_qid='PM_COMPARE'
        original=deepcopy(s.answers)
        quote='My fatigue is clinically important throughout the rest of my cycle and worse premenstrually.'
        client=MagicMock()
        client.chat_json=AsyncMock(return_value={'normalized':'PRESENT','evidence':quote,
            'menstrual_comparison':{'energy':{'value':'PERSISTENT_WORSENING','evidence':quote},
                'activation':{'value':'INDEPENDENT','evidence':quote}},
            'D03':{'normalized':'PRESENT','evidence':quote}})
        await _normalize_current_only(client,s,quote)
        self.assertEqual(s.answers['PM_COMPARE']['value'],'RECORDED')
        self.assertEqual(s.answers['PM_COMPARE']['menstrual_comparison']['energy']['value'],'PERSISTENT_WORSENING')
        self.assertNotIn('activation',s.answers['PM_COMPARE']['menstrual_comparison'])
        self.assertEqual({q:s.answers[q] for q in original},original)
        self.assertTrue(result(s)['premenstrual_exacerbation_pattern'])


if __name__=='__main__':
    unittest.main()
