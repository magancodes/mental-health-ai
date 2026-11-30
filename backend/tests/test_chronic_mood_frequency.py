import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.chronic_mood import assess_chronic_mood
from karma.clinical import cds_from_session
from karma.interviewer import _fixed_assistant_reply, _normalize_current_only
from karma.mood_mvp_questions import (
    CURRENT_MOOD_ROUTE, MOOD_EPISODE_ROUTE, PDD_DURATION_ROUTE, get_question_spec,
    mvp_route, patient_facing_text,
)
from karma.normalizer import normalize_answer, parse_normalize_payload
from karma.notes import _record, session_from_record, module_spec_for_qid
from karma.packet import build_doctor_packet, packet_markdown
from karma.session import Session
from tests.test_mdd_course import mdd_session


class ChronicMoodFrequencyTests(unittest.TestCase):
    def test_frequency_is_separate_from_d01_and_duration(self):
        s = mdd_session(E04="NO")
        s.answers.pop("PDD01")
        s.answers["M03"]["value"] = 1095
        r = s.mood_assessment()
        self.assertEqual(r["chronic_mood"]["status"], "not_assessed")
        self.assertIsNone(r["chronic_mood"]["frequency_met"])
        self.assertTrue(any("PDD01" in x for x in r["missing_information"]))
        self.assertEqual(s.next_question_id(), "PDD01")

    def test_yes_no_uncertain_and_unasked_are_distinct(self):
        for value, status, met in (("YES", "supported", True), ("NO", "absent", False), ("UNSURE", "uncertain", None), (None, "not_assessed", None)):
            with self.subTest(value=value):
                answers = {"PDD01": {"value": value, "evidence": "patient quote"}} if value else {}
                finding = assess_chronic_mood(answers, enabled=True)
                self.assertEqual(finding["status"], status)
                self.assertIs(finding["frequency_met"], met)
                self.assertEqual(bool(finding["missing_information"]), value in {None, "UNSURE"})

    def test_route_preserves_safety_and_older_interviews(self):
        answers = {"D18": {"value": "PRESENT"}, "B01": {"value": "NO"}}
        route = mvp_route(answers, mood_route_version=CURRENT_MOOD_ROUTE)
        self.assertEqual(route.count("PDD01"), 1)
        self.assertLess(route.index("SR13"), route.index("PDD01"))
        activation_route = mvp_route({"B01": {"value": "YES"}}, mood_route_version=CURRENT_MOOD_ROUTE)
        self.assertLess(activation_route.index("PDD01"), activation_route.index("D01"))
        old_route = mvp_route({"B01": {"value": "YES"}}, mood_route_version=PDD_DURATION_ROUTE)
        self.assertLess(old_route.index("B25"), old_route.index("PDD01"))
        self.assertNotIn("PDD01", mvp_route(answers, safety_only=True, mood_route_version=CURRENT_MOOD_ROUTE))
        self.assertNotIn("PDD01", mvp_route(answers, mood_route_version=MOOD_EPISODE_ROUTE))
        s = Session(mood_route_version=CURRENT_MOOD_ROUTE, safety_disposition="urgent_stop")
        self.assertIsNone(s.next_question_id())

    def test_age_wording_and_d01_stay_separate(self):
        original = get_question_spec("D01").text
        for age in (0, 12, 17):
            self.assertIn("persistently irritable", patient_facing_text("PDD01", patient_age=age))
        for age in (18, 30, None, -1, True):
            self.assertNotIn("irritable", patient_facing_text("PDD01", patient_age=age))
        self.assertEqual(patient_facing_text("D01", patient_age=12), original)

    def test_evidence_survives_reload_and_reaches_clinician_outputs(self):
        s = mdd_session(E04="NO")
        s.patient_age = 16
        quote = "I felt irritable most of the day on most days."
        s.store_normalized_answer("PDD01", normalized="YES", raw=quote, evidence=quote)
        restored = session_from_record(_record(s))
        finding = cds_from_session(restored)["chronic_mood"]
        self.assertEqual(finding["status"], "supported")
        self.assertEqual(finding["mood_scope"], "depressed_or_irritable")
        self.assertEqual(finding["evidence"][0]["quote"], quote)
        self.assertIn("persistently irritable", finding["evidence"][0]["question"])
        packet = build_doctor_packet(restored)
        self.assertEqual(packet["chronic_mood"], finding)
        self.assertIn(quote, packet_markdown(packet))
        self.assertEqual(module_spec_for_qid("PDD01")["id"], "past")

    def test_finding_does_not_change_mde_counts_or_diagnosis(self):
        s = mdd_session(E04="NO")
        before = s.mood_assessment()
        for answer in ("YES", "NO", "UNSURE"):
            s.store_normalized_answer("PDD01", normalized=answer)
            after = s.mood_assessment()
            self.assertEqual(after["primary"], before["primary"])
            self.assertEqual(after["criteria"]["major_depressive_episode"]["domain_count"], before["criteria"]["major_depressive_episode"]["domain_count"])
            self.assertNotIn("PDD", after["diagnosis_label"])

    def test_vague_history_or_partial_frequency_cannot_be_model_positive(self):
        spec = get_question_spec("PDD01")
        for reply in ("Depressed for years", "I feel sad", "Low on most days", "Sad most of the day", "Irritable all day every day", "I am not low most of the day on most days", "Low most of the day but only on weekends", "Hopeless all day every day"):
            with self.subTest(reply=reply):
                parsed = parse_normalize_payload(spec, {"normalized": "YES", "evidence": reply}, reply)
                self.assertEqual(parsed["normalized"], "UNSURE")

    def test_pediatric_irritability_can_be_present_without_sadness(self):
        spec = get_question_spec("PDD01").model_copy(update={"metadata": {"allow_irritability": True}})
        reply = "I am not sad, just irritable all day every day."
        result = parse_normalize_payload(spec, {"normalized": "YES", "evidence": reply}, reply)
        self.assertEqual(result["normalized"], "YES")


class ChronicMoodInterviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_age_appropriate_question_and_normalization_use_same_scope(self):
        for age, expected in ((16, "YES"), (30, "UNSURE"), (None, "UNSURE")):
            with self.subTest(age=age):
                s = Session(patient_age=age, current_qid="PDD01", mood_route_version=CURRENT_MOOD_ROUTE)
                question = _fixed_assistant_reply(s)
                self.assertEqual("persistently irritable" in question, age == 16)
                reply = "I felt irritable all day every day."
                client = MagicMock()
                client.chat_json = AsyncMock(return_value={"normalized": "YES", "evidence": reply})
                await _normalize_current_only(client, s, reply)
                self.assertEqual(s.answers["PDD01"]["value"], expected)
                self.assertEqual(set(s.answers), {"PDD01"})
                self.assertEqual(s.answers["PDD01"]["asked"], question)

    async def test_clear_frequency_direct_confirmation_and_chips(self):
        spec = get_question_spec("PDD01")
        for reply in ("Yes", "I felt low most of the day, more days than not for years.", "Yes, most of the day on most days"):
            client = MagicMock()
            client.chat_json = AsyncMock(return_value={"normalized": "YES", "evidence": reply})
            result = await normalize_answer(spec, reply, client)
            self.assertEqual(result["normalized"], "YES", reply)
            self.assertIn(result["evidence"], reply)

    async def test_offline_and_unclear_answers_preserve_uncertainty(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
        result = await normalize_answer(get_question_spec("PDD01"), "Depressed for years", client)
        self.assertEqual(result["normalized"], "UNSURE")
