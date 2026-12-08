"""Current full mania precedence without erasing other period or PMDD evidence."""
from copy import deepcopy
import unittest

from karma.episode_timing import derive_episode_classification
from karma.causality import scoped_evidence_hash
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import PMDD_EXCLUSIONS_ROUTE
from karma.mood_rules import ASSESSMENT_VERSION
from karma.notes import _record,session_from_record
from karma.packet import build_doctor_packet
from tests.test_mood_episode_fixes import mania_session
from tests import test_live_pathway_api as live


def both_current(**changes):
    return mania_session(B23='CURRENT',D21='CURRENT',D01='PRESENT',D02='PRESENT',**changes)


class CurrentManiaPriorityTests(unittest.TestCase):
    def test_qualifying_current_mania_is_selected_with_current_past_or_unknown_depression(self):
        bundle={'mde':{'symptom_met':True},'mania':{'met':True},'hypomania':{'met':False}}
        for timing in ('CURRENT','PAST','UNSURE',None):
            with self.subTest(depression=timing):
                features={'activation_period_timing':'CURRENT','depressive_period_timing':timing}
                before=(deepcopy(features),deepcopy(bundle))
                result=derive_episode_classification(features,bundle)
                self.assertEqual((result['type'],result['temporal_status']),('manic','current'))
                self.assertEqual((features,bundle),before)

    def test_lifetime_screen_alone_and_concurrent_hypomania_do_not_get_mania_priority(self):
        for mania,hypomania,timing in ((False,False,'CURRENT'),(False,True,'CURRENT'),(True,False,'UNSURE'),(True,False,None)):
            bundle={'mde':{'symptom_met':True},'mania':{'met':mania},'hypomania':{'met':hypomania}}
            result=derive_episode_classification({'lifetime_mania_period_identified':'YES','activation_period_timing':timing,'depressive_period_timing':'CURRENT'},bundle)
            self.assertNotEqual(result['type'],'manic')
            if hypomania or mania:
                self.assertEqual(result['temporal_status'],'unresolved')
            else:
                self.assertEqual(result['type'],'depressed')

    def test_depression_anxiety_does_not_become_an_activation_specifier(self):
        s=both_current(**{f'A0{i}_DEP':'PRESENT' for i in range(1,6)})
        report=s.mood_assessment()
        self.assertEqual(report['anxious_distress']['episode_scope'],'assessed_activation')
        self.assertEqual(report['anxious_distress']['confirmed_count'],0)
        self.assertNotEqual(report['anxious_distress']['status'],'supported')
        self.assertEqual(report['mixed_features']['confirmed_count'],0)
        self.assertNotEqual(report['mixed_features']['status'],'supported')
        self.assertTrue(report['criteria']['major_depressive_episode']['symptom_met'])
        self.assertNotIn('REM01',s.required_ids())
        self.assertNotIn('D22',s.required_ids())

    def test_new_specifier_scope_keeps_previously_captured_depression_answers(self):
        s=mania_session(B23='PAST',D21='CURRENT',D01='PRESENT',D02='PRESENT',A01_DEP='PRESENT',A02_DEP='PRESENT')
        before=deepcopy({q:p for q,p in s.answers.items() if q.endswith('_DEP')})
        self.assertEqual(s.mood_assessment()['anxious_distress']['episode_scope'],'assessed_depression')
        s.store_normalized_answer('B23',normalized='CURRENT',raw='Still happening',evidence='Still happening')
        report=s.mood_assessment()
        self.assertEqual(report['episode_classification']['type'],'manic')
        self.assertEqual(report['anxious_distress']['episode_scope'],'assessed_activation')
        self.assertEqual({q:s.answers[q] for q in before},before)

    def test_activation_causal_alternative_still_holds_primary_bipolar_label(self):
        s=both_current();s.store_normalized_answer('MED01_ACT',normalized='YES',raw='Yes',evidence='Yes')
        s.causality_reviews.setdefault('assessed_activation',{})['medication']={'source':'clinician','clinician_id':'doctor',
            'episode_scope':'assessed_activation','decision':'LIKELY','rationale':'Reviewed the selected activation period and medication timeline.',
            'evidence_hash':scoped_evidence_hash(s.answers,'assessed_activation')}
        r=s.mood_assessment()
        self.assertEqual(r['primary'],'Causality hold')
        self.assertEqual(r['episode_classification']['type'],'manic')
        self.assertTrue(r['episode_exclusions']['assessed_activation']['blocks_primary_mood_diagnosis'])

    def test_saved_reports_refresh_without_rewriting_answers_or_clinician_history(self):
        s=both_current();s.finalize_diagnosis();s.complete=True
        s.causality_reviews['_history']=[{'source':'clinician','rationale':'Original review retained','clinician_id':'doctor'}]
        record=_record(s)
        record['diagnosis_report']['assessment_version']='before_current_mania_priority'
        record['diagnosis_report']['episode_classification'].update(type='not_yet_determined',temporal_status='unresolved')
        record['patient_summary']='Stale summary';answers=deepcopy(record['answers']);reviews=deepcopy(record['causality_reviews'])
        restored=session_from_record(record)
        self.assertEqual(restored.diagnosis_report['assessment_version'],ASSESSMENT_VERSION)
        self.assertEqual(restored.diagnosis_report['episode_classification']['type'],'manic')
        self.assertEqual(restored.answers,answers)
        self.assertEqual(restored.causality_reviews,reviews)
        self.assertNotEqual(restored.patient_summary,'Stale summary')
        self.assertEqual(cds_from_session(restored)['episode_classification']['type'],'manic')
        self.assertEqual(build_doctor_packet(restored)['episode_classification']['type'],'manic')


class CurrentManiaPriorityApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_both_current_selects_activation_followups_through_live_intake_and_resume(self):
        values=live.interview_values(B26='YES',B27='YES',B03=14,B20='PRESENT',B23='CURRENT',D21='CURRENT',
            A01_ACT='PRESENT',A02_ACT='PRESENT',MX01_ACT='YES',MX_D01_ACT='PRESENT',MX_D02_ACT='PRESENT',MX_D03_ACT='PRESENT')
        result=await live.LivePathwayApiTests().run_interview(values,'Bipolar I',resume_on_question='A01_ACT',
            mood_route_version=PMDD_EXCLUSIONS_ROUTE)
        self.assertTrue(result['resumed'])
        report=result['report'];ids=[s['id'] for s in result['steps']]
        self.assertEqual(report['episode_classification']['type'],'manic')
        self.assertEqual(report['episode_classification']['temporal_status'],'current')
        self.assertEqual(report['anxious_distress']['status'],'supported')
        self.assertEqual(report['mixed_features']['status'],'supported')
        self.assertTrue(report['criteria']['major_depressive_episode']['symptom_met'])
        self.assertTrue(report['criteria']['manic_episode']['met'])
        self.assertIn('A01_ACT',ids);self.assertIn('MX01_ACT',ids)
        self.assertNotIn('A01_DEP',ids);self.assertNotIn('MX01_DEP',ids);self.assertNotIn('REM01',ids)
        self.assertEqual(result['record_cds']['episode_classification']['type'],'manic')
        self.assertEqual(result['packet']['episode_classification']['type'],'manic')
        self.assertIn('anxious distress',result['patient_summary'])
        self.assertIn('mixed features',result['patient_summary'])

    async def test_current_mania_with_pmdd_context_keeps_menstrual_evidence_independent(self):
        values=live.interview_values(B26='YES',B27='YES',B03=14,B20='PRESENT',B23='CURRENT',D21='CURRENT',
            PM00='YES',PM01='YES',PM02='YES',PM03='YES',PM04='YES')
        values['__menstrual']={d:'CYCLICAL' for d in ('lability','energy','sleep','appetite','physical')}
        values['__menstrual_impact']={'distress':'YES'}
        values['__cycle_relations']={'PM_ACT_REL':'NO_TIMING','PM_DEP_REL':'NO_TIMING'}
        result=await live.LivePathwayApiTests().run_interview(values,'Bipolar I',resume_on_form='PM_COMPARE')
        self.assertTrue(result['resumed'])
        report=result['report']
        self.assertEqual(report['episode_classification']['type'],'manic')
        self.assertEqual(report['pmdd_assessment']['symptom_count'],5)
        self.assertFalse(report['pmdd_assessment']['retrospective_pattern_supported'])
        self.assertFalse(report['pmdd_assessment']['diagnosis_established'])
        self.assertEqual(report['pmdd_assessment']['prospective_support']['state'],'unresolved')
        self.assertIsNone(report['anxious_distress'])
