"""Independent shared contexts, grouped counts, branching and saved evidence."""
from copy import deepcopy
from itertools import product
import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.chronic_features import period_answer_form, parse_form_reply, serialize_form
from karma.clinical import cds_from_session
from karma.interviewer import _normalize_current_only
from karma.menstrual_symptoms import DOMAINS, assess_symptoms, context_hash, domains_for, sources
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PMDD_TIMING_ROUTE, is_answered, get_question_spec
from karma.normalizer import build_normalize_json_schema, normalize_answer, parse_normalize_payload
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from tests.test_menstrual_timing import timing_session, complete_timing, select
from tests.test_mdd_course import mdd_session
from tests.test_chronic_features import chronic_session


def session(chronic=False):
    s=chronic_session() if chronic else mdd_session(E04='NO')
    s.mood_route_version=CURRENT_MOOD_ROUTE
    s.store_normalized_answer('PM00',normalized='YES',evidence='Yes',raw='Yes')
    complete_timing(s)
    return s


def answer(s,qid,menstrual='ABSENT',episode='PRESENT',chronic='ABSENT',**overrides):
    form=period_answer_form(qid,s.answers,s.mood_route_version,s.patient_age)
    if not form:
        raise AssertionError(qid)
    choices={}
    for field in form['fields']:
        if field.get('scope')=='premenstrual':
            choices[field['id']]=overrides.get(field['domain'],menstrual)
        elif field['id']=='episode':
            choices[field['id']]=next(o['value'] for o in field['options'] if o['episode_value']==episode)
        else:
            choices[field['id']]=chronic
    raw=serialize_form(form,choices)
    result=parse_form_reply(form,raw)
    s.store_normalized_answer(qid,normalized=result['normalized'],evidence=result['evidence'],raw=raw,
        asked=form['question'],details=result.get('details'),chronic_features=result.get('chronic_features'),
        menstrual_symptoms=result.get('menstrual_symptoms'))
    return form,raw


def fill(s,positive=(),uncertain=(),episode='ABSENT'):
    for qid in ('D01','D02','D03','D04','D10','D12','PM05','PM06','PM07','PM_REVIEW'):
        if qid=='PM_REVIEW' and not domains_for(qid,s.answers):
            continue
        overrides={d:'CYCLICAL' if d in positive else 'UNCERTAIN' if d in uncertain else 'ABSENT' for d in DOMAINS}
        if period_answer_form(qid,s.answers,s.mood_route_version,s.patient_age):
            answer(s,qid,episode=episode,**overrides)


