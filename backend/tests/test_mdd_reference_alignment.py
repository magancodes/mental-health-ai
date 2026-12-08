"""Live MDD course and provisional exclusions follow the supplied reference."""
import unittest

from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PMDD_EXCLUSIONS_ROUTE
from karma.notes import _patient_provisional, _record, session_from_record
from karma.session import Session
from tests.test_episode_causality_psychosis import causal_review, psychosis_review
from tests import test_live_pathway_api as live


def session(**changes):
    values = live.interview_values(B01="NO", B31="NO")
    values.update(changes)
    return Session(mood_route_version=CURRENT_MOOD_ROUTE, answers={qid: {"value": value} for qid, value in values.items() if not qid.startswith(("__", "SR"))})


class MddReferenceTests(unittest.TestCase):
    def test_single_recurrent_and_uncertain_course_remain_separate_from_diagnosis(self):
        for values, expected, routed in (
            ({}, "single_episode", ["E04"]),
            (dict(E04="YES", E01=2, E02="YES", E03="AT_LEAST_TWO_MONTHS"), "recurrent", ["E04", "E01", "E02", "E03"]),
            (dict(E04="YES", E01=1), "single_episode", ["E04", "E01"]),
            (dict(E04="UNSURE", E01="UNSURE"), "not_yet_determined", ["E04", "E01"]),
            (dict(E04="YES", E01=2, E02="YES", E03="UNSURE"), "not_yet_determined", ["E04", "E01", "E02", "E03"]),
        ):
            with self.subTest(values=values):
                s = session(**values)
                report = s.mood_assessment()
                self.assertEqual((report["primary"], report["course"]), ("MDD", expected))
                self.assertEqual([q for q in s.required_ids() if q.startswith("E")], routed)
                self.assertNotIn("PDD04", s.required_ids())

    def test_uncertain_bipolar_and_causal_findings_remain_unknown_without_replacing_mdd(self):
        for values in (dict(B01="UNSURE", B29="UNSURE"), dict(B01="YES", B29="UNSURE"),
                       dict(SUB01_DEP="UNSURE"), dict(MED01_DEP="YES"), dict(MEDC01_DEP="UNSURE"),
                       dict(B01="NO", B31="YES")):
            with self.subTest(values=values):
                s = session(**values)
                report = s.mood_assessment()
                self.assertEqual(report["primary"], "MDD")
                self.assertEqual(report["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")
                self.assertTrue(report["missing_information"])
                self.assertIn("E04", s.required_ids())
                if values.get("B29") == "UNSURE":
                    self.assertEqual(report["criteria"]["hypomanic_episode"]["status"], "unknown_incomplete")
                    self.assertTrue(report["bipolar_exclusion_unresolved"])
                    self.assertIn("high-energy periods still needs clarification", _patient_provisional(s)["impression_sentence"])

    def test_missing_exclusions_are_not_fabricated_as_negative(self):
        s = session()
        s.answers.pop("SUB01_DEP")
        s.answers.pop("B26")
        report = s.mood_assessment()
        self.assertEqual(report["primary"], "MDD")
        self.assertFalse(report["criteria"]["major_depressive_episode"]["exclusions"]["cleared"])
        self.assertNotEqual(report["statuses"]["lifetime_mania"], "not_met")

    def test_supported_bipolar_and_causal_alternatives_still_redirect(self):
        self.assertEqual(session(B01="YES", B29="YES", B31="YES").mood_assessment()["primary"], "Bipolar II")
        self.assertNotEqual(session(B01="YES", B03=14, B20="PRESENT", B26="YES", B27="YES").mood_assessment()["primary"], "MDD")
        for source in ("substance", "medication", "medical"):
            s = session()
            causal_review(s, "assessed_depression", source, "LIKELY")
            self.assertEqual(s.mood_assessment()["primary"], "Causality hold")

    def test_psychosis_reviews_keep_provisional_mdd_and_retain_findings(self):
        s = session(P01="PRESENT", P02="NO", P03="YES", P05=14, P06="ABSENT")
        for decision in ("UNRESOLVED", "BETTER_EXPLANATION", "NO_BETTER_EXPLANATION"):
            psychosis_review(s, decision)
            result = s.mood_assessment()
            self.assertEqual(result["primary"], "MDD")
            self.assertFalse(result["psychosis_timing"]["blocks_mdd"])
            self.assertEqual(result["psychosis_timing"]["review"]["decision"], decision)
            self.assertTrue(result["psychosis_timing"]["differential"])
        s.causality_reviews["psychosis"]["evidence_hash"] = "old"
        self.assertEqual(s.mood_assessment()["primary"], "MDD")
        self.assertTrue(s.mood_assessment()["psychosis_timing"]["review"]["stale"])

    def test_full_mde_is_still_required_and_historical_timing_is_preserved(self):
        for values in (dict(D20="UNSURE"), dict(D19="NO"), dict(D01="ABSENT", D02="ABSENT")):
            self.assertNotEqual(session(**values).mood_assessment()["primary"], "MDD")
        self.assertEqual(session(D21="PAST").mood_assessment()["episode_classification"]["temporal_status"], "historical")

    def test_completed_legacy_records_keep_their_original_review_rules(self):
        s = session(P01="PRESENT", P03="YES", P05=14, P06="ABSENT")
        s.mood_route_version = PMDD_EXCLUSIONS_ROUTE
        psychosis_review(s, "BETTER_EXPLANATION")
        s.finalize_diagnosis()
        s.complete = True
        restored = session_from_record(_record(s))
        self.assertEqual(restored.mood_route_version, PMDD_EXCLUSIONS_ROUTE)
        self.assertEqual(restored.mood_assessment()["primary"], "Psychosis review")


class MddReferenceApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_live_course_resume_and_unresolved_exclusions_reach_all_outputs(self):
        for separation, course in (("AT_LEAST_TWO_MONTHS", "recurrent"), ("UNSURE", "not_yet_determined")):
            values = live.interview_values(B01="NO", B31="NO", E04="YES", E01=2, E02="YES", E03=separation, SUB01_DEP="UNSURE")
            from karma.mood_mvp_questions import SCOPED_RULE_OUT_QUESTIONS, chip_options_for
            for qid in SCOPED_RULE_OUT_QUESTIONS:
                options = chip_options_for(qid)
                values.setdefault(qid, next((value for _, value in options if value in {"UNSURE", "UNCERTAIN"}), options[0][1] if options else "Not sure"))
            result = await live.LivePathwayApiTests().run_interview(values, "MDD", resume_on_question="E01")
            for output in (result["report"], result["record_cds"], result["packet"]):
                self.assertEqual(output["course_assessment"]["course"], course)
                self.assertTrue(output["missing_information"])

    async def test_live_psychosis_review_does_not_replace_provisional_mdd(self):
        values = live.interview_values(B01="NO", B31="NO", P01="PRESENT", P02="NO", P03="YES", P05=14, P06="ABSENT")
        async def review(client, s):
            for decision in ("UNRESOLVED", "BETTER_EXPLANATION"):
                response = await client.post(f"/api/clinician/session/{s.id}/psychosis-review", json={"decision": decision,
                    "rationale": "Reviewed competing psychotic explanation; provisional formulation requires validation",
                    "evidence_hash": s.mood_assessment()["psychosis_timing"]["evidence_hash"]})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["assessment"]["primary"], "MDD")
                self.assertFalse(response.json()["assessment"]["psychosis_timing"]["blocks_mdd"])
        await live.LivePathwayApiTests().run_interview(values, "MDD", review=review)
