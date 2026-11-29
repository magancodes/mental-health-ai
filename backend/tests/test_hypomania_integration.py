import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.clinical import cds_from_session
from karma.interviewer import _fixed_assistant_reply, _normalize_current_only
from karma.mood_mvp_questions import HYPOMANIA_ROUTE, LIFETIME_MANIA_ROUTE, CURRENT_MOOD_ROUTE, chip_options_for
from karma.notes import _record, progress_payload, session_from_record
from karma.session import Session, SESSIONS, get_or_create
from tests.test_assessed_periods import period_answers


def hypomania_session(**overrides):
    return Session(
        mood_route_version=HYPOMANIA_ROUTE,
        answers=period_answers(B26="NO", B03=5, B20="ABSENT", B29="YES", **overrides),
    )


class HypomaniaIntegrationTests(unittest.TestCase):
    def test_new_sessions_and_old_route_resume(self):
        fresh = get_or_create(None)
        SESSIONS.pop(fresh.id)
        self.assertEqual(fresh.mood_route_version, CURRENT_MOOD_ROUTE)
        for version, requires_b29 in ((HYPOMANIA_ROUTE, True), (LIFETIME_MANIA_ROUTE, False)):
            session = hypomania_session()
            session.mood_route_version = version
            session.answers.pop("B29")
            restored = session_from_record(_record(session))
            self.assertEqual("B29" in restored.required_ids(), requires_b29)
            if requires_b29:
                self.assertEqual(restored.next_question_id(), "B29")
                self.assertEqual(progress_payload(restored)["current_qid"], "B29")

    def test_function_question_follows_observable_change_on_both_routes(self):
        for early in (False, True):
            session = hypomania_session()
            if early:
                session.answers.update({
                    "B26": {"value": "UNSURE"}, "B27": {"value": "YES"},
                    "B28": {"value": "Last summer"},
                })
                session.answers.pop("B01")
            route = session.required_ids()
            self.assertEqual(route[route.index("B04") + 1], "B29")
            self.assertEqual(route.count("B29"), 1)

    def test_exact_duration_boundaries(self):
        for days, expected in ((3, False), (4, True), (5, True), (6, True), (7, True)):
            session = hypomania_session()
            session.answers["B03"]["value"] = days
            hypo = session.mood_assessment()["criteria"]["hypomanic_episode"]
            self.assertEqual(hypo["met"], expected)
            self.assertEqual(hypo["duration_days"], days)
        self.assertTrue(set(range(1, 8)).issubset({value for _, value in chip_options_for("B03") if isinstance(value, int)}))

    def test_function_change_cannot_be_inferred_from_observable_change(self):
        for value, expected in (("YES", "met"), ("NO", "not_met"), ("UNSURE", "unknown_incomplete"), (None, "unknown_incomplete")):
            session = hypomania_session()
            if value is None:
                session.answers.pop("B29")
            else:
                session.answers["B29"]["value"] = value
            report = session.mood_assessment()
            self.assertEqual(report["criteria"]["hypomanic_episode"]["status"], expected)
            self.assertEqual(report["criteria"]["hypomanic_episode"]["observable_change"], True)
            if value != "YES":
                self.assertNotEqual(report["primary"], "Bipolar II")
            if value in (None, "UNSURE"):
                self.assertTrue(any("B29" in item for item in report["missing_information"]))
                self.assertEqual(report["differential"], [])

    def test_short_duration_and_confirmed_low_count_raise_alternative(self):
        for short in (True, False):
            session = hypomania_session()
            if short:
                session.answers["B03"]["value"] = 3
            else:
                for qid in ("B06", "B02", "B08", "B09", "B11", "B13"):
                    session.answers[qid]["value"] = "ABSENT"
                session.answers["B12"]["value"] = "PRESENT"
            cds = cds_from_session(session)
            alternative = next(item for item in cds["differential"] if item["diagnosis"] == "Other specified bipolar and related disorder")
            self.assertFalse(alternative["criteria_established"])
            self.assertIn("B29", alternative["evidence_question_ids"])
            self.assertNotEqual(cds["primary"], "Bipolar II")

    def test_missing_features_duration_or_mania_history_remain_unresolved(self):
        for missing in ("B02", "B03", "B25"):
            session = hypomania_session()
            for qid in ("B06", "B02", "B08", "B09", "B11", "B13"):
                session.answers[qid]["value"] = "ABSENT"
            session.answers["B12"]["value"] = "PRESENT"
            session.answers.pop(missing)
            report = session.mood_assessment()
            self.assertNotEqual(report["primary"], "Bipolar II")
            self.assertEqual(report["differential"], [])

    def test_severity_or_causal_concern_prevents_subthreshold_alternative(self):
        for qid, value in (("B20", "PRESENT"), ("B21", "UNCERTAIN"), ("B22", "PRESENT"), ("SUB01", "YES")):
            session = hypomania_session()
            session.answers["B03"]["value"] = 3
            session.answers[qid]["value"] = value
            self.assertEqual(session.mood_assessment()["differential"], [])

    def test_irritable_only_threshold_and_unknown_elevated_mood(self):
        session = hypomania_session()
        session.answers["B05"]["value"] = "ABSENT"
        session.answers["B16"]["value"] = "PRESENT"
        self.assertEqual(session.mood_assessment()["primary"], "Bipolar II")
        session.answers["B08"]["value"] = "ABSENT"
        hypo = session.mood_assessment()["criteria"]["hypomanic_episode"]
        self.assertEqual(hypo["associated_count"], 3)
        self.assertFalse(hypo["met"])
        session.answers["B05"]["value"] = "UNCERTAIN"
        report = session.mood_assessment()
        self.assertEqual(report["criteria"]["hypomanic_episode"]["status"], "unknown_incomplete")
        self.assertEqual(report["differential"], [])


class HypomaniaNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_current_route_replays_to_supported_hypomania(self):
        fixture = hypomania_session()
        fixture.answers["M00"]["value"] = "I've been feeling low"
        fixture.answers["M03"]["value"] = 14
        fixture.answers["B03"]["value"] = 4
        session = Session(mood_route_version=HYPOMANIA_ROUTE)
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Button replies should normalize locally"))
        asked = []
        while qid := session.next_question_id():
            asked.append(qid)
            session.current_qid = qid
            desired = fixture.answers[qid]["value"]
            reply = next(label for label, value in chip_options_for(qid) if value == desired)
            await _normalize_current_only(client, session, reply)
            if qid == "B04":
                self.assertEqual(session.next_question_id(), "B29")
                session = session_from_record(_record(session))
                self.assertEqual(session.next_question_id(), "B29")
        client.chat_json.assert_not_called()
        self.assertEqual(asked.count("B29"), 1)
        self.assertEqual(session.finalize_diagnosis()["primary"], "Bipolar II")
        self.assertEqual(progress_payload(session)["coverage_pct"], 100)

    async def test_exact_buttons_and_function_answer_roundtrip(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Exact buttons normalize locally"))
        session = hypomania_session()
        for qid in ("B03", "B04", "B29"):
            session.answers.pop(qid)
        for qid, reply in (
            ("B03", "4 consecutive days"), ("B04", "Yes"),
            ("B29", "A clear change in my functioning"),
        ):
            session.current_qid = qid
            self.assertTrue(_fixed_assistant_reply(session))
            await _normalize_current_only(client, session, reply)
        client.chat_json.assert_not_called()
        restored = session_from_record(_record(session))
        cds = cds_from_session(restored)
        self.assertEqual(cds["primary"], "Bipolar II")
        self.assertTrue(any("B29" in item["text"] and item["state"] == "present" for item in cds["activation"]["items"]))
        self.assertEqual(restored.answers["B29"]["raw"], "A clear change in my functioning")
