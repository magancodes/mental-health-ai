"""Adversarial evidence checks and actual browser/server form payload compatibility."""
import json
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess
import unittest

from karma.chronic_features import period_answer_form,parse_form_reply,serialize_form
from karma.menstrual_symptoms import validate_findings
from tests.test_menstrual_symptoms import session,fill
from tests.test_menstrual_timing import select
from tests.test_menstrual_differentiation import compare
from tests.test_pmdd_result import candidate,POSITIVE
from tests.test_menstrual_impact import answer as impact_answer
from tests.test_menstrual_exclusions import answer as exposure_answer


class PmddOverallEvidenceTests(unittest.TestCase):
    def test_negative_premenstrual_evidence_cannot_be_counted_positive_by_model(self):
        s=session()
        cases=[('D03','energy','No fatigue in the final week before my period; absent after my period.'),
               ('D03','energy',"I don't have fatigue in the final week before my period; minimal after my period."),
               ('PM07','physical','No bloating in the final week before my period; absent after my period.'),
               ('PM05','lability','Marked mood swings are absent in the final week before my period; absent after my period.'),
               ('D03','energy','I only have nonpremenstrual fatigue; absent after my period.'),
               ('D03','energy','My fatigue is not premenstrual; absent after my period.'),
               ('PM07','physical','Bloating is not related to my period; absent afterward.')]
        for qid,domain,quote in cases:
            with self.subTest(domain=domain,quote=quote):
                form=period_answer_form(qid,s.answers,s.mood_route_version)
                r=validate_findings(form,{domain:{'value':'CYCLICAL','evidence':quote}},quote)
                self.assertEqual(r[domain]['value'],'UNCERTAIN')

    def test_absence_after_menses_does_not_deny_premenstrual_presence(self):
        s=session()
        for quote in ('I have fatigue in the final week before my period; no fatigue after my period, when symptoms are absent.',
                      'In the final week before my period I have fatigue, but no fatigue after my period, when symptoms are minimal.'):
            form=period_answer_form('D03',s.answers,s.mood_route_version)
            r=validate_findings(form,{'energy':{'value':'CYCLICAL','evidence':quote}},quote)
            self.assertEqual(r['energy']['value'],'CYCLICAL')
            negative=validate_findings(form,{'energy':{'value':'ABSENT','evidence':quote}},quote)
            self.assertEqual(negative['energy']['value'],'UNCERTAIN')
            from karma.menstrual_symptoms import sources
            s.answers['D03']={'value':'ABSENT','evidence':quote}
            self.assertFalse(sources(s.answers,'energy'))

    def test_minimal_improvement_is_not_minimal_postmenstrual_symptoms(self):
        from karma.menstrual_timing import normalize_finding
        quote='Minimal improvement after my period.'
        self.assertEqual(normalize_finding('PM03',{'value':'MINIMAL_OR_ABSENT','evidence':quote},quote)['value'],'UNSURE')
        s=session();form=period_answer_form('D03',s.answers,s.mood_route_version)
        quote='Fatigue in the final week before my period; minimal improvement after my period.'
        r=validate_findings(form,{'energy':{'value':'CYCLICAL','evidence':quote}},quote)
        self.assertEqual(r['energy']['value'],'AFTER_UNCLEAR')
        from karma.menstrual_timing import assess_timing
        saved=candidate()
        saved.answers['PM03']['menstrual_timing']['evidence']='Minimal improvement after my period.'
        original=deepcopy(saved.answers)
        row=next(row for row in assess_timing(saved.answers,saved.mood_route_version)['findings'] if row['question_id']=='PM03')
        self.assertEqual(row['reported_value'],'MINIMAL_OR_ABSENT')
        self.assertEqual(row['state'],'unresolved')
        self.assertEqual(saved.answers,original)
        from karma.menstrual_differentiation import validate_findings as validate_comparison
        s=candidate()
        form=period_answer_form('PM_COMPARE',s.answers,s.mood_route_version)
        for noun in ('improvement','change','relief','benefit','reduction'):
            quote='Fatigue has minimal  '+noun+' throughout the rest of my cycle.'
            r=validate_comparison(form,{'energy':{'value':'CLEAR','evidence':quote}},quote)
            self.assertEqual(r['energy']['value'],'UNSURE')

    def test_negated_significant_impact_and_other_supported_impact_stay_separate(self):
        from karma.menstrual_impact import interpret_quote,truth,assess_impact,context_hash
        for kind,phrases in (
            ('distress',('Premenstrual symptoms do not cause significant emotional distress.',"Premenstrual symptoms don't cause significant emotional distress.")),
            ('functioning',('Premenstrual symptoms do not cause significant interference with work.',"Premenstrual symptoms don't cause significant interference with work."))):
            for quote in phrases:
                with self.subTest(kind=kind,quote=quote):
                    finding=interpret_quote(kind,quote)
                    self.assertIsNotNone(finding)
                    self.assertIs(truth(kind,finding['value']),False)
        quote='Premenstrual symptoms do not cause significant distress, but significantly interfere with work.'
        self.assertIs(truth('distress',interpret_quote('distress',quote)['value']),False)
        self.assertIs(truth('functioning',interpret_quote('functioning',quote)['value']),True)
        saved=candidate()
        saved.answers['F08']['menstrual_impact']['distress']={'value':'YES','evidence':"Premenstrual symptoms don't cause significant emotional distress."}
        original=deepcopy(saved.answers)
        result=assess_impact(saved.answers,saved.mood_route_version)
        self.assertIsNone(result['distress_or_impairment'])
        self.assertEqual(saved.answers,original)

    def test_malformed_model_categories_remain_unknown_without_crashing(self):
        from karma.menstrual_timing import normalize_finding
        from karma.menstrual_impact import validate_findings as validate_impact
        s=session()
        symptom_form=period_answer_form('D03',s.answers,s.mood_route_version)
        impact_form=period_answer_form('F08',s.answers,s.mood_route_version)
        for value in ([],{},None,7):
            with self.subTest(value=value):
                self.assertEqual(validate_findings(symptom_form,{'energy':{'value':value,'evidence':'quote'}},'quote')['energy']['value'],'UNCERTAIN')
                self.assertEqual(validate_impact(impact_form,{'distress':{'value':value,'evidence':'quote'}},'quote')['distress']['value'],'UNSURE')
                self.assertEqual(normalize_finding('PM01',{'value':value,'evidence':'quote'},'quote')['value'],'UNSURE')

    def test_saved_contradictory_positive_is_not_trusted_or_silently_rewritten(self):
        s=candidate()
        self.assertTrue(s.mood_assessment()['pmdd_assessment']['retrospective_pattern_supported'])
        item=s.answers['D03']['menstrual_symptoms']['energy']
        item['evidence']='No fatigue in the final week before my period; absent after my period.'
        original=deepcopy(s.answers)
        report=s.mood_assessment()
        self.assertEqual(report['menstrual_symptoms']['confirmed_count'],4)
        self.assertFalse(report['pmdd_assessment']['retrospective_pattern_supported'])
        domain=next(row for row in report['menstrual_symptoms']['domains'] if row['id']=='energy')
        self.assertEqual(domain['state'],'uncertain')
        self.assertEqual(domain['evidence'][0]['reported_value'],'CYCLICAL')
        self.assertEqual(s.answers,original)

    def test_explicit_failed_remission_is_not_softened_to_unknown_by_consistent_persistence(self):
        s=candidate()
        select(s,'PM03','PERSISTENT')
        fill(s,POSITIVE)
        impact_answer(s,'F07','NONE_OR_MINIMAL');impact_answer(s,'F08','YES')
        compare(s,energy='PERSISTENT_WORSENING')
        row=next(r for r in s.mood_assessment()['pmdd_assessment']['criteria'] if r['id']=='minimal_postmenstrual_symptoms')
        self.assertEqual(row['reported_state'],'not_met')
        self.assertEqual(row['state'],'not_met')


