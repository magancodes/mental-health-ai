"""Narratives preserve the corrected evidence without changing diagnostic rules."""

from copy import deepcopy
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from karma.db import _intake_row
from karma.interviewer import ASK_RECORD_SYSTEM, ask_record
from karma.notes import (
    _cds_rationale_context, _record, _rationale_needs_refresh,
    build_cds_ai_rationale_fallback, build_patient_journal_fallback,
    patient_journal_fields, refresh_and_save, session_from_record,
    write_cds_ai_rationale, write_patient_journal,
)
from karma.packet import build_doctor_packet, packet_markdown
from karma.session import Session
from tests.test_assessed_periods import period_answers
from tests.test_exclusion_causality import reviewed
from tests.test_intake_evidence_alignment import supplied_intake


def completed_session():
    session = Session(answers=supplied_intake(prior_psychosis_answers=False), complete=True)
    session.finalize_diagnosis()
    return session


class PatientSummaryAlignmentTests(unittest.IsolatedAsyncioTestCase):
    def test_supplied_case_preserves_timing_causation_and_specific_safety_denial(self):
        _, summary = build_patient_journal_fallback(completed_session())
        for phrase in ("low-mood period is still happening", "high-energy period has ended",
                       "contributors to the low-mood period still need review",
                       "does not establish unusual experiences happening now",
                       "death/self-harm screen was recorded as negative", "bipolar I disorder",
                       "not a final diagnosis"):
            self.assertIn(phrase, summary)
        self.assertNotIn("feeling safe with yourself", summary)

    async def test_ai_opening_cannot_replace_the_topic_or_clinical_findings(self):
        session = completed_session()
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={
            "opening": "You described feeling low and empty.",
            "topic": "Major depression", "summary": "You currently have psychosis.",
        })
        topic, summary = await write_patient_journal(client, session)
        self.assertEqual(topic, "Bipolar I screening")
        self.assertTrue(summary.startswith("You described feeling low and empty."))
        self.assertIn("high-energy period has ended", summary)
        self.assertIn("contributors to the low-mood period still need review", summary)
        self.assertNotIn("currently have psychosis", summary)
        self.assertEqual(session.patient_journal_meta["source"], "ai_opening")
        prompt = client.chat_json.call_args.args[0][1]["content"]
        self.assertIn("B22 is selected activation psychosis", prompt)
        facts = {item["id"]: item for item in json.loads(prompt.split("Facts (JSON):\n")[1])}
        self.assertIn("B22", facts)
        self.assertNotIn("P01", facts)
        self.assertNotIn("P02", facts)

    async def test_unsafe_or_ungrounded_opening_uses_the_rule_template(self):
        for opening in ("You are safe.", "You have bipolar disorder.",
                        "You currently have psychosis.", "You feel happy.",
                        "You never felt low.", "I'm feeling low.", "You felt low for 14 days."):
            with self.subTest(opening=opening):
                session = completed_session()
                expected = build_patient_journal_fallback(session)
                client = MagicMock()
                client.chat_json = AsyncMock(return_value={"opening": opening})
                self.assertEqual(await write_patient_journal(client, session), expected)
                self.assertEqual(session.patient_journal_meta["source"], "fallback")

    async def test_old_full_summary_model_response_cannot_override_the_fixed_result(self):
        session = completed_session()
        expected = build_patient_journal_fallback(session)
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"topic": "No disorder", "summary": "Based on what you shared, you are safe and have no mood disorder."})
        self.assertEqual(await write_patient_journal(client, session), expected)

    async def test_incomplete_intake_never_calls_summary_model_or_exposes_old_summary(self):
        session = Session(answers=period_answers(), patient_summary="Old provisional impression")
        client = MagicMock()
        client.chat_json = AsyncMock()
        topic, summary = await write_patient_journal(client, session)
        self.assertEqual(topic, "Intake in progress")
        self.assertNotIn("Old provisional", summary)
        client.chat_json.assert_not_called()

    def test_uncertain_safety_is_not_paraphrased_as_a_denial(self):
        session = completed_session()
        session.answers["D18"]["value"] = "UNCERTAIN"
        _, summary = build_patient_journal_fallback(session)
        self.assertIn("thoughts of death or self-harm remains uncertain", summary)
        self.assertNotIn("recorded as negative", summary)

    def test_all_timing_and_differential_qualifiers_fit_without_cutting_the_closing(self):
        for timing, outside, other in product(("CURRENT", "PAST", "UNSURE"), ("YES", "NO", "UNSURE"), ("YES", "NO", "UNSURE")):
            session = completed_session()
            for qid, value in {"B23": timing, "D21": timing, "P03": outside, "B25": other}.items():
                session.answers[qid]["value"] = value
            session.assigned_name = "Clinician " + "x" * 160
            _, summary = build_patient_journal_fallback(session)
            self.assertLessEqual(len(summary), 900)
            self.assertTrue(summary.endswith("it is not a final diagnosis."))
            if outside == "YES":
                self.assertIn("Experiences outside mood changes", summary)
            if other != "NO":
                self.assertIn("Other possible high-energy periods still need review", summary)
            if timing == "UNSURE":
                self.assertIn("still happening is not established", summary)


