"""Clinician AI rationale for Mood MVP engine results."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.notes import (
    build_cds_ai_rationale_fallback,
    write_cds_ai_rationale,
)
from karma.packet import build_doctor_packet, packet_markdown
from karma.session import Session
from tests.test_mood_mvp_one_question import _mdd_session_answers


class CdsAiRationaleTests(unittest.IsolatedAsyncioTestCase):
    def _complete_mdd_session(self) -> Session:
        session = Session()
        session.answers = _mdd_session_answers()
        session.complete = True
        session.finalize_diagnosis()
        return session

    def _incomplete_exclusion_unsure_session(self) -> Session:
        """MDE looks met, but SUB01=UNSURE → Incomplete assessment."""
        session = Session()
        answers = _mdd_session_answers()
        answers["SUB01"] = {
            "value": "UNSURE",
            "feature": "possible_substance_contribution",
            "evidence": "maybe some cannabis",
        }
        session.answers = answers
        session.complete = True
        session.finalize_diagnosis()
        return session

    def test_fallback_explains_mdd_direction(self):
        session = self._complete_mdd_session()
        rationale = build_cds_ai_rationale_fallback(session)
        self.assertEqual(rationale["primary"], "MDD")
        self.assertIn("MDD", rationale["engine_result"])
        self.assertTrue(rationale["summary"])
        self.assertTrue(rationale.get("lead"))
        self.assertTrue(rationale.get("sections"))
        self.assertEqual(rationale["schema_version"], 2)
        self.assertEqual(rationale["source"], "fallback")
        self.assertTrue(rationale["key_factors"] or rationale["caveats"])
        # Finalized MDD should not need a missing checklist.
        self.assertEqual(rationale.get("still_missing") or [], [])
        # Wording should avoid clustered parenthetical style.
        blob = " ".join(
            [rationale.get("lead") or ""]
            + [s.get("body") or "" for s in rationale.get("sections") or []]
        ).lower()
        self.assertIn("depressive", blob)
        self.assertNotIn("7/9", blob)

    def test_fallback_incomplete_lists_what_is_still_missing(self):
        session = self._incomplete_exclusion_unsure_session()
        self.assertEqual(session.diagnosis, "Incomplete assessment")
        rationale = build_cds_ai_rationale_fallback(session)
        self.assertEqual(rationale["primary"], "Incomplete assessment")
        missing = rationale.get("still_missing") or []
        self.assertTrue(missing, "expected still_missing bullets for incomplete result")
        blob = " ".join(missing).lower()
        self.assertTrue(
            "unsure" in blob or "exclusion" in blob or "substance" in blob or "sub01" in blob,
            f"expected exclusion gap in still_missing, got: {missing}",
        )

    async def test_write_uses_llm_when_available(self):
        session = self._complete_mdd_session()
        client = MagicMock()
        client.chat_json = AsyncMock(
            return_value={
                "headline": "Why Major Depressive Disorder",
                "lead": (
                    "The engine supports a provisional MDD direction because a current "
                    "major depressive episode is met and bipolar features are not established."
                ),
                "sections": [
                    {
                        "title": "Depressive episode",
                        "body": (
                            "Seven of nine symptom domains are present, including core "
                            "low mood and anhedonia, lasting about three weeks with impairment."
                        ),
                    },
                    {
                        "title": "Bipolar / activation",
                        "body": "The lifetime activation gate is closed.",
                    },
                ],
                "key_factors": [
                    "Major depressive episode met",
                    "Lifetime activation gate closed",
                    "Exclusions cleared",
                ],
                "still_missing": [],
                "caveats": [
                    "Provisional screening only — clinician verification required."
                ],
            }
        )
        out = await write_cds_ai_rationale(client, session)
        self.assertIsNotNone(out)
        self.assertEqual(out["source"], "ai")
        self.assertIn("MDD", out["summary"] + out["headline"] + out.get("lead", ""))
        self.assertEqual(session.cds_ai_rationale["headline"], "Why Major Depressive Disorder")
        self.assertEqual(len(session.cds_ai_rationale["key_factors"]), 3)
        self.assertEqual(len(session.cds_ai_rationale["sections"]), 2)
        self.assertEqual(session.cds_ai_rationale.get("still_missing") or [], [])
        self.assertEqual(session.cds_ai_rationale.get("schema_version"), 2)
    async def test_write_merges_still_missing_for_incomplete(self):
        session = self._incomplete_exclusion_unsure_session()
        client = MagicMock()
        client.chat_json = AsyncMock(
            return_value={
                "headline": "Why Incomplete assessment",
                "summary": (
                    "Depressive criteria appear met, but causality screens were not "
                    "cleared, so the engine did not finalize MDD."
                ),
                "key_factors": ["MDE symptom criteria met", "B01 closed"],
                "still_missing": [
                    "Clarify substance contribution before labeling primary MDD"
                ],
                "caveats": ["Provisional screening only."],
            }
        )
        out = await write_cds_ai_rationale(client, session)
        self.assertIsNotNone(out)
        self.assertEqual(out["source"], "ai")
        missing = out.get("still_missing") or []
        self.assertTrue(missing)
        blob = " ".join(missing).lower()
        self.assertTrue(
            "substance" in blob or "clarify" in blob or "unsure" in blob,
            f"expected still_missing content, got: {missing}",
        )

    async def test_write_skips_incomplete_interview(self):
        session = Session()
        session.answers = {
            "M00": {"value": "low", "feature": "presenting_mood_concern"},
        }
        session.complete = False
        client = MagicMock()
        client.chat_json = AsyncMock()
        out = await write_cds_ai_rationale(client, session)
        self.assertIsNone(out)
        client.chat_json.assert_not_called()

    async def test_write_falls_back_on_llm_error(self):
        session = self._complete_mdd_session()
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("model down"))
        out = await write_cds_ai_rationale(client, session)
        self.assertIsNotNone(out)
        self.assertEqual(out["source"], "fallback")
        self.assertTrue(out["summary"])

    def test_packet_includes_ai_rationale(self):
        session = self._incomplete_exclusion_unsure_session()
        session.cds_ai_rationale = build_cds_ai_rationale_fallback(session)
        packet = build_doctor_packet(session)
        self.assertIsInstance(packet.get("ai_rationale"), dict)
        md = packet_markdown(packet)
        self.assertIn("AI clinical rationale", md)
        self.assertIn("What is still missing", md)
        self.assertIn(session.cds_ai_rationale["summary"][:40], md)


if __name__ == "__main__":
    unittest.main()
