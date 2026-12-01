"""Independent PMDD certainty, consolidated formulations and saved evidence."""
from copy import deepcopy
import unittest

from karma.clinical import cds_from_session, simple_impression
from karma.mood_mvp_questions import PMDD_IMPACT_ROUTE, PMDD_DIFFERENTIATION_ROUTE
from karma.mood_rules import ASSESSMENT_VERSION
from karma.notes import _record, session_from_record, _patient_provisional, build_patient_journal_fallback
from karma.packet import build_doctor_packet, packet_markdown
from karma.session import Session
from tests.test_menstrual_symptoms import session, fill, answer as symptom_answer
from tests.test_menstrual_impact import answer as impact_answer
from tests.test_menstrual_timing import select, complete_timing
from tests.test_menstrual_differentiation import compare, clinical_findings
from tests.test_episode_causality_psychosis import assessed_session

POSITIVE={'lability','energy','sleep','appetite','physical'}


def candidate(positive=POSITIVE,episode='ABSENT',impact='YES'):
    s=session()
    s.mood_route_version=PMDD_DIFFERENTIATION_ROUTE
    fill(s,positive,episode=episode)
    impact_answer(s,'F07','NONE_OR_MINIMAL')
    impact_answer(s,'F08',impact)
    compare(s)
    if episode=='PRESENT':
        compare(s,'PM_DEP_REL','INDEPENDENT')
    return s


def pmdd(s):
    return s.mood_assessment()['pmdd_assessment']


def states(s):
    return {r['id']:r['state'] for r in pmdd(s)['criteria']}


