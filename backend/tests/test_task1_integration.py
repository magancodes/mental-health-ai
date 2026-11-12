"""Cross-component regressions for the single-period Bipolar I assessment."""

import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from karma.app import app
from karma.causality import evidence_hash
from karma.clinical import backfill_answer_evidence_from_transcript, build_clinical_record
from karma.db import _intake_row
from karma.mood_rules import build_clinician_cds, build_diagnosis_report
from karma.notes import (
    _record, build_patient_journal_fallback, refresh_and_save, save_annotation,
    session_from_record, write_patient_journal, patient_journal_fields,
    write_cds_ai_rationale,
)
from karma.packet import build_doctor_packet
from karma.session import Session, Turn
from tests.test_assessed_periods import period_answers
from tests.test_exclusion_causality import reviewed


class EpisodeExclusionScopeTests(unittest.TestCase):
    def test_activation_screens_and_reviews_do_not_clear_or_exclude_depression(self):
        for screen in ("NO", "YES", "UNSURE"):
            for decision in (None, "LIKELY", "UNLIKELY"):
                with self.subTest(screen=screen, decision=decision):
                    answers = period_answers(SUB01=screen)
                    reviews = reviewed(answers, decision=decision) if decision else {}
                    report = build_diagnosis_report(answers, reviews)
                    depression = report["criteria"]["major_depressive_episode"]
                    self.assertTrue(depression["symptom_met"])
                    self.assertEqual(depression["exclusion_status"], "unknown")
                    self.assertFalse(depression["rule_out_excluded"])
                    self.assertTrue(any("depressive period" in item for item in report["missing_information"]))
                    cds = build_clinician_cds(answers, causality_reviews=reviews)
                    self.assertEqual(cds["mde"]["exclusions"]["scope"], "assessed_depression")
                    self.assertEqual(cds["mde"]["exclusions"]["status"], "unknown")
                    self.assertEqual(build_doctor_packet(Session(answers=answers, causality_reviews=reviews))["missing_information"], report["missing_information"])

    def test_short_historical_activation_does_not_finalize_current_mdd(self):
        for screen in ("NO", "YES", "UNSURE"):
            answers = period_answers(B03=3, B20="ABSENT", SUB01=screen)
            report = build_diagnosis_report(answers)
            self.assertEqual(report["route_complete"], screen == "NO")
            self.assertEqual(report["primary"], "Causality hold")
            self.assertEqual(report["assessment_status"], "CAUSALITY_REVIEW_REQUIRED")
            self.assertEqual(report["criteria"]["major_depressive_episode"]["exclusion_status"], "unknown")

    def test_depression_only_keeps_its_own_exclusion_review(self):
        answers = period_answers(B01="NO", SUB01="YES")
        for decision, expected in (("LIKELY", "Causality hold"), ("UNLIKELY", "MDD")):
            report = build_diagnosis_report(answers, reviewed(answers, decision=decision))
            self.assertEqual(report["primary"], expected)
            self.assertEqual(report["criteria"]["major_depressive_episode"]["exclusion_status"], "likely_causal" if decision == "LIKELY" else "cleared")


class RecordEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_displayed_hash_can_be_reviewed_then_reopened_after_linked_recovery(self):
        answers = period_answers(SUB01="YES")
        answers["SUB01"].pop("evidence", None)
        session = Session(answers=answers, complete=True, assigned_to="c1", turns=[Turn(role="user", text="Yes, during that old high-energy period.", qid="SUB01")])
        first = await build_clinical_record(MagicMock(), session)
        snapshot = evidence_hash(session.answers)
        self.assertEqual(session.answers["SUB01"]["raw"], session.turns[0].text)
        with TemporaryDirectory() as directory:
            store = Path(directory) / "notes.json"
            with patch("karma.app.require_staff", return_value=SimpleNamespace(id="c1", role="clinician", name="Doctor")), patch("karma.app._load_session", return_value=session), patch("karma.notes.STORE", store), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                    response = await client.post(f"/api/clinician/session/{session.id}/causality-review", json={"source": "substance", "decision": "LIKELY", "rationale": "Clinical assessment of the selected activation period", "evidence_hash": first["mvp_cds"]["causality_evidence_hash"]})
                self.assertEqual(response.status_code, 200, response.text)
                restored = session_from_record(json.loads(store.read_text())["by_session"][session.id])
        record = await build_clinical_record(MagicMock(), restored)
        self.assertEqual(record["mvp_cds"]["causality_evidence_hash"], snapshot)
        self.assertTrue(record["mvp_cds"]["exclusions"]["details"]["substance"]["review"]["valid"])
        self.assertEqual(record["mvp_cds"]["primary"], "Causality hold")

    async def test_open_review_reopen_and_reload_preserve_the_same_evidence(self):
        for decision, primary in (("LIKELY", "Causality hold"), ("UNLIKELY", "Bipolar I")):
            with self.subTest(decision=decision):
                answers = period_answers(SUB01="YES")
                for qid in ("SUB01", "MED01"):
                    answers[qid].pop("evidence", None)
                session = Session(answers=answers, complete=True, assigned_to="c1", turns=[Turn(role="user", text="An older unlinked reply")])
                with patch("karma.notes.write_cds_ai_rationale", new=AsyncMock()), patch("karma.notes.refresh_and_save"):
                    first = await build_clinical_record(MagicMock(), session)
                    self.assertEqual(first["mvp_cds"]["causality_evidence_hash"], evidence_hash(session.answers))
                    session.causality_reviews = reviewed(session.answers, decision=decision)
                    snapshot = deepcopy(session.answers)
                    for _ in range(2):
                        record = await build_clinical_record(MagicMock(), session)
                        cds = record["mvp_cds"]
                        self.assertEqual(session.answers, snapshot)
                        self.assertEqual(cds["primary"], primary)
                        self.assertTrue(cds["exclusions"]["details"]["substance"]["review"]["valid"])
                        self.assertEqual(cds["primary"], build_doctor_packet(session)["provisional_diagnosis"]["primary"])
                with TemporaryDirectory() as directory:
                    store = Path(directory) / "notes.json"
                    with patch("karma.notes.STORE", store), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
                        refresh_and_save(session, require_persistence=True)
                        restored = session_from_record(json.loads(store.read_text())["by_session"][session.id])
                record = await build_clinical_record(MagicMock(), restored)
                self.assertEqual(record["mvp_cds"]["primary"], primary)
                self.assertTrue(record["mvp_cds"]["exclusions"]["details"]["substance"]["review"]["valid"])

    def test_recovery_uses_question_ids_and_never_reuses_an_unlinked_quote(self):
        answers = period_answers()
        for qid in ("D01", "D02"):
            answers[qid].pop("evidence", None)
        session = Session(answers=answers, turns=[Turn(role="user", text="Only the interest answer", qid="D02"), Turn(role="user", text="Unlinked old reply")])
        self.assertEqual(backfill_answer_evidence_from_transcript(session), 1)
        self.assertEqual(session.answers["D02"]["raw"], "Only the interest answer")
        self.assertFalse(session.answers["D01"].get("evidence"))
        self.assertEqual(backfill_answer_evidence_from_transcript(session), 0)


class AnnotationIsolationTests(unittest.IsolatedAsyncioTestCase):
    async def test_annotation_api_cannot_overwrite_clinical_metadata(self):
        session = Session(answers=period_answers(SUB01="YES"), assigned_to="c1", complete=True)
        session.causality_reviews = reviewed(session.answers)
        session.finalize_diagnosis()
        row = _record(session)
        dbrow = {"id": session.id, "answers": row["answers"], "complete": True, "clinician_meta": row["clinician_meta"]}

        def patch_meta(session_id, meta):
            dbrow["clinician_meta"].update(meta)
            return _intake_row(dbrow)

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for role in ("nurse", "clinician", "admin"):
                with patch("karma.app.require_staff", return_value=SimpleNamespace(id="c1", role=role, name="Staff")), patch("karma.app._load_session", return_value=session), patch("karma.db.db_available", return_value=True), patch("karma.db.patch_intake_meta", side_effect=patch_meta) as persist:
                    for action in ("causality_reviews", "diagnosis_report", "diagnosis", "cds_ai_rationale", [], 123):
                        response = await client.post(f"/api/clinician/session/{session.id}/annotation", json={"action": action})
                        self.assertEqual(response.status_code, 400, response.text)
                    persist.assert_not_called()
                    for action in ("note", "accept", "rerate", "ymrs"):
                        response = await client.post(f"/api/clinician/session/{session.id}/annotation", json={"action": action, "comment": "ordinary annotation"})
                        self.assertEqual(response.status_code, 200, response.text)
        restored = session_from_record(_intake_row(dbrow))
        self.assertEqual(restored.causality_reviews, session.causality_reviews)
        self.assertEqual(restored.finalize_diagnosis()["primary"], "Causality hold")

    def test_storage_helper_also_protects_reserved_keys(self):
        with patch("karma.db.db_available") as available:
            with self.assertRaises(ValueError):
                save_annotation("session", {"causality_reviews": {"comment": "overwrite"}})
            available.assert_not_called()


