"""Coverage bookkeeping must reflect submitted production controls."""
from copy import deepcopy
import unittest
from mood_demo_option_coverage import inventory,variants


class MoodDemoCoverageTests(unittest.TestCase):
    def fixture(self):
        return dict(title='Source',inputs={'M00':'History','Q':'YES','__responses':{'Q':{'raw':'Typed','value':'YES'}}},steps=[
            dict(id='M00',selected='History',value='History',options=[],answer_form=None),
            dict(id='Q',selected='Yes',value='YES',options=[('Yes','YES'),('No','NO'),('Not sure','UNSURE')],answer_form=None)])

    def test_only_submitted_choices_count_as_covered(self):
        data=inventory([self.fixture()])
        self.assertEqual((data['options'],data['exercised']),(3,1))
        self.assertEqual(data['unexercised'][0]['untested'],['NO','UNSURE'])

    def test_variants_preserve_prefix_and_remove_conflicting_model_reply(self):
        source=self.fixture();before=deepcopy(source);attempted=set()
        cases=list(variants([source],attempted))
        self.assertEqual([s['inputs']['Q'] for s in cases],['NO','UNSURE'])
        self.assertEqual(cases[0]['source_prefix'],[('M00','History')])
        self.assertEqual(cases[0]['inputs']['__responses']['Q'],{'raw':'No','value':'NO'})
        self.assertEqual(list(variants([source],attempted)),[])
        self.assertEqual(source,before)

    def test_contextual_fields_have_independent_coverage(self):
        s=self.fixture();s['steps'][1].update(answer_form={'fields':[
            dict(id='episode',scope='episode',label='Episode',options=[dict(label='Yes',value='YES'),dict(label='No',value='NO')]),
            dict(id='menstrual',scope='premenstrual',label='Menstrual',options=[dict(label='Cyclical',value='CYCLICAL'),dict(label='Absent',value='ABSENT')])]},selected='Episode: Yes\nMenstrual: Absent')
        data=inventory([s]);self.assertEqual((data['controls'],data['options'],data['exercised']),(2,4,2))
        cases=list(variants([s],set()))
        self.assertEqual(cases[0]['inputs']['__form_values']['Q'],{'episode':'NO','menstrual':'ABSENT'})
        self.assertEqual(cases[1]['inputs']['__form_values']['Q'],{'episode':'YES','menstrual':'CYCLICAL'})

    def test_unresolved_typed_prose_does_not_count_as_a_button_selection(self):
        s=self.fixture();s['steps'][1]['selected']='Something uncertain'
        self.assertEqual(inventory([s])['exercised'],0)


class MoodDemoStorageTests(unittest.TestCase):
    def test_dictionary_preserves_json_values_and_literal_reference_keys(self):
        import json
        from mood_demo_data import pack,unpack
        original={'scenarios':[{'@':2,'values':(None,True,-2,3.5,'Long text '*30)},
            {'@':2,'values':(None,True,-2,3.5,'Long text '*30)}]}
        encoded=pack(original)
        decoded=unpack(json.loads(json.dumps(encoded)))
        self.assertEqual(decoded,json.loads(json.dumps(original)))
        self.assertLess(len(json.dumps(encoded)),len(json.dumps(original)))

    def test_legacy_unpacked_fixtures_are_still_readable(self):
        from mood_demo_data import unpack
        original={'version':'legacy','scenarios':[]}
        self.assertIs(unpack(original),original)
