"""Menstrual screening routing, completion and compatibility (no PMDD diagnosis)."""
import unittest

from karma.mood_mvp_questions import (
    CURRENT_MOOD_ROUTE, PDD_REVIEW_ROUTE, PMDD_INTAKE_ROUTE, PREMENSTRUAL_QUESTIONS, MENSTRUAL_SYMPTOM_QUESTIONS, MENSTRUAL_COMPARISON_QUESTIONS,
    chip_normalized_value, mvp_route,
)
from karma.session import Session


class PmddIntakeTests(unittest.TestCase):
    def test_screening_never_enters_saved_pre_pmdd_routes(self):
        answers = {"PM00": {"value": "YES"}, "PM01": {"value": "YES"}}
        self.assertFalse(set(mvp_route(answers, mood_route_version=PDD_REVIEW_ROUTE)) & PREMENSTRUAL_QUESTIONS.keys())
        self.assertEqual(
            [q for q in mvp_route(answers, mood_route_version=CURRENT_MOOD_ROUTE) if q not in PREMENSTRUAL_QUESTIONS and q not in MENSTRUAL_SYMPTOM_QUESTIONS and q not in MENSTRUAL_COMPARISON_QUESTIONS and not q.endswith("_PM")],
            list(mvp_route(answers, mood_route_version=PDD_REVIEW_ROUTE)),
        )

    def test_safety_and_lifetime_mania_precede_applicability(self):
        answers = {"D18": {"value": "PRESENT"}, "B26": {"value": "YES"}, "B27": {"value": "YES"}}
        route = mvp_route(answers, mood_route_version=CURRENT_MOOD_ROUTE)
        for qid in ("D18", "SR04", "SR13", "B26", "B27", "B20"):
            self.assertLess(route.index(qid), route.index("PM00"))
        session = Session(answers=answers, mood_route_version=CURRENT_MOOD_ROUTE, safety_only=True)
        self.assertNotIn("PM00", session.required_ids())
        session.safety_disposition = "urgent_stop"
        self.assertIsNone(session.next_question_id())

    def test_pending_pm_answer_blocks_completion_and_gate_edits_remove_followups(self):
        session = Session(mood_route_version=PMDD_INTAKE_ROUTE)
        # Complete every active question except the final menstrual follow-up.
        session.answers = {qid: {"value": "UNSURE"} for qid in mvp_route({}, mood_route_version=PMDD_INTAKE_ROUTE)}
        session.answers.update({"PM00": {"value": "YES"}, "PM01": {"value": "YES"},
                                "PM02": {"value": "YES"}, "PM03": {"value": "NO"}})
        # Newly opened non-menstrual branches are answered, without relying on a fixed route length.
        for _ in range(4):
            for qid in session.required_ids():
                if qid != "PM04":
                    session.answers.setdefault(qid, {"value": "UNSURE"})
        self.assertEqual(session.next_question_id(), "PM04")
        self.assertFalse(session.mvp_complete())
        self.assertLess(session.coverage_pct(), 100)
        session.store_normalized_answer("PM04", normalized="UNSURE", evidence="Not sure", raw="Not sure")
        self.assertTrue(session.mvp_complete())
        self.assertEqual(session.coverage_pct(), 100)
        session.store_normalized_answer("PM00", normalized="NO", evidence="No", raw="No")
        self.assertFalse({"PM01", "PM02", "PM03", "PM04"} & set(session.required_ids()))
        self.assertEqual(session.answers["PM04"]["value"], "UNSURE")

    def test_chips_store_separate_screening_features(self):
        session = Session(mood_route_version=CURRENT_MOOD_ROUTE)
        for qid, spec in PREMENSTRUAL_QUESTIONS.items():
            self.assertEqual(chip_normalized_value(qid, "Not sure"), "UNSURE")
            session.store_normalized_answer(qid, normalized="YES", raw="Yes", evidence="Yes")
            self.assertEqual(session.answers[qid]["feature"], spec.feature)
        self.assertEqual(len({row["feature"] for row in session.answers.values()}), 5)
