import unittest
from unittest.mock import patch, AsyncMock, MagicMock
from karma.demographics import age_years,age_from_profile
from karma.normalizer import normalize_answer
from karma.mood_mvp_questions import get_question_spec
from tests import test_live_pathway_api as live


class DemographicTests(unittest.IsolatedAsyncioTestCase):
    def test_age_and_birth_date_validation(self):
        for raw in (-1,131,17.9,True,"17.5","old",None):
            self.assertIsNone(age_years(raw))
        for raw in (0,17,"30",130):
            self.assertEqual(age_years(raw),int(raw))
        with patch("karma.demographics.reference_date",return_value="2026-11-30"):
            self.assertEqual(age_from_profile({"date_of_birth":"2009-12-01"}),16)
            self.assertEqual(age_from_profile({"dob":"2009-11-30"}),17)
            self.assertIsNone(age_from_profile({"dob":"2027-01-01"}))

    async def test_age_answer_is_deterministic(self):
        client=MagicMock(); client.chat_json=AsyncMock(side_effect=RuntimeError("offline"))
        for reply,expected in (("17","17"),("Not sure","UNSURE"),("17.9","UNSURE"),("I'm sixteen years old","16"),("I am thirty-two","32"),("about 17","UNSURE")):
            result=await normalize_answer(get_question_spec("AGE01"),reply,client)
            self.assertEqual(result["normalized"],expected)
        client.chat_json.assert_not_called()

    def test_resume_after_age_before_chronic_question_preserves_child_wording(self):
        from karma.session import Session
        from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE,patient_facing_text
        from karma.notes import _record,session_from_record
        s=Session(mood_route_version=CURRENT_MOOD_ROUTE)
        s.store_normalized_answer("AGE01",normalized="16",raw="16",evidence="16")
        s.current_qid="PDD01"
        restored=session_from_record(_record(s))
        self.assertEqual(restored.patient_age,16)
        self.assertIn("persistently irritable",patient_facing_text("PDD01",patient_age=restored.patient_age))

    async def test_standard_start_without_age_collects_age_before_chronic_gate(self):
        runner=live.LivePathwayApiTests()
        for age,span in (("16","1 year"),("30","2 years")):
            result=await runner.run_interview(live.interview_values(AGE01=age,PDD01="YES",PDD02=span),"Bipolar II")
            ids=[row["id"] for row in result["steps"]]
            self.assertLess(ids.index("AGE01"),ids.index("PDD01"))
            chronic=result["report"]["chronic_mood"]
            self.assertEqual(chronic["duration"]["status"],"met")
            self.assertEqual(chronic["duration"]["age_years"],int(age))
            self.assertIn("PDD03", ids)
            self.assertIn("PDD04", ids)
            self.assertEqual("persistently irritable" in next(row["prompt"] for row in result["steps"] if row["id"]=="PDD01"),age=="16")

    async def test_existing_age_skips_demographic_turn(self):
        result=await live.LivePathwayApiTests().run_interview(live.interview_values(PDD01="YES",PDD02="3 years"),"Bipolar II",patient_age=30)
        self.assertNotIn("AGE01",[row["id"] for row in result["steps"]])
