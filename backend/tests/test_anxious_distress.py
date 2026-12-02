import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.clinical import cds_from_session
from karma.interviewer import _fixed_assistant_reply, _normalize_current_only
from karma.mood_mvp_questions import (
    ANXIOUS_DISTRESS_ROUTE, EPISODE_TIMING_ROUTE, ANXIOUS_QUESTIONS, get_question_spec,
)
from karma.normalizer import _kind_instructions, normalize_answer
from karma.notes import _patient_provisional, _record, progress_payload, session_from_record
from karma.packet import build_doctor_packet
from tests.test_current_and_recent_episode import timing_session


def anxiety_session(**values):
    session = timing_session(**values)
    session.mood_route_version = ANXIOUS_DISTRESS_ROUTE
    return session


def answer_anxiety(session, values, suffix="DEP"):
    for qid, value in zip(("A01", "A02", "A03", "A04", "A05"), values):
        if value is not None:
            session.store_normalized_answer(f"{qid}_{suffix}", normalized=value)


class AnxiousDistressRulesTests(unittest.TestCase):
    def test_all_five_questions_follow_exclusions_for_identified_depression(self):
        session = anxiety_session()
        self.assertEqual(session.required_ids()[-5:], ["A01_DEP", "A02_DEP", "A03_DEP", "A04_DEP", "A05_DEP"])
        self.assertLess(session.required_ids().index("MEDC01_DEP"), session.required_ids().index("A01_DEP"))
        self.assertEqual(session.next_question_id(), "A01_DEP")
        self.assertEqual(session.mood_assessment()["primary"], "Bipolar II")
        self.assertEqual(session.mood_assessment()["anxious_distress"]["status"], "insufficient_evidence")

    def test_confirmed_threshold_and_unknown_bounds(self):
        for values, status, count in (
            (["PRESENT", "PRESENT", "ABSENT", "ABSENT", "ABSENT"], "supported", 2),
            (["PRESENT", "ABSENT", "ABSENT", "ABSENT", "ABSENT"], "not_supported", 1),
            (["PRESENT", "UNCERTAIN", "ABSENT", "ABSENT", "ABSENT"], "insufficient_evidence", 1),
            (["ABSENT"] * 5, "not_supported", 0),
            ([None] * 5, "insufficient_evidence", 0),
            (["PRESENT", "PRESENT", None, None, None], "supported", 2),
        ):
            with self.subTest(values=values):
                session = anxiety_session()
                answer_anxiety(session, values)
                report = session.mood_assessment()
                self.assertEqual(report["primary"], "Bipolar II")
                self.assertEqual(report["anxious_distress"]["status"], status)
                self.assertEqual(report["anxious_distress"]["confirmed_count"], count)
                self.assertEqual("with anxious distress" in report["diagnosis_label"], status == "supported")
                if status == "insufficient_evidence":
                    self.assertTrue(report["anxious_distress"]["missing_question_ids"])

    def test_previous_activation_anxiety_cannot_supply_current_depression_evidence(self):
        session = anxiety_session()
        answer_anxiety(session, ["PRESENT"] * 5, "ACT")
        self.assertEqual(session.mood_assessment()["anxious_distress"]["confirmed_count"], 0)
        self.assertEqual(session.next_question_id(), "A01_DEP")
        answer_anxiety(session, ["ABSENT"] * 5)
        session.store_normalized_answer("D21", normalized="PAST")
        session.store_normalized_answer("B23", normalized="CURRENT")
        report = session.mood_assessment()
        self.assertEqual(report["anxious_distress"]["episode_scope"], "assessed_activation")
        self.assertEqual(report["anxious_distress"]["confirmed_count"], 5)
        self.assertIn("current episode hypomanic, with anxious distress", report["diagnosis_label"])

    def test_past_episode_dates_identify_scope_before_anxiety_questions(self):
        session = anxiety_session(D21="PAST", B23="PAST")
        self.assertEqual(session.next_question_id(), "D22")
        self.assertFalse(any(qid in ANXIOUS_QUESTIONS for qid in session.required_ids()))
        session.store_normalized_answer("D22", normalized="2025-03")
        session.store_normalized_answer("B30", normalized="2025-09")
        self.assertEqual(session.next_question_id(), "A01_ACT")
        self.assertEqual(session.mood_assessment()["anxious_distress"]["temporal_status"], "most_recent")

    def test_unresolved_episode_and_older_intakes_do_not_infer_anxiety(self):
        session = anxiety_session(D21="CURRENT", B23="UNSURE")
        result = session.mood_assessment()
        self.assertEqual(result["anxious_distress"]["status"], "episode_not_identified")
        self.assertFalse(any(qid in ANXIOUS_QUESTIONS for qid in session.required_ids()))
        session = anxiety_session()
        session.mood_route_version = EPISODE_TIMING_ROUTE
        restored = session_from_record(_record(session))
        self.assertIsNone(restored.mood_assessment()["anxious_distress"])
        self.assertFalse(any(qid in ANXIOUS_QUESTIONS for qid in restored.required_ids()))

    def test_anxiety_does_not_clear_a_causal_hold_or_supply_depression_criteria(self):
        session = anxiety_session(MED01_DEP="YES")
        original_domains = session.mood_assessment()["criteria"]["major_depressive_episode"]["domain_count"]
        answer_anxiety(session, ["PRESENT"] * 5)
        report = session.mood_assessment()
        self.assertEqual(report["primary"], "Causality hold")
        self.assertNotIn("with anxious distress", report["diagnosis_label"])
        self.assertEqual(report["criteria"]["major_depressive_episode"]["domain_count"], original_domains)

    def test_concentration_and_frequency_are_explicit_in_normalization_instructions(self):
        instructions = _kind_instructions(get_question_spec("A05_DEP"))
        self.assertIn("because of worry", instructions)
        self.assertIn("most days", instructions)
        self.assertIn("Depression-related poor concentration alone is insufficient", instructions)
        self.assertIn("another period", instructions)


class AnxiousDistressIntakeTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_five_question_replay_and_save_reload_clinician_patient_packet(self):
        session = anxiety_session()
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Buttons should normalize locally"))
        original_safety = (session.safety_disposition, list(session.safety_flags))
        for index, qid in enumerate(("A01_DEP", "A02_DEP", "A03_DEP", "A04_DEP", "A05_DEP")):
            self.assertEqual(session.next_question_id(), qid)
            session.current_qid = qid
            self.assertIn("During most days", _fixed_assistant_reply(session))
            reply = "Yes, on most days" if index < 2 else "No, not on most days"
            await _normalize_current_only(client, session, reply)
            session = session_from_record(_record(session))
        client.chat_json.assert_not_called()
        self.assertIsNone(session.next_question_id())
        self.assertEqual(progress_payload(session)["coverage_pct"], 100)
        self.assertEqual((session.safety_disposition, session.safety_flags), original_safety)
        session.finalize_diagnosis()
        self.assertIn("with anxious distress", _patient_provisional(session)["impression_sentence"])
        self.assertEqual(cds_from_session(session)["anxious_distress"]["confirmed_count"], 2)
        self.assertEqual(build_doctor_packet(session)["anxious_distress"]["confirmed_count"], 2)
        self.assertEqual(session.answers["A01_DEP"]["episode_scope"], "assessed_depression")

    async def test_patient_frequency_and_attribution_evidence_is_preserved(self):
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={
            "normalized": "UNCERTAIN", "evidence": "I could not focus, but I don't know whether worry caused it",
        })
        reply = "I could not focus, but I don't know whether worry caused it"
        result = await normalize_answer(get_question_spec("A05_DEP"), reply, client)
        self.assertEqual(result["normalized"], "UNCERTAIN")
        self.assertEqual(result["evidence"], reply)
