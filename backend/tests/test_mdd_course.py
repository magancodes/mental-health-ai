import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.clinical import cds_from_session
from karma.mood_mvp_questions import (
    CAUSAL_TIMELINE_ROUTE, CURRENT_MOOD_ROUTE, MVP_QUESTIONS, get_question_spec,
)
from karma.normalizer import normalize_answer, parse_normalize_payload, build_normalize_json_schema
from karma.notes import _patient_provisional, _record, session_from_record, progress_payload
from karma.packet import build_doctor_packet
from karma.session import Session
from tests.test_mood_mvp_one_question import _mdd_session_answers


def mdd_session(**history):
    from karma.specifier_config import make_config
    from karma.mood_mvp_questions import DIAGNOSTIC_BOUNDARY_ROUTE
    s = Session(answers=_mdd_session_answers(), mood_route_version=CURRENT_MOOD_ROUTE,
        assessment_config=make_config(DIAGNOSTIC_BOUNDARY_ROUTE))
    # Explicit button evidence supplies directional details on the current route.
    for qid, reply in (("D04", "Sleeping less"), ("D10", "Eating much less")):
        s.store_normalized_answer(qid, normalized="PRESENT", raw=reply, evidence=reply)
    for qid, value in {
        "B26": "NO", "D21": "CURRENT", "SUB01_DEP": "NO", "MED01_DEP": "NO",
        "MEDC01_DEP": "NO", "MX01_DEP": "NO", "F08": "NO", "SEA01": "NO", "PP01": "NO",
        "PM00": "NO",
        "PDD01": "NO",
        "ST01": "NO",
        "AGE01":"UNSURE",
        **{f"A0{i}_DEP": "ABSENT" for i in range(1, 6)}, **history,
    }.items():
        s.store_normalized_answer(qid, normalized=value)
    return s


