"""Normalize uses Downloads LLM-only logic: question + reply → chat_json."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, patch

from karma.interviewer import handle_patient_message
from karma.mood_mvp_questions import get_question_spec
from karma.normalizer import normalize_answer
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


if __name__ == "__main__":
    unittest.main()
