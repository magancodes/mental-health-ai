"""Evidence extraction: relevant verbatim spans from long patient replies."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.mood_mvp_questions import get_question_spec
from karma.normalizer import (
    _coerce_evidence,
    _fallback_span_for_long_reply,
    _find_verbatim,
    normalize_answer,
)
from karma.notes import _compact_answers
from karma.session import Session


LONG_REPLY_SLEEP = (
    "Work has been fine and my appetite is okay, I still meet friends sometimes. "
    "The main thing is I haven't been sleeping well at all — I wake up around 4am "
    "and can't get back to sleep, then drag through the day. "
    "Otherwise money stress is the same as always."
)

LONG_REPLY_MIXED = (
    "Lately everything feels heavy. I've been really low most mornings, "
    "nothing feels enjoyable anymore, and I'm exhausted. "
    "Also my cousin visited last week which was nice. "
    "Oh and I sleep maybe four hours a night."
)


class EvidenceExtractionTests(unittest.IsolatedAsyncioTestCase):
    def test_find_verbatim_exact(self):
        reply = LONG_REPLY_SLEEP
        quote = "I haven't been sleeping well at all"
        self.assertEqual(_find_verbatim(reply, quote), quote)

    def test_find_verbatim_whitespace_and_case(self):
        reply = LONG_REPLY_SLEEP
        # Model often collapses whitespace / changes case.
        messy = "i haven't been   sleeping well at all"
        found = _find_verbatim(reply, messy)
        self.assertTrue(found)
        self.assertIn("sleeping well", found.lower())
        self.assertIn(found, reply)

    def test_find_verbatim_rejects_paraphrase(self):
        reply = LONG_REPLY_SLEEP
        # Pure paraphrase with no shared multi-word span should fail exact path;
        # soft partial may still recover via shared words like "sleeping".
        found = _find_verbatim(reply, "insomnia every night without rest")
        # Either empty or a real substring of reply — never invented text.
        self.assertTrue(found == "" or found in reply)

    def test_coerce_strips_wrapping_quotes(self):
        reply = 'She said "I feel worthless" yesterday'
        self.assertEqual(_coerce_evidence(reply, '"I feel worthless"'), "I feel worthless")

    def test_fallback_span_prefers_hint_region(self):
        span = _fallback_span_for_long_reply(LONG_REPLY_SLEEP, "sleeping well wake up")
        self.assertTrue(span)
        self.assertIn(span, LONG_REPLY_SLEEP)
        self.assertTrue("sleep" in span.lower() or "4am" in span.lower() or "wake" in span.lower())
        self.assertLessEqual(len(span), 280)

    async def test_normalize_long_reply_keeps_relevant_evidence(self):
        """LLM returns the sleep span from a multi-topic reply → must stay verbatim."""
        spec = get_question_spec("D04")  # sleep_change
        client = MagicMock()
        client.chat_json = AsyncMock(
            return_value={
                "normalized": "PRESENT",
                "evidence": "I haven't been sleeping well at all — I wake up around 4am",
            }
        )
        result = await normalize_answer(spec, LONG_REPLY_SLEEP, client)
        self.assertEqual(result["normalized"], "PRESENT")
        self.assertTrue(result["evidence"])
        self.assertIn(result["evidence"], LONG_REPLY_SLEEP)
        self.assertIn("sleep", result["evidence"].lower())
        # Must not dump the whole multi-topic reply as evidence.
        self.assertLess(len(result["evidence"]), len(LONG_REPLY_SLEEP))
        self.assertNotIn("cousin", result["evidence"].lower())

    async def test_normalize_paraphrased_evidence_recovers_span(self):
        """If the model paraphrases, we still keep a patient-authored quote on long replies."""
        spec = get_question_spec("D01")
        client = MagicMock()
        client.chat_json = AsyncMock(
            return_value={
                "normalized": "PRESENT",
                # Paraphrase — not contiguous in the reply.
                "evidence": "patient reports depressed mood in the mornings",
            }
        )
        result = await normalize_answer(spec, LONG_REPLY_MIXED, client)
        self.assertEqual(result["normalized"], "PRESENT")
        self.assertTrue(result["evidence"])
        self.assertIn(result["evidence"], LONG_REPLY_MIXED)

    async def test_normalize_does_not_use_offtopic_whole_reply(self):
        """Sleep question should store a sleep-related span, not the cousin sentence alone."""
        spec = get_question_spec("D04")
        client = MagicMock()
        client.chat_json = AsyncMock(
            return_value={
                "normalized": "PRESENT",
                "evidence": "I sleep maybe four hours a night",
            }
        )
        result = await normalize_answer(spec, LONG_REPLY_MIXED, client)
        self.assertEqual(result["normalized"], "PRESENT")
        self.assertIn("sleep", result["evidence"].lower())
        self.assertNotIn("cousin", result["evidence"].lower())

    def test_compact_answers_preserves_evidence_and_raw(self):
        s = Session()
        s.answers["D04"] = {
            "value": "PRESENT",
            "feature": "sleep_change",
            "evidence": "wake up around 4am",
            "raw": LONG_REPLY_SLEEP,
            "asked": "How has your sleep been?",
            "source": "normalize",
        }
        compact = _compact_answers(s)
        self.assertEqual(compact["D04"]["evidence"], "wake up around 4am")
        self.assertTrue(compact["D04"]["raw"])
        self.assertEqual(compact["D04"]["feature"], "sleep_change")


if __name__ == "__main__":
    unittest.main()
