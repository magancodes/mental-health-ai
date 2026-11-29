import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.clinical import cds_from_session
from karma.mood_mvp_questions import MDD_COURSE_ROUTE, get_question_spec
from karma.mood_rules import features_from_answers, mde_gate_criteria
from karma.normalizer import normalize_answer, _kind_instructions
from karma.notes import _record, session_from_record, _cds_rationale_context, _still_missing_items
from karma.packet import build_doctor_packet
from tests.test_mdd_course import mdd_session


class DepressiveDistressTests(unittest.TestCase):
    def test_three_valued_or_truth_table(self):
        for impairment in ("NONE_OR_MINIMAL", "CLEAR_BUT_MANAGEABLE", "MAJOR_DISRUPTION", "UNCERTAIN", None):
            for distress in ("YES", "NO", "UNSURE", None):
                with self.subTest(impairment=impairment, distress=distress):
                    s = mdd_session(F07=impairment, F08=distress, E04="NO")
                    gate = s.mood_assessment()["criteria"]["major_depressive_episode"]
                    expected = (True if impairment in {"CLEAR_BUT_MANAGEABLE", "MAJOR_DISRUPTION"} or distress == "YES"
                                else False if impairment == "NONE_OR_MINIMAL" and distress == "NO" else None)
                    self.assertIs(gate["distress_or_impairment"], expected)
                    self.assertEqual(gate["symptom_met"], expected is True)
                    self.assertEqual(gate["status"], "met" if expected is True else "subthreshold" if expected is False else "unknown_incomplete")

    def test_distress_alone_supports_mdd_and_episode_specifier_scope(self):
        s = mdd_session(F07="NONE_OR_MINIMAL", F08="YES", E04="NO")
        r = s.mood_assessment()
        self.assertEqual(r["primary"], "MDD")
        self.assertEqual(r["course"], "single_episode")
        self.assertEqual(r["episode_classification"]["type"], "depressed")
        self.assertEqual(r["anxious_distress"]["episode_scope"], "assessed_depression")
        self.assertFalse(r["criteria"]["major_depressive_episode"]["impairment"])
        cds = cds_from_session(s)
        self.assertTrue(cds["mde"]["distress_or_impairment"])
        self.assertTrue(next(row for row in cds["mde"]["items"] if "F08 / F07" in row["text"])["ok"])

    def test_distress_does_not_increase_symptom_count_or_replace_other_gates(self):
        s = mdd_session(F07="NONE_OR_MINIMAL", F08="YES")
        count = s.mood_assessment()["criteria"]["major_depressive_episode"]["domain_count"]
        s.store_normalized_answer("F08", normalized="NO")
        self.assertEqual(s.mood_assessment()["criteria"]["major_depressive_episode"]["domain_count"], count)
        s.store_normalized_answer("F08", normalized="YES")
        s.store_normalized_answer("D20", normalized="NO")
        self.assertNotEqual(s.mood_assessment()["primary"], "MDD")

    def test_new_question_follows_f07_and_old_route_is_preserved(self):
        s = mdd_session()
        route = s.required_ids()
        self.assertEqual(route[route.index("F07") + 1], "F08")
        self.assertEqual(route.count("F08"), 1)
        s.mood_route_version = MDD_COURSE_ROUTE
        self.assertNotIn("F08", s.required_ids())
        s.store_normalized_answer("F07", normalized="NONE_OR_MINIMAL")
        s.store_normalized_answer("F08", normalized="YES")
        self.assertEqual(s.mood_assessment()["criteria"]["major_depressive_episode"]["eligibility_policy"], "legacy_impairment_only")
        self.assertNotEqual(s.mood_assessment()["primary"], "MDD")

    def test_saved_packet_and_missing_information_use_combined_criterion(self):
        s = mdd_session(F07="NONE_OR_MINIMAL", F08="YES", E04="NO", D20="NO")
        restored = session_from_record(_record(s))
        packet = build_doctor_packet(restored)
        self.assertTrue(packet["depressive_impact"]["distress_or_impairment"])
        self.assertFalse(packet["depressive_impact"]["impairment_finding"])
        gaps = _still_missing_items(_cds_rationale_context(restored))
        self.assertFalse(any("functional impairment (F07) not established" in gap for gap in gaps))
        s = mdd_session(F07="NONE_OR_MINIMAL", F08="UNSURE")
        self.assertTrue(any("distress or impairment" in gap for gap in s.mood_assessment()["missing_information"]))

    def test_direct_gate_accepts_distress(self):
        features = features_from_answers(mdd_session(F07="NONE_OR_MINIMAL", F08="YES").answers)
        self.assertTrue(mde_gate_criteria(features)["symptom_met"])


class DistressNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_buttons_normalize_locally_and_functioning_is_not_distress(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("button should be local"))
        for text, value in (("Yes", "YES"), ("No", "NO"), ("Not sure", "UNSURE")):
            result = await normalize_answer(get_question_spec("F08"), text, client)
            self.assertEqual(result["normalized"], value)
        client.chat_json.assert_not_called()
        instructions = _kind_instructions(get_question_spec("F08"))
        self.assertIn("SAME depressive period", instructions)
        self.assertIn("Preserved work or daily functioning does not deny distress", instructions)

    async def test_scoped_free_text_and_unavailable_model(self):
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"normalized": "YES", "evidence": "deeply distressed"})
        result = await normalize_answer(get_question_spec("F08"), "I kept working but was deeply distressed during that period", client)
        self.assertEqual(result["normalized"], "YES")
        client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
        result = await normalize_answer(get_question_spec("F08"), "I could still work", client)
        self.assertEqual(result["normalized"], "UNSURE")