class MenstrualSymptomTests(unittest.TestCase):
    def test_shared_fields_do_not_require_a_chronic_pattern_or_mde(self):
        s=session()
        self.assertEqual(s.answers['PDD01']['value'],'NO')
        for qid in ('D01','D02','D03','D04','D10','D12','B16','A01_DEP','A01_ACT'):
            form=period_answer_form(qid,s.answers,s.mood_route_version,30)
            self.assertEqual(form['kind'],'shared_symptoms')
            self.assertTrue(any(f.get('scope')=='premenstrual' for f in form['fields']))
        # No bipolar or identified anxiety episode is needed for the focused scope turn.
        fill(s,positive={'depressed_mood','energy','sleep','appetite','physical'})
        result=s.mood_assessment()
        self.assertEqual(result['menstrual_symptoms']['confirmed_count'],5)
        self.assertEqual(result['menstrual_symptoms']['status'],'met')
        self.assertFalse(result['criteria']['major_depressive_episode']['symptom_met'])
        self.assertFalse(result['menstrual_symptoms']['establishes_pmdd'])

    def test_three_context_state_matrix_keeps_counts_independent(self):
        for episode,chronic,menstrual in product(('PRESENT','ABSENT'),('PRESENT','ABSENT'),('CYCLICAL','ABSENT')):
            with self.subTest(episode=episode,chronic=chronic,menstrual=menstrual):
                s=session(chronic=True)
                form,_=answer(s,'D03',menstrual,episode,chronic)
                self.assertEqual([f['id'] for f in form['fields']],['episode','energy','menstrual_energy'])
                r=s.mood_assessment()
                self.assertEqual(r['features']['low_energy'],episode)
                self.assertEqual(next(d for d in r['chronic_mood']['associated_features']['domains'] if d['id']=='energy')['state'],chronic.lower())
                expected='present' if menstrual=='CYCLICAL' else 'absent'
                self.assertEqual(next(d for d in r['menstrual_symptoms']['domains'] if d['id']=='energy')['state'],expected)

    def test_threshold_boundaries_unknown_bounds_and_core_requirement(self):
        cases=[({'energy','sleep','appetite','interest'},set(),'not_met',4,0),
            ({'energy','sleep','appetite','interest','physical'},set(),'not_met',5,0),
            ({'depressed_mood','energy','sleep','appetite'},set(),'not_met',4,1),
            ({'depressed_mood','energy','sleep','appetite','interest'},set(),'met',5,1),
            ({'energy','sleep','appetite','interest'}, {'lability'},'unresolved',4,0),
            ({'depressed_mood','energy','sleep','appetite'}, {'physical'},'unresolved',4,1)]
        for positive,unknown,status,count,core in cases:
            with self.subTest(positive=positive,unknown=unknown):
                s=session()
                fill(s,positive,unknown)
                r=assess_symptoms(s.answers,s.mood_route_version)
                self.assertEqual((r['status'],r['confirmed_count'],r['core_count']),(status,count,core))
                self.assertEqual(len(r['domains']),11)
                self.assertEqual(r['possible_count'],count+len(unknown))

    def test_grouped_domains_cannot_be_inflated_by_duplicate_sources_or_other_mde_items(self):
        s=session()
        fill(s,{'depressed_mood','physical'})
        # An additional source for the same core domain still counts once.
        original=deepcopy(s.answers['D01']['menstrual_symptoms']['depressed_mood'])
        s.answers['PM_REVIEW']['menstrual_symptoms']['depressed_mood']=original
        for qid in ('D14','D16','D17','D18','D11'):
            s.answers[qid]={'value':'PRESENT','evidence':'Multiple complaints and symptoms'}
        r=assess_symptoms(s.answers,s.mood_route_version)
        self.assertEqual((r['confirmed_count'],r['core_count']),(2,1))
        self.assertEqual(sum(d['id']=='physical' for d in r['domains']),1)
        self.assertEqual(len(next(d for d in r['domains'] if d['id']=='depressed_mood')['evidence']),2)

    def test_preexisting_episode_positive_is_not_reused_without_explicit_context(self):
        s=session()
        self.assertEqual(assess_symptoms(s.answers,s.mood_route_version)['confirmed_count'],0)
        s.answers['B16']={'value':'PRESENT','evidence':'Marked irritability in the final week before my period during the previous year; minimal after my period.'}
        self.assertEqual(sources(s.answers,'irritability')[0]['basis'],'explicit_existing_quote')
        self.assertNotIn('irritability',domains_for('PM_REVIEW',s.answers))
        s.answers['B23']={'value':'PAST'}
        s.answers['B16']['evidence']='Marked irritability in the final week before my period.'
        self.assertFalse(sources(s.answers,'irritability'))
        self.assertIn('irritability',domains_for('PM_REVIEW',s.answers))

    def test_explicit_negative_scope_is_reused_and_conflicting_sources_stay_uncertain(self):
        s=session()
        s.answers['D03']={'value':'ABSENT','evidence':'No fatigue in the final week before my period.'}
        self.assertEqual(sources(s.answers,'energy')[0]['value'],'ABSENT')
        self.assertNotIn('energy',domains_for('PM_REVIEW',s.answers))
        fill(s,{'depressed_mood'})
        original=deepcopy(s.answers['D01']['menstrual_symptoms']['depressed_mood'])
        s.answers['PM_REVIEW']['menstrual_symptoms']['depressed_mood']={**original,'value':'ABSENT'}
        r=assess_symptoms(s.answers,s.mood_route_version)
        self.assertIn('depressed_mood',r['conflicts'])
        self.assertEqual(r['confirmed_count'],0)
        self.assertEqual(next(d for d in r['domains'] if d['id']=='depressed_mood')['state'],'uncertain')

    def test_direction_details_and_appetite_cravings_stay_in_their_own_context(self):
        s=session()
        for qid in ('D03','D04','D10'):
            answer(s,qid,'CYCLICAL',episode='ABSENT')
            self.assertEqual(s.answers[qid]['value'],'ABSENT')
        self.assertIn('specific food cravings',s.answers['D10']['menstrual_symptoms']['appetite']['evidence'])
        self.assertEqual(s.answers['D04']['details']['sleep_direction']['value'],'UNCHANGED')
        self.assertNotIn('D04_DETAILS',s.required_ids())
        self.assertNotIn('D10_DIRECTION',s.required_ids())

    def test_timing_edits_preserve_episode_and_chronic_evidence_and_reopen_only_missing_scope(self):
        s=session(chronic=True)
        answer(s,'D03','CYCLICAL',episode='PRESENT',chronic='PRESENT')
        before=deepcopy(s.answers['D03'])
        select(s,'PM01','WORSEN_FINAL_WEEK')
        self.assertEqual(s.answers['D03'],before)
        self.assertTrue(is_answered(s.answers,'D03'))
        self.assertIn('energy',domains_for('PM_REVIEW',s.answers))
        r=s.mood_assessment()
        self.assertEqual(r['features']['low_energy'],'PRESENT')
        self.assertEqual(next(d for d in r['chronic_mood']['associated_features']['domains'] if d['id']=='energy')['state'],'present')
        self.assertTrue(next(d for d in r['menstrual_symptoms']['domains'] if d['id']=='energy')['stale'])
        self.assertEqual(r['menstrual_symptoms']['confirmed_count'],0)

    def test_options_follow_reported_postmenstrual_context(self):
        s=session()
        form=period_answer_form('D03',s.answers,s.mood_route_version)
        label=next(o['label'] for o in form['fields'][-1]['options'] if o['value']=='CYCLICAL')
        self.assertIn('pattern I described',label)
        select(s,'PM03','MILDER_BUT_SIGNIFICANT')
        changed=period_answer_form('D03',s.answers,s.mood_route_version)
        self.assertNotEqual(form['context_hash'],changed['context_hash'])
        self.assertIn('becomes minimal or absent',next(o['label'] for o in changed['fields'][-1]['options'] if o['value']=='CYCLICAL'))

    def test_save_reload_report_packet_and_conflicts_preserve_each_source(self):
        s=session(chronic=True)
        answer(s,'D03','PERSISTS',chronic='PRESENT')
        for qid in ('D01','D02','D04','D10','D12','PM05','PM06','PM07','PM_REVIEW'):
            if qid=='PM_REVIEW' and not domains_for(qid,s.answers):
                continue
            answer(s,qid,'CYCLICAL')
        r=s.mood_assessment()['menstrual_symptoms']
        self.assertIn('energy',r['conflicts'])
        restored=session_from_record(_record(s))
        self.assertEqual(restored.answers['D03']['menstrual_symptoms'],s.answers['D03']['menstrual_symptoms'])
        self.assertEqual(restored.mood_assessment()['menstrual_symptoms'],r)
        self.assertEqual(cds_from_session(restored)['menstrual_symptoms'],r)
        self.assertEqual(build_doctor_packet(restored)['menstrual_symptoms'],r)
        self.assertIn('Premenstrual symptom domains',packet_markdown(build_doctor_packet(restored)))

    def test_old_timing_route_keeps_original_questions_and_no_new_counts(self):
        s=session()
        s.mood_route_version=PMDD_TIMING_ROUTE
        self.assertIsNone(period_answer_form('D03',s.answers,s.mood_route_version))
        self.assertFalse({'PM05','PM06','PM07','PM_REVIEW'} & set(s.required_ids()))
        self.assertEqual(assess_symptoms(s.answers,s.mood_route_version)['status'],'not_applicable')