class PmddResultTests(unittest.TestCase):
    def test_supported_pattern_separates_interview_and_diagnostic_completion(self):
        s=candidate()
        self.assertIsNone(s.next_question_id())
        before=deepcopy(s.answers)
        r=s.finalize_diagnosis();p=r['pmdd_assessment']
        self.assertEqual(p['status'],'provisional_pattern_pending_confirmation')
        self.assertTrue(p['retrospective_pattern_supported'])
        self.assertEqual((p['symptom_count'],p['core_symptom_count']),(5,1))
        self.assertTrue(p['interview_complete'])
        for key in ('diagnostically_complete','diagnosis_established','diagnosis_confirmed'):
            self.assertFalse(p[key])
        self.assertIsNone(p['retrospective_support']['full_criteria_met'])
        self.assertEqual(p['clinician_review_status'],'pending')
        cycle_row=next(row for row in p['criteria'] if row['id']=='majority_of_cycles')
        self.assertEqual(cycle_row['evidence'][0]['reference_date'],s.answers['PM04']['menstrual_timing_reference_date'])
        self.assertEqual(states(s)['prospective_confirmation'],'not_assessed')
        self.assertEqual(states(s)['causal_exclusions'],'unresolved')
        self.assertEqual(r['primary'],'Criteria not established')
        self.assertEqual(r['consolidated_formulation']['selected_focus'],'PMDD_pattern')
        self.assertTrue(r['consolidated_formulation']['includes_menstrual_finding'])
        self.assertEqual(s.answers,before)
        self.assertFalse(r['diagnostic_completion']['PMDD_diagnostically_complete'])
        self.assertTrue(any(row['diagnosis']=='Premenstrual dysphoric disorder' and not row['criteria_established'] for row in r['differential']))
        self.assertTrue(any('two symptomatic cycles' in item for item in r['missing_information']))

    def test_mild_subthreshold_or_no_core_symptoms_never_become_pmdd(self):
        for positive,impact in (({'energy','sleep'},'YES'),(POSITIVE,'MILD'),({'energy','sleep','appetite','physical','interest'},'YES')):
            with self.subTest(positive=positive,impact=impact):
                s=candidate(positive,impact=impact)
                self.assertEqual(pmdd(s)['status'],'criteria_not_supported_for_assessed_pattern')
                self.assertFalse(pmdd(s)['retrospective_pattern_supported'])
                self.assertFalse(s.mood_assessment()['consolidated_formulation']['includes_menstrual_finding'])
                self.assertNotIn('suggest a provisional',_patient_provisional(s)['impression_sentence'])

    def test_each_failed_timing_requirement_prevents_pattern(self):
        for qid,code,key in (('PM01','OTHER_TIMING','premenstrual_onset'),('PM02','LATER','improvement_after_menses'),
                             ('PM03','MILDER_BUT_SIGNIFICANT','minimal_postmenstrual_symptoms'),('PM04','HALF_OR_FEWER','majority_of_cycles')):
            with self.subTest(qid=qid):
                s=candidate();select(s,qid,code)
                self.assertFalse(pmdd(s)['retrospective_pattern_supported'])
                self.assertEqual(states(s)[key],'not_met')

    def test_worsening_does_not_silently_establish_onset(self):
        s=candidate();select(s,'PM01','WORSEN_FINAL_WEEK')
        fill(s,POSITIVE)
        impact_answer(s,'F07','NONE_OR_MINIMAL');impact_answer(s,'F08','YES');compare(s)
        self.assertEqual(states(s)['premenstrual_onset'],'unresolved')
        self.assertEqual(pmdd(s)['status'],'insufficient_information')
        self.assertFalse(pmdd(s)['retrospective_pattern_supported'])

    def test_completed_unknowns_are_not_negative_or_diagnostically_complete(self):
        s=candidate();select(s,'PM04','UNSURE')
        fill(s,POSITIVE)
        compare(s,energy='UNSURE')
        self.assertIsNone(s.next_question_id())
        self.assertTrue(pmdd(s)['interview_complete'])
        self.assertEqual(states(s)['majority_of_cycles'],'unresolved')
        self.assertEqual(states(s)['not_merely_exacerbation'],'unresolved')
        self.assertEqual(pmdd(s)['status'],'insufficient_information')
        self.assertFalse(pmdd(s)['diagnostically_complete'])
        self.assertTrue(pmdd(s)['missing_information'])

    def test_missing_applicability_and_legacy_routes_remain_not_assessed(self):
        self.assertEqual(pmdd(Session())['status'],'not_assessed')
        s=session();s.store_normalized_answer('PM00',normalized='NO',evidence='No')
        self.assertEqual(pmdd(s)['status'],'not_applicable')
        self.assertFalse(pmdd(s)['applicable'])
        s=candidate();s.mood_route_version=PMDD_IMPACT_ROUTE
        self.assertEqual(pmdd(s)['status'],'not_assessed')
        self.assertEqual(pmdd(s)['criteria'],[])
        self.assertNotIn('PMDD_diagnosis_validated',s.mood_assessment()['diagnostic_completion'])
        self.assertEqual(pmdd(s)['missing_information'],[])

    def test_episode_exclusions_and_claimed_cycles_cannot_confirm_pmdd(self):
        s=candidate()
        s.answers['prospectiveTracking']={'value':{'confirmedSymptomaticCycles':2,'dailyRatingsShowCyclicalPattern':True}}
        r=s.mood_assessment();p=r['pmdd_assessment']
        self.assertEqual(p['prospective_support']['state'],'not_assessed')
        self.assertIsNone(p['prospective_support']['confirmed_symptomatic_cycles'])
        self.assertFalse(p['prospective_support']['prospectively_confirmed'])
        self.assertFalse(p['diagnosis_confirmed'])
        exclusion=next(row for row in p['criteria'] if row['id']=='causal_exclusions')
        self.assertEqual(exclusion['supporting_episode_evidence'],r['episode_exclusions'])
        self.assertEqual(exclusion['state'],'unresolved')

    def test_explicit_pme_preserves_primary_without_inventing_underlying_disorder(self):
        s=candidate();compare(s,energy='PERSISTENT_WORSENING')
        r=s.mood_assessment();p=r['pmdd_assessment']
        self.assertEqual(p['status'],'alternative_pathway_review')
        self.assertEqual(states(s)['not_merely_exacerbation'],'not_met')
        self.assertEqual(states(s)['minimal_postmenstrual_symptoms'],'unresolved')
        self.assertIn('postmenstrual_remission_vs_outside_persistence',p['conflicts'])
        self.assertFalse(p['retrospective_pattern_supported'])
        self.assertIn('premenstrual_exacerbation',[row['pathway'] for row in p['alternative_routes']])
        self.assertEqual(r['primary'],'Criteria not established')
        self.assertEqual(r['consolidated_formulation']['selected_focus'],'premenstrual_exacerbation_pattern')
        self.assertFalse(r['consolidated_formulation']['automatic_diagnosis'])

    def test_persistence_or_separate_episodes_without_worsening_do_not_create_pme(self):
        for value in ('PERSISTENT_NO_WORSENING','SEPARATE_EPISODES','PERSISTENT_UNCLEAR'):
            s=candidate();compare(s,energy=value);r=s.mood_assessment()
            self.assertEqual(r['pmdd_assessment']['status'],'alternative_pathway_review')
            self.assertIsNot(r['menstrual_differentiation']['premenstrual_exacerbation_pattern'],True)
            self.assertFalse(r['consolidated_formulation']['includes_menstrual_finding'])
            self.assertIn('underlying_disorder_review',[row['pathway'] for row in r['pmdd_assessment']['alternative_routes']])

    def test_mdd_and_pmdd_remain_separate_with_existing_labels(self):
        s=candidate(episode='PRESENT');r=s.mood_assessment()
        self.assertEqual(r['primary'],'MDD')
        self.assertTrue(r['pmdd_assessment']['retrospective_pattern_supported'])
        self.assertNotIn('PMDD',r['diagnosis_label'])
        self.assertEqual(r['consolidated_formulation']['selected_focus'],'existing_mood_assessment')
        self.assertIn('Separate menstrual assessment',r['consolidated_formulation']['summary'])
        self.assertEqual({row['id'] for row in r['consolidated_formulation']['assessments']},{'mood_episodes','PDD','adjustment','PMDD'})
        s.finalize_diagnosis()
        self.assertEqual(simple_impression(s)[0],r['consolidated_formulation']['summary'])
        self.assertIn('provisional premenstrual',_patient_provisional(s)['impression_sentence'])
        self.assertEqual(cds_from_session(s)['direction'],r['consolidated_formulation']['summary'])

    def test_bipolar_priority_and_separate_menstrual_assessment_are_retained(self):
        s=assessed_session();s.mood_route_version=session().mood_route_version
        s.store_normalized_answer('MX02_DEP',normalized='YES',evidence='A distinct activation period outside depression')
        s.store_normalized_answer('PM00',normalized='YES',evidence='Yes');complete_timing(s)
        fill(s,POSITIVE,episode='PRESENT')
        impact_answer(s,'F07','NONE_OR_MINIMAL');impact_answer(s,'F08','YES')
        before=s.mood_assessment()
        compare(s);compare(s,'PM_DEP_REL','INDEPENDENT');compare(s,'PM_ACT_REL','INDEPENDENT')
        r=s.mood_assessment()
        self.assertEqual(r['primary'],'Bipolar II')
        self.assertEqual(clinical_findings(r['criteria']),clinical_findings(before['criteria']))
        self.assertTrue(r['pmdd_assessment']['retrospective_pattern_supported'])
        self.assertIn('bipolar',[row['pathway'] for row in r['pmdd_assessment']['alternative_routes']])
        self.assertEqual(r['consolidated_formulation']['selected_focus'],'existing_mood_assessment')
        self.assertIn('Bipolar',r['consolidated_formulation']['summary'])
        self.assertNotIn('PMDD',r['labels'])

    def test_conflicting_symptom_course_requires_review(self):
        s=candidate();symptom_answer(s,'D03',menstrual='PERSISTS',episode='ABSENT');compare(s)
        p=pmdd(s)
        self.assertFalse(p['retrospective_pattern_supported'])
        self.assertIn('energy',p['conflicts'])
        self.assertEqual(states(s)['minimal_postmenstrual_symptoms'],'unresolved')
        self.assertTrue(any('Conflicting' in item for item in p['missing_information']))

    def test_saved_evidence_and_stale_answers_are_retained_without_upgrading(self):
        s=candidate();s.finalize_diagnosis();s.complete=True;r=s.mood_assessment()
        restored=session_from_record(_record(s))
        self.assertEqual(pmdd(restored),r['pmdd_assessment'])
        self.assertEqual(cds_from_session(restored)['pmdd_assessment'],r['pmdd_assessment'])
        packet=build_doctor_packet(restored)
        self.assertEqual(packet['pmdd_assessment'],r['pmdd_assessment'])
        self.assertEqual(packet['consolidated_formulation'],r['consolidated_formulation'])
        self.assertIn('## PMDD assessment',packet_markdown(packet))
        self.assertIn('## Consolidated formulation',packet_markdown(packet))
        quotes=[source['quote'] for row in pmdd(restored)['criteria'] for source in row['evidence']]
        self.assertTrue(any('significant' in quote.lower() for quote in quotes))
        previous=deepcopy(restored.answers['PM_COMPARE']);select(restored,'PM01','WORSEN_FINAL_WEEK')
        self.assertFalse(pmdd(restored)['retrospective_pattern_supported'])
        self.assertEqual(restored.answers['PM_COMPARE'],previous)
        self.assertTrue(any(source['stale'] for row in pmdd(restored)['criteria'] for source in row['evidence']))

    def test_assessment_upgrade_refreshes_cached_prose_without_rewriting_answers(self):
        s=candidate();s.complete=True;s.finalize_diagnosis();row=_record(s)
        row['diagnosis_report']['assessment_version']='before_pmdd_result'
        row['diagnosis_report'].pop('pmdd_assessment',None)
        row['patient_summary']='Old summary';row['patient_topic']='Old topic'
        original=deepcopy(row['answers']);restored=session_from_record(row)
        self.assertEqual(restored.diagnosis_report['assessment_version'],ASSESSMENT_VERSION)
        self.assertEqual(restored.answers,original)
        self.assertNotEqual(restored.patient_summary,'Old summary')
        self.assertTrue(restored.diagnosis_report['pmdd_assessment']['retrospective_pattern_supported'])
        topic,summary=build_patient_journal_fallback(restored)
        self.assertEqual(topic,'Premenstrual pattern review')
        self.assertIn('not a confirmed diagnosis',summary)
        self.assertNotIn('F32.81',summary)

    def test_existing_safety_priority_wins_over_menstrual_formulation(self):
        s=candidate();s.safety_disposition='urgent_stop';s.safety_triggered=True;s.safety_sr13_detail='no'
        s.finalize_diagnosis()
        self.assertEqual(s.diagnosis,'Safety urgent')
        self.assertEqual(_patient_provisional(s)['key'],'Safety urgent')
        self.assertNotIn('PMDD',_patient_provisional(s)['impression_sentence'])


if __name__=='__main__':
    unittest.main()
