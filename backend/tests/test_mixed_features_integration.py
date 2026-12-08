import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.clinical import cds_from_session
from karma.interviewer import _fixed_assistant_reply, _normalize_current_only
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, MIXED_FEATURES_ROUTE, MIXED_SYMPTOMS, chip_options_for, get_question_spec
from karma.normalizer import _kind_instructions
from karma.notes import _patient_provisional, _record, progress_payload, session_from_record
from karma.packet import build_doctor_packet
from tests.test_anxious_distress import anxiety_session, answer_anxiety


def mixed_session(**values):
    session = anxiety_session(**values)
    session.mood_route_version = MIXED_FEATURES_ROUTE
    return session


def mixed_answers(session, positives, suffix="DEP", observable="YES", pattern="YES"):
    session.store_normalized_answer(f"MX01_{suffix}", normalized="YES")
    for base in MIXED_SYMPTOMS[suffix]:
        session.store_normalized_answer(f"MX_{base}_{suffix}", normalized="PRESENT" if base in positives else "ABSENT")
    session.store_normalized_answer(f"MX03_{suffix}", normalized=observable)
    if suffix == "DEP":
        session.store_normalized_answer("MX02_DEP", normalized=pattern)


class MixedFeaturesRulesTests(unittest.TestCase):
    def test_overlap_gate_precedes_anxiety_and_negative_screen_keeps_symptoms_unassessed(self):
        session = mixed_session()
        self.assertEqual(session.next_question_id(), "MX01_DEP")
        self.assertNotIn("MX_B05_DEP", session.required_ids())
        session.store_normalized_answer("MX01_DEP", normalized="NO")
        self.assertEqual(session.next_question_id(), "A01_DEP")
        result = session.mood_assessment()
        self.assertEqual(result["mixed_features"]["status"], "screen_negative")
        self.assertTrue(all(item["state"] == "not_assessed" for item in result["mixed_features"]["items"]))
        self.assertNotIn("with mixed features", result["diagnosis_label"])

    def test_positive_or_uncertain_gate_opens_only_current_episode_branch(self):
        for gate in ("YES", "UNSURE"):
            session = mixed_session()
            session.store_normalized_answer("MX01_DEP", normalized=gate)
            self.assertEqual(session.next_question_id(), "MX_B05_DEP")
            self.assertNotIn("MX_D01_ACT", session.required_ids())
            session.store_normalized_answer("MX_B05_DEP", normalized="PRESENT")
            self.assertEqual(session.next_question_id(), "MX_B06_DEP")

    def test_existing_episode_evidence_opens_branch_despite_negative_screen(self):
        session = mixed_session()
        session.store_normalized_answer("D03", normalized="ABSENT", raw="Unusually high")
        session.store_normalized_answer("MX01_DEP", normalized="NO")
        self.assertEqual(session.next_question_id(), "MX_B05_DEP")

    def test_threshold_observability_and_frequency_unknowns(self):
        for positives, observable, status in (
            (("B05", "B06"), "YES", "not_supported"),
            (("B05", "B06", "B08"), "YES", "supported"),
            (("B05", "B06", "B08"), "NO", "not_supported"),
            (("B05", "B06", "B08"), "UNSURE", "insufficient_evidence"),
        ):
            with self.subTest(positives=positives, observable=observable):
                session = mixed_session()
                mixed_answers(session, positives, observable=observable)
                result = session.mood_assessment()
                self.assertEqual(result["mixed_features"]["status"], status)
                self.assertEqual("with mixed features" in result["diagnosis_label"], status == "supported")
        session = mixed_session()
        mixed_answers(session, ("B05", "B06"))
        session.store_normalized_answer("MX_B08_DEP", normalized="UNCERTAIN")
        self.assertEqual(session.mood_assessment()["mixed_features"]["status"], "insufficient_evidence")
        self.assertIn("MX_B08_DEP", session.mood_assessment()["mixed_features"]["missing_question_ids"])

    def test_history_symptoms_do_not_supply_current_episode_mixed_count(self):
        session = mixed_session()
        session.store_normalized_answer("MX01_DEP", normalized="YES")
        result = session.mood_assessment()
        self.assertTrue(result["criteria"]["hypomanic_episode"]["associated_count"] >= 3)
        self.assertEqual(result["mixed_features"]["confirmed_count"], 0)

    def test_hypomanic_episode_uses_six_depressive_features(self):
        session = mixed_session(D21="PAST", B23="CURRENT")
        mixed_answers(session, ("D01", "D02", "D14"), suffix="ACT")
        result = session.mood_assessment()
        self.assertEqual(len(result["mixed_features"]["items"]), 6)
        self.assertIn("current episode hypomanic, with mixed features", result["diagnosis_label"])
        self.assertNotIn("MX02_ACT", session.required_ids())

    def test_overlap_denial_conflicting_with_confirmed_features_needs_review(self):
        session = mixed_session()
        mixed_answers(session, ("B05", "B06", "B08"))
        session.store_normalized_answer("MX01_DEP", normalized="NO")
        result = session.mood_assessment()
        self.assertEqual(result["mixed_features"]["status"], "insufficient_evidence")
        self.assertTrue(result["contradictory_evidence"])
        self.assertNotIn("with mixed features", result["diagnosis_label"])

    def test_confined_activation_conflicting_with_hypomanic_history_holds_bipolar_ii(self):
        session = mixed_session()
        mixed_answers(session, ("B05", "B06", "B08"), pattern="NO")
        result = session.mood_assessment()
        self.assertEqual(result["primary"], "Complete bipolar assessment")
        self.assertTrue(any(item["diagnosis"] == "Major depressive disorder with mixed features" for item in result["differential"]))

    def test_mdd_with_mixed_features_and_anxious_distress(self):
        session = mixed_session(B01="NO", B27=None, B28=None)
        mixed_answers(session, ("B05", "B06", "B08"), pattern="NO")
        answer_anxiety(session, ["PRESENT", "PRESENT", "ABSENT", "ABSENT", "ABSENT"])
        result = session.mood_assessment()
        self.assertEqual(result["primary"], "MDD")
        self.assertEqual(result["diagnosis_label"], "Major depressive disorder, with mixed features, with anxious distress")
        self.assertIn("with mixed features", _patient_provisional(session)["impression_sentence"])
        session.store_normalized_answer("MX02_DEP", normalized="YES")
        self.assertEqual(session.mood_assessment()["primary"], "Complete bipolar assessment")

    def test_mixed_evidence_cannot_clear_causal_hold(self):
        session = mixed_session(MED01_DEP="YES")
        mixed_answers(session, ("B05", "B06", "B08"))
        self.assertEqual(session.mood_assessment()["primary"], "Causality hold")
        self.assertNotIn("with mixed features", session.mood_assessment()["diagnosis_label"])

    def test_ineligible_symptoms_are_excluded_and_frequency_is_explicit(self):
        bases = set(MIXED_SYMPTOMS["DEP"])
        self.assertFalse(bases & {"B16", "B11", "D17"})
        self.assertEqual(len(bases), 7)
        instructions = _kind_instructions(get_question_spec("MX_B02_DEP"))
        self.assertIn("nearly every day", instructions)
        self.assertIn("same episode", instructions)
        self.assertIn("feeling rested", instructions)