class SharedMenstrualNormalizerTests(unittest.IsolatedAsyncioTestCase):
    async def test_three_context_form_buttons_and_schema(self):
        s=session(chronic=True)
        form=period_answer_form('D03',s.answers,s.mood_route_version,30)
        text=serialize_form(form,{'episode':'NORMAL','energy':'PRESENT','menstrual_energy':'CYCLICAL'})
        spec=get_question_spec('D03').model_copy(update={'text':form['question'],'metadata':{'period_form':form}})
        client=MagicMock()
        client.chat_json=AsyncMock(side_effect=AssertionError('Button replies are deterministic'))
        r=await normalize_answer(spec,text,client)
        self.assertEqual(r['normalized'],'ABSENT')
        self.assertEqual(r['chronic_features']['energy']['state'],'PRESENT')
        self.assertEqual(r['menstrual_symptoms']['energy']['value'],'CYCLICAL')
        schema=build_normalize_json_schema(spec)['schema']
        self.assertEqual(set(schema['properties']['menstrual_symptoms']['properties']),{'energy'})
        self.assertIn('chronic_features',schema['required'])
        client.chat_json.assert_not_called()

    async def test_typed_menstrual_only_evidence_does_not_become_episode_or_other_domain(self):
        s=session()
        s.current_qid='D03'
        reply='In the final week before my period I have fatigue, minimal after my period.'
        client=MagicMock()
        client.chat_json=AsyncMock(return_value={'normalized':'PRESENT','evidence':reply,
            'menstrual_symptoms':{'energy':{'value':'CYCLICAL','evidence':reply},
                'lability':{'value':'CYCLICAL','evidence':reply}}})
        await _normalize_current_only(client,s,reply)
        self.assertEqual(s.answers['D03']['value'],'UNCERTAIN')
        self.assertEqual(s.answers['D03']['menstrual_symptoms']['energy']['value'],'CYCLICAL')
        self.assertEqual(set(s.answers['D03']['menstrual_symptoms']),{'energy'})
        self.assertNotIn('PM05',s.answers)

    async def test_single_menstrual_question_supplies_scope_but_not_unreported_clearance(self):
        s=session()
        form=period_answer_form('PM05',s.answers,s.mood_route_version)
        self.assertIn('marked mood swings',form['question'])
        spec=get_question_spec('PM05').model_copy(update={'text':form['question'],'metadata':{'period_form':form}})
        r=parse_normalize_payload(spec,{'normalized':'PRESENT','evidence':'Yes',
            'menstrual_symptoms':{'lability':{'value':'CYCLICAL','evidence':'Yes'}}},'Yes')
        self.assertEqual(r['normalized'],'PRESENT')
        self.assertEqual(r['menstrual_symptoms']['lability']['value'],'AFTER_UNCLEAR')

    async def test_mild_unscoped_or_unquoted_affect_cannot_be_confirmed(self):
        s=session()
        form=period_answer_form('PM05',s.answers,s.mood_route_version)
        spec=get_question_spec('PM05').model_copy(update={'metadata':{'period_form':form}})
        for reply,quote in [('Mild mood swings in the final week before my period.','Mild mood swings in the final week before my period.'),
                            ('Mood changes.','Mood changes.'),('Yes','invented quote')]:
            r=parse_normalize_payload(spec,{'normalized':'PRESENT','evidence':reply,
                'menstrual_symptoms':{'lability':{'value':'CYCLICAL','evidence':quote}}},reply)
            self.assertEqual(r['normalized'],'UNCERTAIN')
            self.assertEqual(r['menstrual_symptoms']['lability']['value'],'UNCERTAIN')
