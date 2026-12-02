import unittest
from unittest.mock import AsyncMock, MagicMock
from karma.mood_mvp_questions import get_question_spec
from karma.normalizer import normalize_answer, parse_normalize_payload


class SpecifierScreenNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_failure_preserves_uncertainty_in_categorical_screens(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
        for qid, expected in (("RC01", "UNSURE"), ("CAT01", "UNCERTAIN"), ("CAT02", "UNCERTAIN"), ("CAT03", "UNCERTAIN"), ("CAT04", "UNCERTAIN")):
            reply = "I cannot describe the timing or number clearly"
            result = await normalize_answer(get_question_spec(qid), reply, client)
            self.assertEqual(result["normalized"], expected)
            self.assertTrue(result["evidence"])

    async def test_unrecognized_model_categories_are_not_stored_as_screen_answers(self):
        reply = "I cannot describe the timing or number clearly"
        for qid, expected in (("RC01", "UNSURE"), ("CAT01", "UNCERTAIN")):
            result = parse_normalize_payload(get_question_spec(qid), {"normalized": "OTHER", "evidence": reply}, reply)
            self.assertEqual(result["normalized"], expected)