class MixedFeaturesReplayTests(unittest.IsolatedAsyncioTestCase):
    async def test_combined_branch_replay_and_reload(self):
        session = mixed_session()
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Button answers normalize locally"))
        expected = {"MX01_DEP": "YES", "MX03_DEP": "YES", "MX02_DEP": "YES"}
        for base in MIXED_SYMPTOMS["DEP"]:
            expected[f"MX_{base}_DEP"] = "PRESENT" if base in {"B05", "B06", "B08"} else "ABSENT"
        for base in ("A01", "A02", "A03", "A04", "A05"):
            expected[f"{base}_DEP"] = "PRESENT" if base in {"A01", "A02"} else "ABSENT"
        asked = []
        while qid := session.next_question_id():
            asked.append(qid)
            session.current_qid = qid
            self.assertTrue(_fixed_assistant_reply(session))
            reply = next(label for label, value in chip_options_for(qid) if value == expected[qid])
            await _normalize_current_only(client, session, reply)
            session = session_from_record(_record(session))
        client.chat_json.assert_not_called()
        self.assertEqual(len(asked), len(set(asked)))
        self.assertLess(asked.index("MX02_DEP"), asked.index("A01_DEP"))
        self.assertEqual(progress_payload(session)["coverage_pct"], 100)
        result = session.finalize_diagnosis()
        self.assertEqual(result["diagnosis_label"], "Bipolar II disorder, current episode depressed, with mixed features, with anxious distress")
        self.assertIn("with mixed features", cds_from_session(session)["current_state"])
        self.assertEqual(build_doctor_packet(session)["mixed_features"]["confirmed_count"], 3)
        self.assertIn("with anxious distress", _patient_provisional(session)["impression_sentence"])

    async def test_current_death_finding_reuses_safety_ladder_and_preserves_previous_answers(self):
        for route, qid, reply in ((MIXED_FEATURES_ROUTE, "MX_D18_ACT", "Yes, nearly every day"),
                                  (CURRENT_MOOD_ROUTE, "SR14", "Yes"),
                                  (CURRENT_MOOD_ROUTE, "SR14", "Not sure")):
            with self.subTest(route=route, reply=reply):
                session = mixed_session(D21="PAST", B23="CURRENT")
                session.mood_route_version = route
                session.store_normalized_answer("SR02", normalized="ABSENT")
                session.store_normalized_answer("SR13", normalized="PRESENT")
                session.current_qid = qid
                client = MagicMock()
                client.chat_json = AsyncMock(side_effect=AssertionError("Button answer normalizes locally"))
                await _normalize_current_only(client, session, reply)
                self.assertEqual(session.next_question_id(), "SR02")
                self.assertEqual(session.answers["D18"]["value"], "ABSENT")
                self.assertEqual(session.answers[qid]["prior_safety_answers"]["SR13"]["value"], "PRESENT")
                restored = session_from_record(_record(session))
                self.assertEqual(restored.next_question_id(), "SR02")
                self.assertIn("SR13", restored.answers[qid]["prior_safety_answers"])