class PatientSummaryTimingTests(unittest.IsolatedAsyncioTestCase):
    def test_changed_answers_invalidate_the_saved_patient_card(self):
        session = Session(answers=period_answers(), complete=True, patient_summary="Old ongoing symptoms", patient_topic="Old topic")
        session.store_normalized_answer("D21", normalized="PAST", evidence="That period ended.")
        self.assertEqual(session.patient_summary, "")
        self.assertEqual(session.patient_topic, "")
        _, summary = patient_journal_fields(session=session)
        self.assertIn("low-mood period has ended", summary)

    def test_old_saved_cards_are_rebuilt_under_the_current_period_rules(self):
        session = Session(answers=period_answers(D21="PAST", B23="PAST"), complete=True)
        session.finalize_diagnosis()
        row = _record(session)
        row["diagnosis_report"]["assessment_version"] = "assessed-period-psychosis-1"
        row["patient_summary"] = "Our provisional clinical impression is bipolar I disorder. These changes have been going on for three weeks."
        restored = session_from_record(row)
        self.assertEqual(restored.patient_summary, "")
        for kwargs in ({"row": row}, {"session": restored}):
            _, summary = patient_journal_fields(**kwargs)
            self.assertIn("low-mood period has ended", summary)
            self.assertNotIn("These changes have been going on", summary)

    def test_fallback_never_turns_ended_or_unknown_periods_into_current_symptoms(self):
        for timing in ("CURRENT", "PAST", "UNSURE", None):
            session = Session(answers=period_answers(D21=timing, B23=timing), complete=True)
            session.finalize_diagnosis()
            _, summary = build_patient_journal_fallback(session)
            self.assertNotIn("These changes have been going on", summary)
            if timing == "CURRENT":
                self.assertIn("low-mood period is still happening", summary)
                self.assertIn("high-energy period is still happening", summary)
            elif timing == "PAST":
                self.assertIn("low-mood period has ended", summary)
                self.assertIn("high-energy period has ended", summary)
            else:
                self.assertIn("low-mood period is still happening is not established", summary)
                self.assertIn("high-energy period is still happening is not established", summary)
            self.assertIn("provisional clinical impression", summary)
            self.assertIn("not a final diagnosis", summary)
            self.assertLessEqual(len(summary), 900)

    async def test_long_replies_keep_valid_json_and_all_timing_answers_in_prompt(self):
        answers = period_answers(D21="PAST", B23="PAST", P01="PRESENT", P02="YES", P03="YES", P05=14)
        for qid, payload in answers.items():
            payload["evidence"] = f"The patient gave a detailed answer to {qid} about their experiences during the period we discussed. " * 3
        session = Session(answers=answers, complete=True)
        session.finalize_diagnosis()
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={})
        await write_patient_journal(client, session)
        prompt = client.chat_json.call_args.args[0][1]["content"]
        facts = json.loads(prompt.split("Facts (JSON):\n", 1)[1])
        by_id = {fact["id"]: fact for fact in facts}
        for qid in ("D21", "B23"):
            self.assertEqual(by_id[qid]["value"], "past")
        for qid in ("B25", "P01", "P02", "P03", "P05"):
            self.assertIn(qid, by_id)

    async def test_clinician_rationale_keeps_the_complete_scoped_context_and_refreshes_old_text(self):
        session = Session(answers=period_answers(P01="PRESENT", P02="YES", P03="YES", P05=14), complete=True)
        session.finalize_diagnosis()
        session.cds_ai_rationale = {"schema_version": 5, "summary": "Old unscoped exclusions", "lead": "Old result"}
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={})
        output = await write_cds_ai_rationale(client, session)
        prompt = client.chat_json.call_args.args[0][1]["content"]
        encoded = prompt.split("Context (JSON):\n", 1)[1]
        self.assertGreater(len(encoded), 7000)
        context = json.loads(encoded)
        self.assertEqual(context["mde"]["exclusions"]["status"], "unknown")
        self.assertEqual(context["criteria"]["exclusions"]["scope"], "assessed_activation")
        self.assertEqual(context["psychosis_timing"]["outside_duration_days"], 14)
        self.assertEqual(output["schema_version"], 9)