class SummaryCacheTests(unittest.IsolatedAsyncioTestCase):
    def test_current_engine_version_does_not_allow_an_unversioned_old_patient_card(self):
        session = completed_session()
        row = _record(session)
        row["patient_summary"] = "Based on what you shared, you currently have psychosis and feel safe."
        restored = session_from_record(row)
        self.assertEqual(restored.patient_summary, "")
        for kwargs in ({"row": row}, {"session": restored}):
            _, summary = patient_journal_fields(**kwargs)
            self.assertNotIn("currently have psychosis", summary)
            self.assertIn("does not establish unusual experiences happening now", summary)

    async def test_patient_metadata_survives_file_store_and_database_row_adapter(self):
        session = completed_session()
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"opening": "You described feeling low and empty."})
        expected = await write_patient_journal(client, session)
        with TemporaryDirectory() as directory:
            store = Path(directory) / "notes.json"
            with patch("karma.notes.STORE", store), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
                refresh_and_save(session, require_persistence=True)
                row = json.loads(store.read_text())["by_session"][session.id]
        db_row = _intake_row({"id": session.id, "complete": True, "answers": row["answers"], "clinician_meta": row["clinician_meta"]})
        for saved in (row, db_row):
            restored = session_from_record(saved)
            self.assertEqual(restored.patient_journal_meta, session.patient_journal_meta)
            self.assertEqual(patient_journal_fields(session=restored), expected)

    def test_direct_answer_or_clinician_review_change_invalidates_both_narratives(self):
        session = completed_session()
        patient_journal_fields(session=session)
        session.cds_ai_rationale = build_cds_ai_rationale_fallback(session)
        self.assertFalse(_rationale_needs_refresh(session.cds_ai_rationale, session))
        old_meta = deepcopy(session.patient_journal_meta)
        session.answers["B23"]["value"] = "CURRENT"
        self.assertTrue(_rationale_needs_refresh(session.cds_ai_rationale, session))
        _, summary = patient_journal_fields(session=session)
        self.assertIn("high-energy period is still happening", summary)
        self.assertNotEqual(old_meta, session.patient_journal_meta)
        session.causality_reviews = reviewed(session.answers, decision="LIKELY")
        _, summary = patient_journal_fields(session=session)
        self.assertIn("before settling on a mood diagnosis", summary)
        self.assertNotIn("impression is bipolar I disorder", summary)

    async def test_old_rationale_refreshes_and_incomplete_route_cannot_reuse_cached_text(self):
        session = completed_session()
        session.cds_ai_rationale = {"schema_version": 8, "summary": "Old safety claim", "lead": "Old lead"}
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={})
        output = await write_cds_ai_rationale(client, session)
        self.assertEqual(output["schema_version"], 9)
        self.assertNotIn("Old safety claim", output["summary"])
        await write_cds_ai_rationale(client, session)
        self.assertEqual(client.chat_json.await_count, 1)
        del session.answers["P03"]
        self.assertIsNone(await write_cds_ai_rationale(client, session))
        self.assertIsNone(build_doctor_packet(session)["ai_rationale"])
        self.assertTrue(_rationale_needs_refresh({"summary": "x", "schema_version": "broken"}))


