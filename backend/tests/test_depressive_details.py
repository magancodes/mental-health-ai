import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.causality import evidence_hash
from karma.clinical import cds_from_session
from karma.depressive_details import collect_details, validate_details
from karma.interviewer import _normalize_current_only
from karma.mood_mvp_questions import MDD_DISTRESS_ROUTE, get_question_spec, is_answered
from karma.normalizer import normalize_answer, parse_normalize_payload, build_normalize_json_schema
from karma.notes import _record, session_from_record, progress_payload
from karma.packet import build_doctor_packet
from tests.test_mdd_course import mdd_session


def detail(value, quote):
    return {"value": value, "evidence": quote}


class DirectionalDetailsTests(unittest.TestCase):
    def test_opposite_chips_preserve_identical_presence_but_distinct_details(self):
        s = mdd_session()
        count = s.mood_assessment()["criteria"]["major_depressive_episode"]["domain_count"]
        for qid, first, second, field in (("D04", "Sleeping less", "Sleeping more", "sleep_direction"),
                                         ("D10", "Eating much less", "Eating much more", "appetite_direction")):
            for reply, direction in ((first, "DECREASED"), (second, "INCREASED")):
                s.store_normalized_answer(qid, normalized="PRESENT", raw=reply)
                self.assertEqual(s.answers[qid]["value"], "PRESENT")
                self.assertEqual(collect_details(s.answers)[qid]["findings"][field]["value"], direction)
                self.assertEqual(s.mood_assessment()["criteria"]["major_depressive_episode"]["domain_count"], count)

    def test_explicit_weight_details_skip_all_followups_and_survive_reload(self):
        s = mdd_session(E04="NO")
        text = "I lost 3 kg over four weeks"
        details = {"weight_direction": detail("DECREASED", "lost"), "weight_amount": detail(3, "3 kg"),
            "weight_unit": detail("KG", "kg"), "timeframe_amount": detail(4, "four weeks"), "timeframe_unit": detail("WEEKS", "weeks")}
        s.store_normalized_answer("D11", normalized="PRESENT", raw=text, details=details)
        self.assertFalse(any(q.startswith("D11_") for q in s.required_ids()))
        snapshot = evidence_hash(s.answers)
        restored = session_from_record(_record(s))
        self.assertEqual(evidence_hash(restored.answers), snapshot)
        self.assertEqual(collect_details(restored.answers), collect_details(s.answers))
        self.assertEqual(build_doctor_packet(restored)["depressive_details"]["D11"]["findings"]["weight_amount"]["value"], 3)

    def test_partial_weight_answer_asks_only_missing_fields(self):
        s = mdd_session()
        s.store_normalized_answer("D11", normalized="PRESENT", raw="I lost weight", details={"weight_direction": detail("DECREASED", "lost")})
        route = s.required_ids()
        self.assertNotIn("D11_DIRECTION", route)
        self.assertIn("D11_AMOUNT", route)
        self.assertIn("D11_TIMEFRAME", route)
        s.store_normalized_answer("D11_AMOUNT", normalized="3 kg over four weeks", raw="3 kg over four weeks", details={
            "weight_amount": detail(3, "3 kg"), "weight_unit": detail("KG", "kg"),
            "timeframe_amount": detail(4, "four weeks"), "timeframe_unit": detail("WEEKS", "weeks")})
        self.assertNotIn("D11_TIMEFRAME", s.required_ids())

    def test_no_prose_search_or_episode_duration_reuse(self):
        s = mdd_session()
        # Historical prose without validated details is not machine evidence.
        s.store_normalized_answer("D11", normalized="PRESENT", raw="I lost 3 kg over four weeks")
        fields = collect_details(s.answers)["D11"]["findings"]
        self.assertTrue(all(item["value"] is None for item in fields.values()))
        self.assertIn("D11_TIMEFRAME", s.required_ids())
        self.assertIsNone(fields["timeframe_amount"]["value"])

    def test_parent_changes_stale_followup_evidence_without_erasing_it(self):
        s = mdd_session()
        s.store_normalized_answer("D11", normalized="PRESENT", raw="My weight changed")
        s.store_normalized_answer("D11_DIRECTION", normalized="Lost weight", raw="Lost weight")
        self.assertTrue(is_answered(s.answers, "D11_DIRECTION"))
        s.store_normalized_answer("D11", normalized="PRESENT", raw="Actually, another weight change")
        self.assertIn("D11_DIRECTION", s.answers)
        self.assertFalse(is_answered(s.answers, "D11_DIRECTION"))
        self.assertIsNone(collect_details(s.answers)["D11"]["findings"]["weight_direction"]["value"])
        self.assertIn("D11_DIRECTION", s.required_ids())
        cds = cds_from_session(s)
        self.assertLess(cds["completeness_pct"], 100)
        modules = progress_payload(s)["modules"]
        physical = next(module for module in modules if module["id"] == "physical")
        self.assertLess(physical["done"], physical["total"])

    def test_conflicts_stay_unresolved_instead_of_last_answer_winning(self):
        s = mdd_session()
        s.store_normalized_answer("D11", normalized="PRESENT", raw="I lost weight", details={"weight_direction": detail("DECREASED", "lost")})
        s.store_normalized_answer("D11_DIRECTION", normalized="Gained weight", raw="Gained weight")
        group = collect_details(s.answers)["D11"]
        self.assertIsNone(group["findings"]["weight_direction"]["value"])
        self.assertTrue(group["conflicts"])
        self.assertTrue(any("Conflicting weight direction" in text for text in s.mood_assessment()["missing_information"]))

    def test_denials_and_old_routes_do_not_open_unnecessary_followups(self):
        s = mdd_session(D04="ABSENT", D10="ABSENT", D11="ABSENT")
        self.assertFalse(any(q in s.required_ids() for q in ("D04_DETAILS", "D10_DIRECTION", "D11_DIRECTION", "D11_AMOUNT", "D11_TIMEFRAME")))
        s.mood_route_version = MDD_DISTRESS_ROUTE
        s.store_normalized_answer("D11", normalized="PRESENT")
        self.assertNotIn("D11_DIRECTION", s.required_ids())

    def test_unknown_followups_end_turns_but_leave_missing_information(self):
        s = mdd_session(D11="PRESENT")
        for qid in ("D11_DIRECTION", "D11_AMOUNT", "D11_TIMEFRAME"):
            s.store_normalized_answer(qid, normalized="Not sure", raw="Not sure")
            self.assertTrue(is_answered(s.answers, qid))
        self.assertTrue(collect_details(s.answers)["D11"]["missing_fields"])


class DetailNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_parent_reply_reuses_details_in_one_model_call(self):
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"normalized": "PRESENT", "evidence": "lost 3 kg", "details": {
            "weight_direction": detail("DECREASED", "lost"), "weight_amount": detail(3, "3 kg"),
            "weight_unit": detail("KG", "kg"), "timeframe_amount": detail(4, "four weeks"), "timeframe_unit": detail("WEEKS", "weeks")}})
        s = mdd_session()
        s.current_qid = "D11"
        await _normalize_current_only(client, s, "I lost 3 kg over four weeks")
        self.assertEqual(client.chat_json.await_count, 1)
        self.assertEqual(len(s.answers["D11"]["details"]), 5)
        self.assertFalse(any(q.startswith("D11_") for q in s.required_ids()))

    async def test_chips_preserve_direction_without_model(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("button"))
        r = await normalize_answer(get_question_spec("D10"), "Eating much more", client)
        self.assertEqual(r["normalized"], "PRESENT")
        self.assertEqual(r["details"]["appetite_direction"]["value"], "INCREASED")
        client.chat_json.assert_not_called()

    def test_unquoted_invalid_or_unaddressed_fields_are_not_evidence(self):
        raw = {"weight_amount": detail(-3, "3 kg"), "weight_unit": detail("KG", "pounds"),
            "timeframe_amount": detail(True, "3 kg"), "timeframe_unit": detail("CENTURIES", "3 kg")}
        self.assertEqual(validate_details("D11", raw, "3 kg"), {})
        r = parse_normalize_payload(get_question_spec("D04"), {"normalized": "PRESENT", "evidence": "sleep changed",
            "details": {"sleep_direction": detail("UNKNOWN", "sleep changed"), "sleep_patterns": detail([], "sleep changed")}}, "My sleep changed")
        self.assertEqual(r["details"], {})
        self.assertIn("details", build_normalize_json_schema(get_question_spec("D11"))["schema"]["required"])

    async def test_offline_keeps_unknown_details_and_original_presence(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
        r = await normalize_answer(get_question_spec("D11_AMOUNT"), "I cannot estimate it", client)
        s = mdd_session(D11="PRESENT")
        s.store_normalized_answer("D11_AMOUNT", normalized=r["normalized"], raw="I cannot estimate it", details=r.get("details"))
        self.assertEqual(s.answers["D11"]["value"], "PRESENT")
        self.assertFalse(s.answers["D11_AMOUNT"]["details"])
