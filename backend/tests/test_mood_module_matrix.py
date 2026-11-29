"""Finite exhaustive input partitions for the current mood rules.

These validate counts, scope isolation and gate boundaries; they do not validate
external model accuracy or replace clinician confirmation of diagnostic criteria.
"""
from itertools import product
import unittest
from karma.anxious_distress import derive_anxious_distress
from karma.mixed_features import derive_mixed_features
from karma.mood_mvp_questions import MDE_DOMAINS, MIXED_SYMPTOMS
from karma.mood_rules import features_from_answers, count_mde_domains, mde_gate_criteria, manic_gate_criteria, hypomanic_gate_criteria
from karma.episode_timing import derive_episode_classification, assessed_activation_episode
from build_feature_demo import base_values

STATES = ('PRESENT', 'ABSENT', 'UNCERTAIN', None)


class MoodModuleMatrixTests(unittest.TestCase):
    def test_all_2048_depressive_presence_combinations_count_domains_once(self):
        qids = list(dict.fromkeys(q for group in MDE_DOMAINS.values() for q in group))
        self.assertEqual(len(qids), 11)
        for bits in product((False,True), repeat=len(qids)):
            answers = dict(zip(qids, ('PRESENT' if b else 'ABSENT' for b in bits)))
            features = features_from_answers(answers)
            expected = sum(any(answers[q] == 'PRESENT' for q in group) for group in MDE_DOMAINS.values())
            self.assertEqual(count_mde_domains(features),expected,answers)
            features.update(depressive_symptoms_same_period='YES',depressive_episode_two_weeks='YES',functional_impairment='CLEAR_BUT_MANAGEABLE')
            result=mde_gate_criteria(features)
            self.assertEqual(result['symptom_met'],expected>=5 and (answers['D01']=='PRESENT' or answers['D02']=='PRESENT'),answers)

    def test_all_16_distress_impairment_states(self):
        features=features_from_answers(base_values())
        for functioning,distress in product(('NONE_OR_MINIMAL','CLEAR_BUT_MANAGEABLE','UNCERTAIN',None),('YES','NO','UNSURE',None)):
            result=mde_gate_criteria({**features,'functional_impairment':functioning,'depressive_distress':distress})
            expected=True if functioning=='CLEAR_BUT_MANAGEABLE' or distress=='YES' else False if functioning=='NONE_OR_MINIMAL' and distress=='NO' else None
            self.assertIs(result['distress_or_impairment'],expected,(functioning,distress))

    def test_all_1024_anxious_states_and_episode_scope_isolation(self):
        for states in product(STATES,repeat=5):
            answers={f'A0{i+1}_DEP':v for i,v in enumerate(states) if v is not None}
            # All activation anxiety positive must not leak into depression.
            answers.update({f'A0{i+1}_ACT':'PRESENT' for i in range(5)})
            report=derive_anxious_distress(answers,{'type':'depressed','temporal_status':'current'})
            present=states.count('PRESENT');possible=5-states.count('ABSENT')
            self.assertEqual(report['confirmed_count'],present)
            self.assertEqual(report['status'],'supported' if present>=2 else 'insufficient_evidence' if possible>=2 else 'not_supported')

    def test_all_61440_mixed_symptom_observability_states_and_no_lifetime_leakage(self):
        for suffix,scope in (('DEP','assessed_depression'),('ACT','assessed_activation')):
            qids=list(MIXED_SYMPTOMS[suffix])
            for states in product(STATES,repeat=len(qids)):
                for observable in ('YES','NO','UNSURE'):
                    answers={f'MX_{q}_{suffix}':v for q,v in zip(qids,states) if v is not None}
                    answers.update({q:'PRESENT' for q in qids})
                    answers.update({f'MX01_{suffix}':'YES',f'MX03_{suffix}':observable,'MX02_DEP':'NO'})
                    report=derive_mixed_features(answers,scope)
                    present=states.count('PRESENT');possible=len(states)-states.count('ABSENT')
                    expected='not_supported' if possible<3 or observable=='NO' else 'supported' if present>=3 and observable=='YES' else 'insufficient_evidence'
                    self.assertEqual(report['status'],expected,(suffix,states,observable))
                    self.assertEqual(report['confirmed_count'],present)

    def test_216_activation_duration_severity_observability_boundaries(self):
        features=features_from_answers(base_values())
        for days,hospital,psychosis,marked,observed in product((0,1,3,4,6,7,14,90,'UNSURE'),(False,True),(False,True),(False,True),('YES','NO','UNSURE')):
            f={**features,'activation_duration_days':days,'activation_hospitalization':'PRESENT' if hospital else 'ABSENT','activation_psychosis':'PRESENT' if psychosis else 'ABSENT','activation_marked_impairment':'PRESENT' if marked else 'ABSENT','activation_baseline_change':observed}
            mania=manic_gate_criteria(f);hypo=hypomanic_gate_criteria(f,require_functional_change=True)
            duration=days if isinstance(days,int) else 0
            self.assertEqual(mania['met'],observed=='YES' and (duration>=7 or hospital or psychosis) and (marked or hospital or psychosis),(days,hospital,psychosis,marked,observed))
            self.assertEqual(hypo['met'],observed=='YES' and duration>=4 and not(marked or hospital or psychosis))
            self.assertFalse(mania['met'] and hypo['met'])

    def test_past_mania_is_preserved_separately_from_unresolved_current_state(self):
        features={'activation_period_timing':'PAST'}
        bundle={'mde':{'symptom_met':False},'mania':{'met':True},'hypomania':{'met':False}}
        current=derive_episode_classification(features,bundle)
        historical=assessed_activation_episode(features,bundle)
        self.assertEqual(current['type'],'not_yet_determined')
        self.assertEqual(current['reason'],'historical_activation_current_state_unresolved')
        self.assertEqual(historical['type'],'manic')
        self.assertEqual(historical['temporal_status'],'historical')
        self.assertTrue(historical['qualifies'])

    def test_negative_depressive_core_with_five_other_domains_is_not_met(self):
        values=base_values();values.update(D01='ABSENT',D02='ABSENT')
        report=mde_gate_criteria(features_from_answers(values))
        self.assertEqual(report['status'],'not_met')
