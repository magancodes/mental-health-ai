"""Clinician AI rationale for Mood MVP engine results."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.notes import (
    _dedupe_still_missing,
    _merge_still_missing,
    _still_missing_items,
    _strip_still_missing_sections,
    build_cds_ai_rationale_fallback,
    write_cds_ai_rationale,
)
from karma.packet import build_doctor_packet, packet_markdown
from karma.session import Session
from tests.test_mood_mvp_one_question import _mdd_session_answers


class CdsAiRationaleTests(unittest.IsolatedAsyncioTestCase):
    def test_duration_gap_uses_complete_gate_and_supports_legacy_reports(self):
        for duration_fields, expects_gap in (
            ({"duration_gate": True, "duration_or_hospitalization": False}, False),
            ({"duration_gate": False, "duration_or_hospitalization": False}, True),
            ({"duration_or_hospitalization": True}, False),
            ({"duration_or_hospitalization": False}, True),
        ):
            with self.subTest(duration_fields=duration_fields):
                missing = _still_missing_items({
                    "primary": "Evaluate mania",
                    "criteria": {"manic_episode": duration_fields},
                })
                duration_gaps = [item for item in missing if "Mania duration" in item]
                self.assertEqual(bool(duration_gaps), expects_gap)
                if expects_gap:
                    self.assertIn("psychosis exception", duration_gaps[0])

    def _complete_mdd_session(self) -> Session:
        session = Session()
        session.answers = _mdd_session_answers()
        session.complete = True
        session.finalize_diagnosis()
        return session

    def _incomplete_exclusion_unsure_session(self) -> Session:
        """MDE looks met, but SUB01=UNSURE → Causality hold (finished screen)."""
        session = Session()
        answers = _mdd_session_answers()
        answers["SUB01"] = {
            "value": "UNSURE",
            "feature": "possible_substance_contribution",
            "evidence": "maybe some cannabis",
        }
        from karma.mood_mvp_questions import RULE_OUT_FOLLOWUPS, MVP_QUESTIONS
        for qid in RULE_OUT_FOLLOWUPS["SUB01"]:
            answers[qid] = {"value": "UNSURE", "feature": MVP_QUESTIONS[qid].feature}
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
        self.assertEqual(rationale["schema_version"], 9)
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
        self.assertEqual(session.diagnosis, "Causality hold")
        rationale = build_cds_ai_rationale_fallback(session)
        self.assertEqual(rationale["primary"], "Causality hold")
        missing = rationale.get("still_missing") or []
        self.assertTrue(missing, "expected still_missing bullets for causality hold")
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
        self.assertEqual(out["primary"], "MDD")
        self.assertIn("Major Depressive Disorder", out["lead"])
        self.assertEqual(session.cds_ai_rationale["headline"], "Why Major Depressive Disorder")
        self.assertEqual(len(session.cds_ai_rationale["key_factors"]), 3)
        self.assertEqual(len(session.cds_ai_rationale["sections"]), 2)
        self.assertEqual(session.cds_ai_rationale.get("still_missing") or [], [])
        self.assertEqual(session.cds_ai_rationale.get("schema_version"), 9)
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
                "sections": [
                    {
                        "title": "What still blocks finalization",
                        "body": "Substance contribution remains unclear.",
                    },
                    {
                        "title": "Depressive episode",
                        "body": "Symptom domains support an MDE picture.",
                    },
                ],
                "key_factors": ["MDE symptom criteria met", "B01 closed"],
                "still_missing": [
                    "Clarify substance contribution before labeling primary MDD",
                    "Substance causality still uncertain — hold MDD",
                    "Major exclusions not cleared",
                ],
                "caveats": [
                    "Substance contribution (SUB01) still unsure",
                    "Provisional screening only.",
                ],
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
        # Paraphrases of the same exclusion collapse to one bullet.
        substance_hits = sum(
            1
            for m in missing
            if "substance" in m.lower() or "sub01" in m.lower()
        )
        self.assertGreaterEqual(substance_hits, 1)
        self.assertEqual(sum("SUB01" in item for item in missing), 1, f"duplicate screen gaps: {missing}")
        self.assertTrue(any("SUB02" in item for item in missing))
        self.assertFalse(
            any("major exclusions" in m.lower() for m in missing),
            f"generic exclusion should drop when SUB01 is listed: {missing}",
        )
        titles = [s.get("title") for s in out.get("sections") or []]
        self.assertNotIn("What still blocks finalization", titles)
        caveats_blob = " ".join(out.get("caveats") or []).lower()
        self.assertNotIn("sub01", caveats_blob)

    def test_dedupe_still_missing_collapses_paraphrases(self):
        items = [
            "Substance causality screen (SUB01): still UNSURE — clarify before finalizing",
            "Clarify substance contribution before labeling primary MDD",
            "Major exclusions not cleared (unanswered) — blocks MDD finalization",
            "Clinically significant functional impairment (F07) not established",
            "MDE remains subthreshold — full episode criteria not met",
            "Provisional direction not established — criteria incomplete",
        ]
        out = _dedupe_still_missing(items)
        blob = " ".join(out).lower()
        self.assertEqual(
            sum(1 for m in out if "substance" in m.lower() or "sub01" in m.lower()),
            1,
        )
        self.assertIn("sub01", blob)
        self.assertNotIn("major exclusions", blob)
        self.assertEqual(
            sum(1 for m in out if "f07" in m.lower() or "impairment" in m.lower()),
            1,
        )
        self.assertFalse(any(m.lower().startswith("provisional") for m in out))

    def test_merge_prefers_deterministic_specificity(self):
        merged = _merge_still_missing(
            [
                "Substance causality screen (SUB01): still UNSURE — clarify before finalizing",
            ],
            [
                "Clarify substance contribution before labeling primary MDD",
                "Substance screen still open",
            ],
            primary="Causality hold",
        )
        self.assertEqual(len(merged), 1)
        self.assertIn("SUB01", merged[0])

    def test_strip_still_missing_sections(self):
        sections = _strip_still_missing_sections(
            [
                {"title": "What is still missing", "body": "gaps"},
                {"title": "What still blocks finalization", "body": "gaps"},
                {"title": "Depressive episode", "body": "ok"},
            ]
        )
        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0]["title"], "Depressive episode")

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

    async def test_write_skips_when_marked_complete_but_coverage_below_100(self):
        session = Session()
        session.answers = {
            "M00": {"value": "low", "feature": "presenting_mood_concern"},
            "D01": {"value": "PRESENT", "feature": "depressed_mood"},
        }
        session.complete = True  # stale flag must not unlock rationale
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
        self.assertIn("Clinical reasoning", md)
        self.assertNotIn("AI-assisted clinical rationale", md)
        self.assertIn("What is still missing", md)
        self.assertIn(session.cds_ai_rationale["summary"][:40], md)


if __name__ == "__main__":
    unittest.main()