@unittest.skipUnless(shutil.which('node'),'Node is required for browser serializer integration')
class PmddBrowserPayloadTests(unittest.TestCase):
    def test_real_frontend_serializer_round_trips_all_current_pmdd_form_options(self):
        s=session(chronic=True)
        forms=[period_answer_form(q,s.answers,s.mood_route_version,s.patient_age)
               for q in ('PM01','D03','F07','F08','PM05','PM06','PM07','PM_COMPARE','MED01_DEP')]
        s.store_normalized_answer('MED05_DEP',normalized='Medication A, started 2024-01-01',evidence='Medication A, started 2024-01-01')
        exposure_answer(s,'MED01_PM','YES')
        forms.append(period_answer_form('MED05_PM',s.answers,s.mood_route_version,s.patient_age))
        cases=[]
        for form in forms:
            self.assertIsNotNone(form)
            default={f['id']:'None' if f.get('type')=='text' else f['options'][0]['value'] for f in form['fields']}
            for field in form['fields']:
                values=['None','Not sure','Additional details\nwith a date'] if field.get('type')=='text' else [o['value'] for o in field['options']]
                for value in values:
                    cases.append({'form':form,'selections':{**default,field['id']:value}})
        module=(Path(__file__).resolve().parents[2]/'lib/periodAnswers.mjs').as_uri()
        script="import { serializePeriodAnswer } from "+json.dumps(module)+"; let input=''; for await (const c of process.stdin) input+=c; const cases=JSON.parse(input); process.stdout.write(JSON.stringify(cases.map(({form,selections})=>({answer:serializePeriodAnswer(form,selections),incomplete:serializePeriodAnswer(form,{...selections,[form.fields[0].id]:''})}))));"
        process=subprocess.run(['node','--input-type=module','-e',script],input=json.dumps(cases),capture_output=True,text=True,check=True)
        results=json.loads(process.stdout)
        self.assertEqual(len(results),len(cases))
        for case,result in zip(cases,results):
            with self.subTest(kind=case['form']['kind'] if 'kind' in case['form'] else 'shared',qid=case['form']['question_id']):
                self.assertIsNone(result['incomplete'])
                self.assertEqual(result['answer'],serialize_form(case['form'],case['selections']))
                self.assertIsNotNone(parse_form_reply(case['form'],result['answer']))
        self.assertGreater(len(cases),len(forms))


class PmddOverallApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_negated_model_answers_cannot_supply_symptom_or_impact_criteria(self):
        from tests.test_live_pathway_api import LivePathwayApiTests,interview_values
        for target in ('D03','F08'):
            with self.subTest(target=target):
                values=interview_values(PM00='YES',PM01='YES',PM02='YES',PM03='YES',PM04='YES',
                    B01='NO',B26='NO',PDD01='NO',D19='NO',D20='NO',F07='NONE_OR_MINIMAL',F08='NO')
                for q in ('D01','D02','D03','D04','D10','D11','D12','D14','D16','D17'):values[q]='ABSENT'
                values[target]='UNCERTAIN' if target=='D03' else 'UNSURE'
                values['__menstrual']={domain:'CYCLICAL' for domain in ('lability','energy','sleep','appetite','physical')}
                values['__menstrual_impact']={'distress':'YES'}
                quote=('No fatigue in the final week before my period; absent after my period.' if target=='D03'
                    else "Premenstrual symptoms don't cause significant emotional distress.")
                sidecar=({'menstrual_symptoms':{'energy':{'value':'CYCLICAL','evidence':quote}}} if target=='D03'
                    else {'menstrual_impact':{'distress':{'value':'YES','evidence':quote}}})
                values['__responses']={target:{'value':values[target],'raw':quote,**sidecar}}
                result=await LivePathwayApiTests().run_interview(values,'Criteria not established',resume_on_form='PM_COMPARE')
                p=result['report']['pmdd_assessment']
                self.assertEqual(p['symptom_count'],4 if target=='D03' else 5)
                self.assertFalse(p['retrospective_pattern_supported'])
                self.assertFalse(p['diagnosis_established'])
                self.assertEqual(p['status'],'insufficient_information')
                self.assertNotIn('suggest a provisional premenstrual',result['patient_summary'])