class MddCourseTests(unittest.TestCase):
    def test_negative_history_skips_count_and_recovery(self):
        s = mdd_session()
        self.assertEqual(s.next_question_id(), "E04")
        s.store_normalized_answer("E04", normalized="NO")
        self.assertIsNone(s.next_question_id())
        self.assertEqual(s.mood_assessment()["course"], "single_episode")
        self.assertFalse({"E01", "E02", "E03", "E06"} & set(s.required_ids()))

    def test_conditional_recurrent_route_and_evidence(self):
        s = mdd_session(E04="YES")
        for qid, value in (("E01", 2), ("E02", "YES"), ("E03", "AT_LEAST_TWO_MONTHS")):
            self.assertEqual(s.next_question_id(), qid)
            s.store_normalized_answer(qid, normalized=value, evidence=str(value))
        r = s.mood_assessment()
        self.assertIsNone(s.next_question_id())
        self.assertEqual(r["primary"], "MDD")
        self.assertEqual(r["course"], "recurrent")
        self.assertTrue(r["course_assessment"]["episode_separation_established"])
        self.assertEqual(r["course_assessment"]["distinct_major_depressive_episodes"], 2)
        self.assertEqual(len(r["course_assessment"]["evidence"]), 4)
        self.assertIn("recurrent", r["diagnosis_label"])

    def test_uncertain_count_does_not_establish_recurrence(self):
        s = mdd_session(E04="YES", E01="UNSURE")
        self.assertNotIn("E02", s.required_ids())
        self.assertEqual(s.mood_assessment()["course"], "not_yet_determined")
        self.assertTrue(s.mood_assessment()["course_assessment"]["missing_information"])

    def test_inadequate_or_unknown_separation_remains_unresolved(self):
        for recovery, interval in (("NO", None), ("UNSURE", "AT_LEAST_TWO_MONTHS"),
                                   ("YES", "LESS_THAN_TWO_MONTHS"), ("YES", "UNSURE")):
            with self.subTest(recovery=recovery, interval=interval):
                s = mdd_session(E04="YES", E01=3, E02=recovery)
                if interval:
                    s.store_normalized_answer("E03", normalized=interval)
                r = s.mood_assessment()
                self.assertEqual(r["course"], "not_yet_determined")
                self.assertIsNone(r["course_assessment"]["distinct_major_depressive_episodes"])
                self.assertTrue(r["missing_information"])
                if recovery == "NO":
                    self.assertNotIn("E03", s.required_ids())

    def test_conflicting_history_does_not_get_single_episode_label(self):
        s = mdd_session(E04="NO", E01=2)
        r = s.mood_assessment()
        self.assertEqual(r["course"], "not_yet_determined")
        self.assertTrue(r["course_assessment"]["conflicts"])

    def test_earlier_low_spells_do_not_count_as_additional_mdes(self):
        s = mdd_session(E04="YES", E01=1)
        self.assertEqual(s.mood_assessment()["course"], "single_episode")
        self.assertNotIn("E02", s.required_ids())

    def test_history_is_not_applied_to_non_mdd_or_older_routes(self):
        s = mdd_session(E04="YES", E01=2, E02="YES", E03="AT_LEAST_TWO_MONTHS")
        s.store_normalized_answer("D20", normalized="NO")
        self.assertNotIn("E04", s.required_ids())
        self.assertEqual(s.mood_assessment()["course"], "not_yet_determined")
        s = mdd_session()
        s.mood_route_version = CAUSAL_TIMELINE_ROUTE
        self.assertNotIn("E04", s.required_ids())
        self.assertIsNone(s.mood_assessment()["course_assessment"])

    def test_round_trip_packet_cds_and_patient_view(self):
        s = mdd_session(E04="YES", E01=2, E02="YES", E03="AT_LEAST_TWO_MONTHS")
        restored = session_from_record(_record(s))
        self.assertEqual(restored.mood_route_version, CURRENT_MOOD_ROUTE)
        self.assertEqual(restored.mood_assessment()["course"], "recurrent")
        self.assertEqual(cds_from_session(restored)["course"], "recurrent")
        self.assertEqual(build_doctor_packet(restored)["course"], "recurrent")
        self.assertIn("separate qualifying depressive episodes", _patient_provisional(restored)["impression_sentence"])
        modules = progress_payload(restored)["modules"]
        self.assertTrue(any(item["question_id"] == "E04" for m in modules for item in m["items"]))

    def test_rapid_cycling_history_is_not_added_to_the_mdd_route(self):
        s = mdd_session()
        self.assertNotIn("E06", s.required_ids())
        from karma.specifier_config import make_config
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
        self.assertNotIn("E06", s.required_ids())
        self.assertNotIn("E05", MVP_QUESTIONS)
        self.assertIn("separate depressive episodes", get_question_spec("E01").text)


class CourseNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_chips_and_exact_count_do_not_need_model(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("local response"))
        for qid, text, value in (("E04", "No", "NO"), ("E01", "Two episodes in total", 2),
                                  ("E01", "7", 7), ("E03", "At least two months", "AT_LEAST_TWO_MONTHS")):
            result = await normalize_answer(get_question_spec(qid), text, client)
            self.assertEqual(result["normalized"], value)
        client.chat_json.assert_not_called()

    async def test_free_text_and_offline_unknowns(self):
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"normalized": "AT_LEAST_TWO_MONTHS", "evidence": "three months"})
        result = await normalize_answer(get_question_spec("E03"), "At least three months each time", client)
        self.assertEqual(result["normalized"], "AT_LEAST_TWO_MONTHS")
        client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
        result = await normalize_answer(get_question_spec("E01"), "Maybe a couple, I cannot tell", client)
        self.assertEqual(result["normalized"], "UNSURE")

    def test_invalid_counts_and_interval_values_are_not_accepted(self):
        for value in (True, 0, -1, 2.5, "2-3", "TWO"):
            result = parse_normalize_payload(get_question_spec("E01"), {"normalized": value}, "not sure")
            self.assertEqual(result["normalized"], "UNSURE")
        result = parse_normalize_payload(get_question_spec("E03"), {"normalized": "YES"}, "not sure")
        self.assertEqual(result["normalized"], "UNSURE")
        schema = build_normalize_json_schema(get_question_spec("E01"))
        self.assertIn("anyOf", schema["schema"]["properties"]["normalized"] if "schema" in schema else schema["properties"]["normalized"])
