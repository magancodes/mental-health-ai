import unittest
from karma.chronic_course import guard_reported_pattern
from karma.chronic_features import period_answer_form
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE,PDD_COURSE_ROUTE,PMDD_EXCLUSIONS_ROUTE
from tests.test_chronic_features import chronic_session
from tests import test_live_pathway_api as live


class IntervalWordingTests(unittest.TestCase):
    def test_equivalent_sufficient_below_threshold_intervals(self):
        for span in ("8 weeks","12 weeks","twelve weeks","56 days","fifty-six days","60 days","at least 10 weeks","10 to 12 weeks","2 months"):
            quote=f"Full depressive episode now; in the last two years I had {span} below full MDE threshold."
            self.assertEqual(guard_reported_pattern("INTERMITTENT_CURRENT",quote),"INTERMITTENT_CURRENT",span)

    def test_short_uncertain_unrelated_or_negated_intervals_are_not_eligible(self):
        for span in ("7 weeks","55 days","6 to 12 weeks","up to 12 weeks","less than 12 weeks","about 12 weeks","not 12 weeks"):
            quote=f"Full depressive episode now; in the last two years I had {span} below full MDE threshold."
            self.assertEqual(guard_reported_pattern("INTERMITTENT_CURRENT",quote),"UNSURE",span)
        quote="Full depressive episode now; in the last two years I was depressed for 12 weeks and sometimes below full MDE threshold."
        self.assertEqual(guard_reported_pattern("INTERMITTENT_CURRENT",quote),"UNSURE")
        quote="Full depressive episode now; in the last two years I had 4 weeks below full MDE threshold and another 4 weeks below full MDE threshold."
        self.assertEqual(guard_reported_pattern("INTERMITTENT_CURRENT",quote),"UNSURE")

    def test_child_chronic_labels_include_irritability_but_episode_rows_stay_separate(self):
        s=chronic_session(age=16,duration="1 year")
        s.mood_route_version=CURRENT_MOOD_ROUTE
        for qid in ("D03","D04","D10","D12","D14","F07","F08"):
            form=period_answer_form(qid,s.answers,CURRENT_MOOD_ROUTE,16)
            self.assertIn("irritability",form["fields"][1]["label"],qid)
            self.assertNotIn("irritability",form["fields"][0]["label"],qid)
            if qid.startswith("D"):
                self.assertIn("irritable",form["fields"][1]["options"][0]["label"])
        s.mood_route_version=PDD_COURSE_ROUTE
        form=period_answer_form("D03",s.answers,PDD_COURSE_ROUTE,16)
        self.assertNotIn("irritability",form["fields"][1]["label"])


class IntervalApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_twelve_week_typed_course_through_live_api(self):
        text="Full depressive episode now; in the last two years I had 12 weeks below full MDE threshold."
        values=live.interview_values(B01="NO",PDD01="YES",PDD02="3 years",PDD04="INTERMITTENT_CURRENT")
        values["__responses"]={"PDD04":{"value":"INTERMITTENT_CURRENT","raw":text}}
        result=await live.LivePathwayApiTests().run_interview(values,"MDD",patient_age=30,
            mood_route_version=PMDD_EXCLUSIONS_ROUTE)
        self.assertEqual(result["report"]["chronic_mood"]["course_assessment"]["status"],"supported")
