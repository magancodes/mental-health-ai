"""The published page must show untouched non-AI clinician-record snapshots."""
from pathlib import Path
import unittest
from mood_demo_data import read_page
from check_published_mood_demo import stable
from mood_demo_curated_cases import SPECIFIERS
from verify_mood_demo import actions_for


class CuratedMoodDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=read_page(Path(__file__).resolve().parents[2]/'public/mood-module-testing.html')
        cls.cases={s['title']:s for s in cls.data['scenarios']}

    def test_first_open_has_no_clinician_submissions_signoff_or_patient_outcomes(self):
        self.assertTrue(self.data['first_review_only'])
        def inspect(node):
            if isinstance(node,dict):
                self.assertNotEqual(node.get('source'),'clinician')
                self.assertFalse(any(k.lower().startswith(('ai_','llm_')) for k in node))
                for value in node.values():inspect(value)
            elif isinstance(node,list):
                for value in node:inspect(value)
        for s in self.cases.values():
            self.assertTrue(s['first_review_only']);self.assertEqual(s['actions'],[]);self.assertIsNone(s['after'])
            self.assertNotIn('patient_view',s);self.assertNotIn('patient_summary',s)
            inspect(s['clinician_snapshot'])
        with self.assertRaises(AssertionError):actions_for({'first_review_only':True,'actions':[{'endpoint':'specifier-review'}]})

    def test_clinician_dependent_specifiers_remain_unestablished(self):
        keys=('psychotic_features','rapid_cycling','melancholic_features','atypical_features','catatonia','seasonal_pattern','peripartum_onset','remission')
        seen=set()
        for s in self.cases.values():
            r=s['clinician_snapshot']
            for key in keys:
                x=(r.get('additional_specifiers') or {}).get(key) or (r.get('context_specifiers') or {}).get(key) or r.get('remission_assessment' if key=='remission' else key) or {}
                self.assertNotEqual(x.get('status'),'supported',(s['title'],key))
                self.assertIsNot(x.get('established'),True,(s['title'],key))
            seen.update(tag for tag in s['tags'] if tag in SPECIFIERS)
        self.assertEqual(seen,set(SPECIFIERS))

    def test_negative_screens_use_default_assessments_and_retain_core_identity(self):
        for s in self.cases.values():
            self.assertFalse(s.get('assessment_overrides'),s['title'])
        expected={**{f'A0{i}_{scope}':'ABSENT' for scope in ('DEP','ACT') for i in range(1,6)},
            'MX01_DEP':'NO','MX01_ACT':'NO','P01':'ABSENT','P06':'ABSENT','B22':'ABSENT',
            'RC01':'FEWER_THAN_FOUR','MEL01':'NO','MEL02':'NO','MEL03':'NO',
            'AT01':'NO','AT04':'NO','AT05':'NO','CAT01':'ABSENT','CAT02':'ABSENT','CAT03':'ABSENT',
            'SEA01':'NO','PP01':'NO'}
        for source,target in [('MDD · current single episode','MDD'),('Clear Bipolar II','Bipolar II')]:
            baseline=self.cases[source]['clinician_snapshot']
            case=self.cases[f'{target} · optional screens answered negatively'];record=case['clinician_snapshot']
            for key in ('primary','primary_diagnosis_label','criteria'):
                self.assertEqual(stable(record[key]),stable(baseline[key]),(target,key))
            self.assertTrue(all(policy['enabled'] for policy in record['assessment_config']['specifiers'].values()))
            self.assertTrue(all(row['status'] not in ('deferred','supported') for row in record['specifier_assessments'].values()))
            answered={q['id']:q['stored']['value'] for q in case['steps'] if q['id'] in expected}
            self.assertTrue({'A01_DEP','MX01_DEP','P01','SEA01','PP01'}<=answered.keys())
            if target=='MDD':self.assertTrue({'MEL01','MEL02','AT04','AT05','CAT01','CAT02','CAT03'}<=answered.keys())
            else:self.assertIn('RC01',answered)
            for qid,selected in answered.items():
                self.assertEqual(selected,expected[qid],(target,qid))

    def test_coverage_and_pathways_describe_actual_initial_intakes(self):
        d=self.data;c=d['coverage'];cases=list(self.cases.values())
        self.assertEqual(len(cases),76);self.assertEqual(c['clinician_actions'],0)
        self.assertEqual(c['answers'],sum(len(s['steps']) for s in cases))
        self.assertEqual(set(c['unvisited']),{q['id'] for q in d['catalog']}-{q['id'] for s in cases for q in s['steps']})
        self.assertTrue({'MDD','PDD','PMDD','BP1','BP2'}<={p for s in cases for p in s['pathways']})
        self.assertEqual(self.cases['PMDD · provisional pattern']['pathways'],['PMDD'])
        self.assertEqual(self.cases['PMDD · Bipolar II INDEPENDENT']['pathways'],['PMDD','BP2'])
        for s in cases:
            self.assertLessEqual(len(s['focus']),3)
            self.assertTrue(s['clinician_snapshot']['interview_trail'])
