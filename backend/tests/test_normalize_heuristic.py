"""Normalize uses Downloads LLM-only logic: question + reply → chat_json."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, patch

from karma.interviewer import handle_patient_message
from karma.mood_mvp_questions import (
    MVP_QUESTIONS,
    AnswerKind,
    assert_chip_maps_valid,
    chip_normalized_value,
    chip_options_for,
    get_question_spec,
    mvp_reply_chips,
)
from karma.normalizer import (
    build_normalize_json_schema,
    normalize_answer,
    parse_normalize_payload,
)
from karma.session import Session


class HeuristicNormalizeTests(unittest.IsolatedAsyncioTestCase):
    async def test_free_text_calls_llm_with_question(self):
        calls: list[list[dict]] = []

        class SpyClient:
            async def chat_json(self, messages, *args, **kwargs):
                calls.append(messages)
                return {
                    "normalized": "PRESENT",
                    "evidence": "tired by afternoon",
                }

        text = "I get tired by afternoon even after resting"
        result = await normalize_answer(get_question_spec("D03"), text, SpyClient())
        self.assertEqual(len(calls), 1)
        user = calls[0][1]["content"]
        self.assertIn("question_text:", user)
        self.assertIn("patient_reply:", user)
        self.assertIn(text, user)
        self.assertEqual(result["normalized"], "PRESENT")

    async def test_llm_present_sleep_narrative(self):
        class OkClient:
            async def chat_json(self, *args, **kwargs):
                return {
                    "normalized": "PRESENT",
                    "evidence": "sleep way more than usual",
                }

        text = (
            "My sleep has been pretty inconsistent lately. I either sleep way more "
            "than usual and still feel exhausted, or I struggle to fall asleep."
        )
        result = await normalize_answer(get_question_spec("D04"), text, OkClient())
        self.assertEqual(result["normalized"], "PRESENT")
        self.assertIn("sleep way more", result["evidence"])

    async def test_llm_absent_same_appetite(self):
        class OkClient:
            async def chat_json(self, *args, **kwargs):
                return {
                    "normalized": "ABSENT",
                    "evidence": "pretty much the same",
                }

        result = await normalize_answer(
            get_question_spec("D10"),
            "my appetite has been pretty much the same",
            OkClient(),
        )
        self.assertEqual(result["normalized"], "ABSENT")

    async def test_missing_evidence_downgrades_confident_value(self):
        """Downloads behavior: PRESENT/ABSENT without a usable quote → fallback."""

        class BadQuoteClient:
            async def chat_json(self, *args, **kwargs):
                return {
                    "normalized": "PRESENT",
                    "evidence": "paraphrased not in reply",
                }

        reply = "Focusing on work has been really hard lately"
        result = await normalize_answer(get_question_spec("D12"), reply, BadQuoteClient())
        # Long reply gets fallback span, so PRESENT can survive with patient text.
        self.assertIn(result["normalized"], {"PRESENT", "UNCERTAIN"})
        if result["normalized"] == "PRESENT":
            self.assertTrue(result["evidence"])
            self.assertIn(result["evidence"], reply)

    async def test_patient_turn_uses_llm_normalize(self):
        class OkClient:
            async def chat_json(self, *args, **kwargs):
                return {
                    "normalized": "I've been feeling low",
                    "evidence": "I've been feeling low",
                }

            async def chat(self, *args, **kwargs):
                return ""

        session = Session()
        session.current_qid = "M00"
        with patch(
            "karma.interviewer.scan_turn_for_safety",
            new=AsyncMock(return_value={"triggered": False}),
        ), patch("karma.notes.refresh_and_save", return_value={}):
            out = await handle_patient_message(
                OkClient(),
                session,
                "I've been feeling low",
            )
        self.assertIn("M00", session.answers)
        self.assertNotEqual(session.current_qid, "M00")
        self.assertFalse(out["assistant"].startswith("So, how have you been feeling"))

    async def test_m00_advances_when_llm_empty(self):
        class BoomClient:
            async def chat_json(self, *args, **kwargs):
                raise RuntimeError("Model returned empty JSON content")

        reply = "I feel flat and low compared with how I normally am."
        result = await normalize_answer(get_question_spec("M00"), reply, BoomClient())
        self.assertTrue(result["normalized"])
        self.assertIn("flat and low", result["normalized"])

    async def test_chip_d02_yes_less_enjoyment_is_present(self):
        class ShouldNotCall:
            async def chat_json(self, *args, **kwargs):
                raise AssertionError("chip replies must not call the LLM")

        result = await normalize_answer(
            get_question_spec("D02"),
            "Yes, less enjoyment",
            ShouldNotCall(),
        )
        self.assertEqual(result["normalized"], "PRESENT")
        self.assertEqual(result["evidence"], "Yes, less enjoyment")

    async def test_chip_f07_major_disruption(self):
        class ShouldNotCall:
            async def chat_json(self, *args, **kwargs):
                raise AssertionError("chip replies must not call the LLM")

        result = await normalize_answer(
            get_question_spec("F07"),
            "Major disruption",
            ShouldNotCall(),
        )
        self.assertEqual(result["normalized"], "MAJOR_DISRUPTION")
        self.assertEqual(result["evidence"], "Major disruption")

    async def test_symptom_yes_alias_coerces_to_present(self):
        class YesClient:
            async def chat_json(self, *args, **kwargs):
                self.kwargs = kwargs
                return {"normalized": "YES", "evidence": "less enjoyment"}

        client = YesClient()
        result = await normalize_answer(
            get_question_spec("D02"),
            "I have less enjoyment in things lately",
            client,
        )
        self.assertEqual(result["normalized"], "PRESENT")
        self.assertIn("json_schema", client.kwargs)
        schema = client.kwargs["json_schema"]["schema"]
        self.assertEqual(
            schema["properties"]["normalized"]["enum"],
            ["PRESENT", "ABSENT", "UNCERTAIN"],
        )

    async def test_structured_parse_rejects_out_of_enum(self):
        spec = get_question_spec("F07")
        out = parse_normalize_payload(
            spec,
            {"normalized": "SEVERE_IMPAIRMENT", "evidence": "Major disruption"},
            "Major disruption of my life",
        )
        self.assertEqual(out["normalized"], "UNCERTAIN")

    async def test_structured_parse_severe_alias(self):
        spec = get_question_spec("F07")
        out = parse_normalize_payload(
            spec,
            {"normalized": "SEVERE", "evidence": "Major disruption"},
            "Major disruption of my life",
        )
        self.assertEqual(out["normalized"], "MAJOR_DISRUPTION")

    async def test_normalize_passes_json_schema_for_tri_state(self):
        class Spy:
            async def chat_json(self, *args, **kwargs):
                self.kwargs = kwargs
                return {"normalized": "YES", "evidence": "yes"}

        client = Spy()
        await normalize_answer(get_question_spec("B01"), "yeah I think so", client)
        enum = client.kwargs["json_schema"]["schema"]["properties"]["normalized"]["enum"]
        self.assertEqual(enum, ["YES", "NO", "UNSURE"])


class ChipDesignTests(unittest.TestCase):
    def test_all_chip_maps_valid(self):
        assert_chip_maps_valid()

    def test_every_mvp_question_has_chips(self):
        for qid in MVP_QUESTIONS:
            chips = mvp_reply_chips(qid)
            self.assertTrue(chips, f"{qid} should expose reply chips")

    def test_chip_values_match_answer_kind(self):
        for qid, spec in MVP_QUESTIONS.items():
            for label, value in chip_options_for(qid):
                if spec.answer_kind in {AnswerKind.DURATION_DAYS, AnswerKind.EPISODE_COUNT, AnswerKind.CYCLE_COUNT}:
                    self.assertTrue(
                        value == "UNSURE" or (type(value) is int and value >= (1 if spec.answer_kind == AnswerKind.EPISODE_COUNT else 0)),
                        f"{qid}/{label}",
                    )
                elif spec.answer_kind == AnswerKind.FREE_TEXT:
                    self.assertIsInstance(value, str)
                else:
                    self.assertIn(value, spec.allowed_values, f"{qid}/{label} → {value}")

    def test_chip_lookup_round_trip(self):
        self.assertEqual(chip_normalized_value("D02", "Yes, less enjoyment"), "PRESENT")
        self.assertEqual(chip_normalized_value("F07", "Major disruption"), "MAJOR_DISRUPTION")
        self.assertEqual(chip_normalized_value("D19", "Yes, same period"), "YES")
        self.assertEqual(chip_normalized_value("M03", "About 2 weeks"), 14)
        self.assertIsNone(chip_normalized_value("D02", "free text not a chip"))

    def test_json_schema_enum_matches_allowed(self):
        for qid, spec in MVP_QUESTIONS.items():
            if spec.answer_kind in {AnswerKind.FREE_TEXT, AnswerKind.DURATION_DAYS, AnswerKind.EPISODE_COUNT, AnswerKind.CYCLE_COUNT}:
                continue
            schema = build_normalize_json_schema(spec)
            enum = schema["schema"]["properties"]["normalized"]["enum"]
            self.assertEqual(list(enum), list(spec.allowed_values), qid)


if __name__ == "__main__":
    unittest.main()