class ClinicianSummaryAlignmentTests(unittest.IsolatedAsyncioTestCase):
    def test_fallback_and_context_use_correct_counts_scopes_and_specific_safety_evidence(self):
        session = completed_session()
        output = build_cds_ai_rationale_fallback(session)
        text = output["summary"]
        self.assertIn("eight of nine symptom domains", text)
        self.assertIn("7 of seven", text)
        self.assertIn("severity excludes hypomania", text)
        self.assertIn("causal contributors remain unresolved", text)
        self.assertIn("does not establish absence of all safety risk", text)
        context = _cds_rationale_context(session)
        self.assertEqual(context["activation"]["associated_count"], 7)
        self.assertIn("contributors unresolved", context["mde"]["result_label"])

    async def test_conflicting_ai_claims_use_the_rule_explanation(self):
        for body in ("All causal exclusions are cleared.", "Depressive-period contributors are cleared.",
                     "The patient is safe.", "A current manic episode is established.", "Hypomania is met."):
            session = completed_session()
            client = MagicMock()
            client.chat_json = AsyncMock(return_value={"sections": [{"title": "Findings", "body": body}]})
            output = await write_cds_ai_rationale(client, session)
            self.assertEqual(output["source"], "fallback", body)
            self.assertTrue(output["validation_issues"])

    async def test_prompt_preserves_uncertainty_counts_and_skipped_psychosis_questions(self):
        session = completed_session()
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={})
        await write_cds_ai_rationale(client, session)
        prompt = client.chat_json.call_args.args[0][1]["content"]
        for phrase in ("upper bounds", "D16 is slowing; D17 is agitation", "cite B22", "never means all risk is absent"):
            self.assertIn(phrase, prompt)
        self.assertNotIn('Prefer "seven of nine domains"', prompt)

    async def test_a_model_lead_alone_does_not_mislabel_the_rule_explanation_as_ai(self):
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"lead": "A provisional result."})
        output = await write_cds_ai_rationale(client, completed_session())
        self.assertEqual(output["source"], "fallback")

    async def test_record_qa_keeps_complete_json_and_late_clinical_findings(self):
        session = completed_session()
        for payload in session.answers.values():
            payload["evidence"] = "A long source quotation. " * 30
        packet = build_doctor_packet(session)
        client = MagicMock()
        client.chat = AsyncMock(return_value="Historical activation psychosis was reported (B22).")
        await ask_record(client, packet, "Was psychosis current?", "clinician")
        message = client.chat.call_args.args[0][1]["content"]
        encoded = message.split("Packet JSON:\n")[1].split("\n\nClinician question:")[0]
        context = json.loads(encoded)
        self.assertGreater(len(encoded), 12000)
        self.assertEqual(len(context["full_answer_table"]), len(session.answers))
        self.assertEqual(context["episode_context"]["current_activation_psychosis"], "not_assessed")
        self.assertEqual(context["provisional_diagnosis"]["criteria"]["manic_episode"]["associated_count"], 7)
        self.assertEqual(context["rule_outs"]["medical"], "No")
        self.assertIn("Cleared activation contributors do not clear depression", ASK_RECORD_SYSTEM)

    def test_packet_hides_stale_prose_and_labels_the_fallback_source_correctly(self):
        session = completed_session()
        session.cds_ai_rationale = build_cds_ai_rationale_fallback(session)
        text = packet_markdown(build_doctor_packet(session))
        self.assertIn("## Clinical reasoning", text)
        self.assertNotIn("## AI-assisted clinical rationale", text)
        session.answers["B23"]["value"] = "CURRENT"
        self.assertIsNone(build_doctor_packet(session)["ai_rationale"])


if __name__ == "__main__":
    unittest.main()
