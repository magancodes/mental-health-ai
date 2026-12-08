"""Live Bipolar II retains pending psychosis review and uses episode priority."""
import unittest

from karma.clinical import cds_from_session
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PMDD_EXCLUSIONS_ROUTE
from karma.notes import _patient_provisional, _record, session_from_record
from karma.packet import build_doctor_packet
from tests.test_episode_causality_psychosis import assessed_session, psychosis_review
from tests import test_live_pathway_api as live


def current_session(**changes):
    session = assessed_session(**changes)
    session.mood_route_version = CURRENT_MOOD_ROUTE
    session.store_normalized_answer("B31", normalized="YES")
    return session


class BipolarTwoReferenceTests(unittest.TestCase):
    def test_pending_uncertain_conflicting_and_stale_psychosis_keeps_provisional_diagnosis(self):
        for fields in (
            dict(P01="PRESENT", P02="NO", P03="YES", P05=14, P06="ABSENT"),
            dict(P01="PRESENT", P02="YES", P03="NO", P06="PRESENT"),
            dict(P01="UNCERTAIN", P02="UNSURE", P03="UNSURE", P06="UNCERTAIN"),
            dict(P01="ABSENT", P02="NO", P03="NO", P06="PRESENT"),
        ):
            with self.subTest(fields=fields):
                session = current_session(**fields)
                for review in (None, "UNRESOLVED", "stale"):
                    if review:
                        psychosis_review(session, "UNRESOLVED")
                        if review == "stale":
                            session.causality_reviews["psychosis"]["evidence_hash"] = "old"
                    result = session.mood_assessment()
                    self.assertEqual(result["primary"], "Bipolar II")
                    self.assertTrue(result["psychosis_timing"]["requires_clinician_review"])
                    self.assertFalse(result["psychosis_timing"]["blocks_bipolar_ii"])
                    self.assertTrue(result["psychosis_timing"]["missing_information"])

    def test_explicit_better_psychotic_explanation_still_requires_reconsideration(self):
        session = current_session(P01="PRESENT", P03="YES", P05=14, P06="ABSENT")
        psychosis_review(session, "BETTER_EXPLANATION")
        self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")
        psychosis_review(session)
        self.assertEqual(session.mood_assessment()["primary"], "Bipolar II")

    def test_activation_psychosis_still_excludes_hypomania(self):
        session = current_session(B22="PRESENT", P01="PRESENT", P02="YES", P03="NO")
        result = session.mood_assessment()
        self.assertFalse(result["criteria"]["hypomanic_episode"]["met"])
        self.assertNotEqual(result["primary"], "Bipolar II")

    def test_current_hypomania_priority_preserves_depression_and_saved_outputs(self):
        session = current_session(B23="CURRENT", D21="CURRENT")
        session.finalize_diagnosis()
        session.complete = True
        restored = session_from_record(_record(session))
        for candidate in (session, restored):
            result = candidate.mood_assessment()
            self.assertEqual(result["primary"], "Bipolar II")
            self.assertEqual(result["episode_classification"]["type"], "hypomanic")
            self.assertEqual(result["episode_classification"]["temporal_status"], "current")
            self.assertTrue(result["criteria"]["major_depressive_episode"]["symptom_met"])
            self.assertIn("current episode hypomanic", _patient_provisional(candidate)["impression_sentence"])
            self.assertIn("current episode hypomanic", cds_from_session(candidate)["current_state"])
            self.assertEqual(build_doctor_packet(candidate)["episode_classification"]["type"], "hypomanic")

    def test_legacy_route_preserves_original_psychosis_hold_and_episode_ambiguity(self):
        session = current_session(B23="CURRENT", D21="CURRENT", P01="PRESENT", P03="YES", P05=14, P06="ABSENT")
        session.mood_route_version = PMDD_EXCLUSIONS_ROUTE
        result = session.mood_assessment()
        self.assertEqual(result["primary"], "Psychosis review")
        self.assertEqual(result["episode_classification"]["temporal_status"], "unresolved")


class BipolarTwoReferenceApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_clinician_review_can_remain_pending_or_confirm_a_better_explanation(self):
        values = live.interview_values(P01="PRESENT", P02="NO", P03="YES", P05=14, P06="ABSENT")
        async def review(client, session):
            for decision, primary in (("UNRESOLVED", "Bipolar II"), ("BETTER_EXPLANATION", "Psychosis review"), ("NO_BETTER_EXPLANATION", "Bipolar II")):
                response = await client.post(f"/api/clinician/session/{session.id}/psychosis-review", json={
                    "decision": decision, "rationale": "Reviewed the competing psychotic explanation and recorded timeline",
                    "evidence_hash": session.mood_assessment()["psychosis_timing"]["evidence_hash"],
                })
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["assessment"]["primary"], primary)
        await live.LivePathwayApiTests().run_interview(values, "Bipolar II", review=review)

    async def test_both_current_with_psychosis_review_across_live_outputs(self):
        values = live.interview_values(B23="CURRENT", D21="CURRENT", P01="PRESENT", P02="NO", P03="YES", P05=14, P06="ABSENT")
        result = await live.LivePathwayApiTests().run_interview(values, "Bipolar II", "current episode hypomanic", resume_on_question="B31")
        for output in (result["report"], result["record_cds"], result["packet"]):
            self.assertEqual(output["episode_classification"]["type"], "hypomanic")
            self.assertTrue(output["psychosis_timing"]["requires_clinician_review"])
            self.assertTrue(output["psychosis_timing"]["differential"])
            self.assertFalse(output["psychosis_timing"]["blocks_bipolar_ii"])
