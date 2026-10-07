"""Chip / free-text answers must advance even when the LLM is down."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, patch

from karma.interviewer import handle_patient_message
from karma.mood_mvp_questions import get_question_spec
from karma.normalizer import _heuristic_normalize, normalize_answer
from karma.session import Session


class BoomClient:
    async def chat_json(self, *args, **kwargs):
        raise RuntimeError("provider down")

    async def chat(self, *args, **kwargs):
        raise RuntimeError("provider down")


class HeuristicNormalizeTests(unittest.IsolatedAsyncioTestCase):
    def test_m00_chip_heuristic(self):
        spec = get_question_spec("M00")
        hit = _heuristic_normalize(spec, "I've been feeling low")
        self.assertIsNotNone(hit)
        self.assertIn("feeling low", hit["normalized"].lower())

    def test_long_narrative_maps_duration_and_symptoms(self):
        m03 = _heuristic_normalize(
            get_question_spec("M03"),
            "This stretch has been going on for roughly three weeks, maybe a little over.",
        )
        self.assertEqual(m03["normalized"], 21)
        d01 = _heuristic_normalize(
            get_question_spec("D01"),
            "Yes. I'm sad and empty most of the day, and it's different from my usual self.",
        )
        self.assertEqual(d01["normalized"], "PRESENT")
        d02 = _heuristic_normalize(
            get_question_spec("D02"),
            "Now I open Netflix and feel nothing. Nothing is enjoyable the way it used to be.",
        )
        self.assertEqual(d02["normalized"], "PRESENT")

    def test_same_appetite_is_absent_not_present(self):
        """Deploy bug: 'pretty much the same' was forced to PRESENT."""
        d10 = _heuristic_normalize(
            get_question_spec("D10"),
            "my appetite has been pretty much the same",
        )
        self.assertIsNotNone(d10)
        self.assertEqual(d10["normalized"], "ABSENT")

        # Soft path must not invent PRESENT from length alone.
        from karma.normalizer import _soft_content_normalize

        soft = _soft_content_normalize(
            get_question_spec("D10"),
            "my appetite has been pretty much the same",
        )
        self.assertEqual(soft["normalized"], "ABSENT")

        # Bare word "appetite" alone must not count as PRESENT.
        bare = _heuristic_normalize(get_question_spec("D10"), "about my appetite lately")
        self.assertTrue(bare is None or bare["normalized"] != "PRESENT")

    async def test_normalize_works_when_llm_down(self):
        spec = get_question_spec("M00")
        result = await normalize_answer(spec, "I've been feeling low", BoomClient())
        self.assertTrue(result["normalized"])

    async def test_patient_turn_advances_past_m00_without_llm(self):
        session = Session()
        session.current_qid = "M00"
        with patch(
            "karma.interviewer.scan_turn_for_safety",
            new=AsyncMock(return_value={"triggered": False}),
        ), patch("karma.notes.refresh_and_save", return_value={}):
            out = await handle_patient_message(
                BoomClient(),
                session,
                "I've been feeling low",
            )
        self.assertIn("M00", session.answers)
        self.assertNotEqual(session.current_qid, "M00")
        self.assertFalse(out["assistant"].startswith("So, how have you been feeling"))

    async def test_empty_llm_json_does_not_force_uncertain(self):
        """OpenRouter reasoning used to return empty content → UNCERTAIN for all."""

        class EmptyJsonClient:
            async def chat_json(self, *args, **kwargs):
                return {"normalized": "UNCERTAIN", "evidence": ""}

            async def chat(self, *args, **kwargs):
                return ""

        spec = get_question_spec("D01")
        result = await normalize_answer(
            spec,
            "Yes. I'm sad and empty most of the day, and I cry for no clear reason.",
            EmptyJsonClient(),
        )
        self.assertEqual(result["normalized"], "PRESENT")
        self.assertTrue(result["evidence"])

    async def test_free_text_always_calls_llm_with_question(self):
        """Typed answers must hit the LLM with the question wording."""
        calls: list[list[dict]] = []

        class SpyClient:
            async def chat_json(self, messages, *args, **kwargs):
                calls.append(messages)
                return {
                    "normalized": "PRESENT",
                    "evidence": "tired by afternoon",
                }

            async def chat(self, *args, **kwargs):
                return ""

        text = "I get tired by afternoon even after resting"
        result = await normalize_answer(get_question_spec("D03"), text, SpyClient())
        self.assertEqual(len(calls), 1)
        user = calls[0][1]["content"]
        self.assertIn("question_text:", user)
        self.assertIn("patient_reply:", user)
        self.assertIn(text, user)
        self.assertEqual(result["normalized"], "PRESENT")

    async def test_exact_chip_skips_llm(self):
        class FailIfCalled:
            async def chat_json(self, *args, **kwargs):
                raise AssertionError("chip replies must not call LLM")

            async def chat(self, *args, **kwargs):
                raise AssertionError("chip replies must not call LLM")

        result = await normalize_answer(
            get_question_spec("D10"),
            "Appetite is the same",
            FailIfCalled(),
        )
        self.assertEqual(result["normalized"], "ABSENT")

    async def test_llm_present_kept_when_evidence_quote_fails(self):
        class BadQuoteClient:
            async def chat_json(self, *args, **kwargs):
                return {
                    "normalized": "PRESENT",
                    "evidence": "paraphrased not in reply",
                }

            async def chat(self, *args, **kwargs):
                return ""

        reply = "Focusing on work has been really hard lately"
        result = await normalize_answer(get_question_spec("D12"), reply, BadQuoteClient())
        self.assertEqual(result["normalized"], "PRESENT")
        self.assertTrue(result["evidence"])
        self.assertIn("Focusing", result["evidence"])

    async def test_soft_endorsements_not_left_uncertain(self):
        """Inkling often returns UNCERTAIN for mild endorsements — rescue to PRESENT."""

        class UncertainClient:
            async def chat_json(self, *args, **kwargs):
                return {"normalized": "UNCERTAIN", "evidence": ""}

            async def chat(self, *args, **kwargs):
                return ""

        d02 = await normalize_answer(
            get_question_spec("D02"),
            "a little bit mundane",
            UncertainClient(),
        )
        self.assertEqual(d02["normalized"], "PRESENT")
        d03 = await normalize_answer(
            get_question_spec("D03"),
            "okayish but a bit low sometimes",
            UncertainClient(),
        )
        self.assertEqual(d03["normalized"], "PRESENT")

    async def test_clear_sleep_narrative_rescued_from_uncertain(self):
        """Downloads-style LLM PRESENT works; Inkling UNCERTAIN must still rescue."""

        class UncertainClient:
            async def chat_json(self, *args, **kwargs):
                return {
                    "normalized": "UNCERTAIN",
                    "evidence": "My sleep has been pretty inconsistent lately",
                }

            async def chat(self, *args, **kwargs):
                return ""

        text = (
            "My sleep has been pretty inconsistent lately. I either sleep way more "
            "than usual and still feel exhausted, or I struggle to fall asleep "
            "because my mind won't switch off. Sometimes I stay up really late "
            "because I just don't feel tired."
        )
        result = await normalize_answer(get_question_spec("D04"), text, UncertainClient())
        self.assertEqual(result["normalized"], "PRESENT")


if __name__ == "__main__":
    unittest.main()
