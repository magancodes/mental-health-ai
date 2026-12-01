"""Optional descriptors cannot own core diagnostic decisions or completion."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from karma.clinical import cds_from_session
from karma.mood_mvp_questions import (
    ANXIOUS_QUESTIONS, CONTEXT_SPECIFIER_QUESTIONS, CURRENT_MOOD_ROUTE,
    MDD_COURSE_QUESTIONS, MIXED_QUESTIONS, PMDD_EXCLUSIONS_ROUTE,
    mvp_core_required_ids, mvp_route,
)
from karma.mood_rules import determine_diagnosis, mood_route_is_complete
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet
from tests.test_episode_causality_psychosis import assessed_session
from tests.test_mdd_course import mdd_session
from tests.test_mixed_features_integration import mixed_answers
from tests.test_mood_episode_fixes import mania_session


class DiagnosticBoundaryTests(unittest.TestCase):
    def test_activation_clarification_is_core_even_without_mixed_features(self):
        session = assessed_session()
        session.mood_route_version = CURRENT_MOOD_ROUTE
        # A negative optional overlap screen cannot skip the core clarification.
        session.store_normalized_answer("MX01_DEP", normalized="NO")
        route = mvp_route(session.answers, mood_route_version=CURRENT_MOOD_ROUTE, include_specifiers=False)
        self.assertIn("MX02_DEP", route)
        self.assertFalse((set(MIXED_QUESTIONS) - {"MX02_DEP"}) & set(route))
        self.assertEqual(session.mood_assessment()["primary"], "Complete bipolar assessment")
        for pattern, expected in (("UNSURE", "Complete bipolar assessment"),
                                  ("NO", "Complete bipolar assessment"), ("YES", "Bipolar II")):
            session.store_normalized_answer("MX02_DEP", normalized=pattern)
            report = session.mood_assessment()
            self.assertEqual(report["primary"], expected)
            self.assertEqual(session.required_ids().count("MX02_DEP"), 1)
        self.assertLess(session.required_ids().index("MX02_DEP"), session.required_ids().index("MX01_DEP"))

    def test_specifier_evaluator_is_not_called_by_primary_diagnosis(self):
        session = assessed_session()
        session.mood_route_version = CURRENT_MOOD_ROUTE
        session.store_normalized_answer("MX02_DEP", normalized="YES")
        with patch("karma.mixed_features.derive_mixed_features", side_effect=AssertionError("optional evaluator")):
            self.assertEqual(determine_diagnosis(session.answers, mood_route_version=CURRENT_MOOD_ROUTE), ["Bipolar II"])

    def test_optional_counts_and_missing_answers_do_not_change_primary(self):
        for bipolar in (False, True):
            session = assessed_session() if bipolar else mdd_session()
            session.mood_route_version = CURRENT_MOOD_ROUTE
            pattern = "YES" if bipolar else "NO"
            session.store_normalized_answer("MX02_DEP", normalized=pattern)
            expected = "Bipolar II" if bipolar else "MDD"
            for positives in ((), ("B05",), ("B05", "B06", "B08")):
                mixed_answers(session, positives, pattern=pattern)
                self.assertEqual(session.mood_assessment()["primary"], expected)
            optional = (set(MIXED_QUESTIONS) - {"MX02_DEP"}) | set(ANXIOUS_QUESTIONS) | set(CONTEXT_SPECIFIER_QUESTIONS) | set(MDD_COURSE_QUESTIONS)
            session.answers = {qid: answer for qid, answer in session.answers.items() if qid not in optional}
            self.assertEqual(session.mood_assessment()["primary"], expected)

    def test_core_completion_excludes_optional_questions_but_keeps_diagnostic_checks(self):
        session = mdd_session()
        optional = set(ANXIOUS_QUESTIONS) | set(MIXED_QUESTIONS) | set(CONTEXT_SPECIFIER_QUESTIONS) | set(MDD_COURSE_QUESTIONS)
        session.answers = {qid: answer for qid, answer in session.answers.items() if qid not in optional}
        core = mvp_core_required_ids(session.answers, mood_route_version=CURRENT_MOOD_ROUTE)
        self.assertTrue({"D18", "B26", "P01", "SUB01_DEP", "MED01_DEP", "MEDC01_DEP"}.issubset(core))
        self.assertTrue(mood_route_is_complete(session.answers, mood_route_version=CURRENT_MOOD_ROUTE, core_only=True))
        self.assertFalse(mood_route_is_complete(session.answers, mood_route_version=CURRENT_MOOD_ROUTE))
        completion = session.mood_assessment()["diagnostic_completion"]
        self.assertTrue(completion["core_questions_complete"])
        self.assertFalse(completion["interview_complete"])
        session.answers.pop("MED01_DEP")
        self.assertFalse(mood_route_is_complete(session.answers, mood_route_version=CURRENT_MOOD_ROUTE, core_only=True))
        self.assertNotEqual(session.mood_assessment()["primary"], "MDD")

    def test_new_activation_evidence_requires_core_review_without_specifier_threshold(self):
        session = mdd_session()
        self.assertNotIn("MX02_DEP", mvp_core_required_ids(session.answers, mood_route_version=CURRENT_MOOD_ROUTE))
        session.store_normalized_answer("D03", normalized="ABSENT", raw="Unusually high", evidence="Unusually high")
        self.assertIn("MX02_DEP", mvp_core_required_ids(session.answers, mood_route_version=CURRENT_MOOD_ROUTE))
        self.assertEqual(session.mood_assessment()["primary"], "Complete bipolar assessment")
        session.store_normalized_answer("MX02_DEP", normalized="NO")
        self.assertEqual(session.mood_assessment()["primary"], "MDD")

    def test_legacy_route_keeps_its_sequence_and_saved_clarification_is_reused(self):
        session = assessed_session()
        session.mood_route_version = PMDD_EXCLUSIONS_ROUTE
        session.store_normalized_answer("MX01_DEP", normalized="NO")
        self.assertNotIn("MX02_DEP", session.required_ids())
        session.store_normalized_answer("MX02_DEP", normalized="YES", evidence="Separate period")
        original = deepcopy(session.answers)
        restored = session_from_record(_record(session))
        self.assertEqual(restored.mood_route_version, PMDD_EXCLUSIONS_ROUTE)
        self.assertEqual(set(restored.answers), set(original))
        for qid, answer in original.items():
            self.assertEqual(restored.answers[qid]["value"], answer["value"])
            self.assertEqual(restored.answers[qid].get("evidence") or "", answer.get("evidence") or "")
        restored.mood_route_version = CURRENT_MOOD_ROUTE
        self.assertEqual(restored.mood_assessment()["primary"], "Bipolar II")
        self.assertEqual(restored.answers["MX02_DEP"]["evidence"], "Separate period")

    def test_base_identity_survives_specifiers_and_remission_in_all_projections(self):
        session = mdd_session(E04="NO")
        mixed_answers(session, ("B05", "B06", "B08"), pattern="NO")
        report = session.finalize_diagnosis()
        self.assertEqual(report["primary"], "MDD")
        self.assertEqual(report["primary_diagnosis_label"], "Major depressive disorder")
        self.assertIn("with mixed features", report["diagnosis_label"])
        for result in (cds_from_session(session), build_doctor_packet(session)):
            self.assertEqual(result["primary"], "MDD")
            self.assertEqual(result["primary_diagnosis_label"], report["primary_diagnosis_label"])
            self.assertEqual(result["diagnosis_label"], report["diagnosis_label"])
        restored = session_from_record(_record(session))
        self.assertEqual(restored.diagnosis, "MDD")
        mania = mania_session(REM01="MOSTLY_USUAL", REM02="A few months")
        from karma.causality import evidence_hash
        mania.causality_reviews["bipolar_remission"] = {
            "source": "clinician", "clinician_id": "doctor", "decision": "FULL",
            "rationale": "Reviewed recovery", "evidence_hash": evidence_hash(mania.answers),
            "current_full_episode_absent": True, "residual_symptoms_absent": True,
        }
        report = mania.mood_assessment()
        self.assertEqual(report["primary"], "Bipolar I")
        self.assertEqual(report["primary_diagnosis_label"], "Bipolar I disorder")
        self.assertIn("in full remission", report["diagnosis_label"])

    def test_legacy_activation_review_keeps_original_missing_information_order(self):
        session = assessed_session(D21="CURRENT", B23="PAST")
        session.mood_route_version = PMDD_EXCLUSIONS_ROUTE
        from karma.specifier_config import make_config
        session.assessment_config = make_config(PMDD_EXCLUSIONS_ROUTE)
        mixed_answers(session, ("B05", "B06", "B08"), pattern="UNSURE")
        missing = session.mood_assessment()["missing_information"]
        mixed = next(i for i, text in enumerate(missing) if text.startswith("Mixed-features evidence remains unresolved:"))
        activation = next(i for i, text in enumerate(missing) if text.startswith("Clarify whether the assessed lifetime hypomanic"))
        self.assertLess(mixed, activation)

    def test_packet_identity_preserves_safety_override(self):
        session = mdd_session(E04="NO")
        session.safety_disposition = "urgent_stop"
        session.finalize_diagnosis()
        packet = build_doctor_packet(session)
        self.assertEqual(packet["primary"], "Safety urgent")
        self.assertEqual(packet["primary_diagnosis_label"], "Safety urgent")


class DiagnosticBoundaryApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_core_clarification_is_asked_once_and_resumes_before_negative_mixed_screen(self):
        from tests import test_live_pathway_api as live
        result = await live.LivePathwayApiTests().run_interview(
            live.interview_values(MX01_DEP="NO", MX02_DEP="YES"),
            "Bipolar II", resume_on_question="MX02_DEP")
        asked = [step["id"] for step in result["steps"]]
        self.assertTrue(result["resumed"])
        self.assertEqual(asked.count("MX02_DEP"), 1)
        self.assertLess(asked.index("MX02_DEP"), asked.index("MX01_DEP"))
        for view in (result["report"], result["record_cds"], result["packet"]):
            self.assertEqual(view["primary"], "Bipolar II")
            self.assertEqual(view["primary_diagnosis_label"], "Bipolar II disorder")
            self.assertEqual(view["activation_history"]["distinct_activation_history"], "YES")


if __name__ == "__main__":
    unittest.main()