class UncertaintyRegressionTests(unittest.IsolatedAsyncioTestCase):
    def test_uncertain_or_unasked_severity_cannot_establish_hypomania_or_clear_mania(self):
        for qid in ("B20", "B21", "B22"):
            for value in ("UNCERTAIN", None):
                for duration in (5, 10):
                    with self.subTest(qid=qid, value=value, duration=duration):
                        changes = {"B03": duration, "B20": "ABSENT", "B21": "ABSENT", "B22": "ABSENT", qid: value}
                        report = build_diagnosis_report(period_answers(**changes))
                        self.assertFalse(report["criteria"]["hypomanic_episode"]["met"])
                        self.assertEqual(report["statuses"]["mania"], "unknown_incomplete")
                        self.assertEqual(report["statuses"]["lifetime_mania"], "unknown_incomplete")
                        self.assertEqual(report["primary"], "Complete bipolar assessment")
                        self.assertTrue(any(qid in item for item in report["missing_information"]))
                        cds = build_clinician_cds(period_answers(**changes))
                        severity = next(item for item in cds["activation"]["items"] if item["text"].endswith(f"({qid})"))
                        self.assertIn("uncertain" if value else "not assessed", severity["text"])

    def test_confirmed_mania_and_explicit_negative_hypomania_still_work(self):
        for changes in (
            {"B03": 10, "B20": "PRESENT", "B21": "UNCERTAIN", "B22": "UNCERTAIN"},
            {"B03": 3, "B20": "UNCERTAIN", "B21": "PRESENT", "B22": "UNCERTAIN"},
            {"B03": 3, "B20": "UNCERTAIN", "B21": "UNCERTAIN", "B22": "PRESENT"},
        ):
            self.assertEqual(build_diagnosis_report(period_answers(**changes))["primary"], "Bipolar I")
        report = build_diagnosis_report(period_answers(B03=5, B20="ABSENT", B21="ABSENT", B22="ABSENT"))
        self.assertTrue(report["criteria"]["hypomanic_episode"]["met"])

    async def test_uncertain_domain_remains_uncertain_in_cds_and_evidence_view(self):
        session = Session(answers=period_answers(D01="UNCERTAIN", D10="ABSENT", D11="UNCERTAIN"))
        cds = build_clinician_cds(session.answers)
        domains = {item["id"]: item for item in cds["mde"]["domains"]}
        self.assertEqual(domains["depressed_mood"]["status"], "uncertain")
        self.assertEqual(domains["appetite_or_weight"]["status"], "uncertain")
        record = await build_clinical_record(MagicMock(), session)
        # No-turn records still carry the same CDS; with a patient turn the
        # separate Evidence view must also preserve the uncertainty label.
        self.assertEqual(record["mvp_cds"]["mde"]["domains"], cds["mde"]["domains"])
        session.turns = [Turn(role="user", text="I am not sure.")]
        with patch("karma.notes.write_cds_ai_rationale", new=AsyncMock()), patch("karma.notes.refresh_and_save"):
            record = await build_clinical_record(MagicMock(), session)
        row = next(item for item in record["evidence"] if item["r"] == ["D01"])
        self.assertEqual(row["sl"], "Uncertain")
        self.assertEqual(row["s"], "amber")

    def test_grouped_domains_need_all_negatives_to_display_absent(self):
        for changes, expected in (
            ({"D10": "ABSENT", "D11": "ABSENT"}, "absent"),
            ({"D10": "ABSENT", "D11": None}, "not_asked"),
            ({"D10": "PRESENT", "D11": "UNCERTAIN"}, "present"),
            ({"D10": None, "D11": None}, "not_asked"),
        ):
            domains = build_clinician_cds(period_answers(**changes))["mde"]["domains"]
            self.assertEqual(next(item for item in domains if item["id"] == "appetite_or_weight")["status"], expected)


if __name__ == "__main__":
    unittest.main()
