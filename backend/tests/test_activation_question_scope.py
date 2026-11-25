"""Retire B24 while keeping each activation finding in its selected period."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from karma.causality import evidence_hash, effective_reviews
from karma.interviewer import _normalize_current_only, resume_session
from karma.mood_mvp_questions import (
    ACTIVATION_PERIOD_QUESTION_IDS, BIPOLAR_ORDER, MVP_QUESTIONS,
    chip_options_for, get_question_spec, mvp_route, patient_facing_text,
)
from karma.mood_rules import build_clinician_cds, build_diagnosis_report
from karma.normalizer import _build_user_prompt, normalize_answer, parse_normalize_payload
from karma.notes import (
    _record, build_cds_ai_rationale_fallback, patient_journal_fields,
    progress_payload, refresh_and_save, session_from_record, write_cds_ai_rationale,
)
from karma.packet import build_doctor_packet
from karma.session import Session, Turn
from tests.test_assessed_periods import period_answers
from tests.test_exclusion_causality import reviewed
from tests.test_intake_evidence_alignment import supplied_intake


class ActivationQuestionScopeRulesTests(unittest.TestCase):
    def test_qualifying_mania_and_hypomania_need_no_global_confirmation(self):
        for days, impairment, expected in ((10, "PRESENT", "manic_episode"), (5, "ABSENT", "hypomanic_episode")):
            answers = period_answers(B03=days, B20=impairment)
            self.assertNotIn("B24", answers)
            report = build_diagnosis_report(answers)
            self.assertTrue(report["criteria"][expected]["met"])
            self.assertNotIn("same_period", report["criteria"][expected])
            self.assertEqual(report["episode_context"]["activation_evidence_scope"], "selected_activation_period")
            self.assertFalse(any("B24" in item for item in report["missing_information"]))

    def test_hospitalization_and_psychosis_exceptions_stay_period_specific_without_b24(self):
        for qid in ("B21", "B22"):
            report = build_diagnosis_report(period_answers(B03=2, B20="ABSENT", **{qid: "PRESENT"}))
            self.assertTrue(report["criteria"]["manic_episode"]["met"])
            self.assertEqual(report["primary"], "Bipolar I")

    def test_retirement_does_not_clear_unassessed_other_history(self):
        for other in ("YES", "UNSURE", None):
            report = build_diagnosis_report(period_answers(B03=5, B20="ABSENT", B25=other))
            self.assertEqual(report["primary"], "Complete bipolar assessment")
            self.assertEqual(report["episode_context"]["lifetime_mania_status"], "unknown_incomplete")

    def test_legacy_answers_remain_hashed_and_visible_without_returning_to_route(self):
        for value in ("YES", "NO", "UNSURE"):
            answers = period_answers(B24=value)
            original = deepcopy(answers)
            snapshot = evidence_hash(answers)
            reviews = reviewed(answers, decision="UNLIKELY")
            cds = build_clinician_cds(answers, causality_reviews=reviews)
            rows = {row["question_id"]: row for row in cds["interview_trail"]}
            self.assertEqual(rows["B24"]["stored_value"], value)
            self.assertIn("Retired", " ".join(rows["B24"]["decisions"]))
            self.assertNotIn("B24", mvp_route(answers))
            self.assertEqual(cds["primary"] == "Bipolar I", value == "YES")
            if value != "YES":
                self.assertTrue(any("retired B24" in item for item in cds["missing_information"]))
            self.assertEqual(answers, original)
            self.assertEqual(evidence_hash(answers), snapshot)
            self.assertTrue(effective_reviews(answers, reviews)["substance"]["valid"])

    def test_existing_record_without_b24_refreshes_under_the_new_rules(self):
        session = Session(answers=period_answers(), complete=True)
        row = _record(session)
        row["diagnosis"] = "Complete bipolar assessment"
        row["diagnosis_report"] = {"primary": "Complete bipolar assessment", "assessment_version": "intake-evidence-alignment-1"}
        row["patient_summary"] = "Based on what you shared, B24 is missing."
        row["cds_ai_rationale"] = {"schema_version": 9, "summary": "B24 is required", "lead": "B24 is required"}
        restored = session_from_record(row)
        self.assertEqual(restored.diagnosis, "Bipolar I")
        self.assertIsNone(restored.cds_ai_rationale)
        _, summary = patient_journal_fields(session=restored)
        self.assertNotIn("B24", summary)
        self.assertIn("bipolar I", summary)


class ActivationQuestionScopeRoutingTests(unittest.TestCase):
    def test_live_registry_modules_and_packet_do_not_request_b24(self):
        answers = supplied_intake(prior_psychosis_answers=False)
        session = Session(answers=answers, complete=True)
        self.assertNotIn("B24", MVP_QUESTIONS)
        self.assertNotIn("B24", BIPOLAR_ORDER)
        self.assertEqual(len(MVP_QUESTIONS), 103)
        progress = progress_payload(session)
        self.assertEqual(progress["route_count"], 43)
        self.assertNotIn("B24", json.dumps(progress))
        packet = build_doctor_packet(session)
        self.assertNotIn("B24", packet["bipolar_screen"])
        self.assertFalse(any(row["id"] == "B24" for row in packet["full_answer_table"]))
        with self.assertRaises(KeyError):
            session.store_normalized_answer("B24", normalized="YES")

    def test_every_activation_finding_has_a_selected_period_anchor(self):
        self.assertIn("one particular", patient_facing_text("B03"))
        self.assertIn("even if it has ended", patient_facing_text("B03"))
        for qid in ACTIVATION_PERIOD_QUESTION_IDS:
            if qid != "B03":
                self.assertIn("same period", patient_facing_text(qid), qid)

    def test_pending_retired_question_resumes_at_the_next_live_question(self):
        session = Session(answers=period_answers(B25=None), current_qid="B24")
        old_ask = Turn(role="assistant", text=patient_facing_text("B24"), qid="B24")
        session.turns.append(old_ask)
        with patch("karma.notes.refresh_and_save") as save:
            response = resume_session(session)
        self.assertEqual(session.current_qid, "B25")
        self.assertEqual(response["assistant"], patient_facing_text("B25"))
        self.assertEqual(session.turns[0], old_ask)
        self.assertEqual(session.turns[-1].qid, "B25")
        self.assertNotIn("B24", session.answers)
        save.assert_called_once_with(session)

    def test_pending_retired_question_cannot_leave_a_finished_route_stuck(self):
        session = Session(answers=period_answers(), current_qid="B24")
        with patch("karma.notes.refresh_and_save"):
            response = resume_session(session)
        self.assertTrue(response["done"])
        self.assertIsNone(session.current_qid)
        self.assertEqual(session.diagnosis, "Bipolar I")

    def test_legacy_answer_survives_real_file_store_without_becoming_a_new_question(self):
        session = Session(answers=period_answers(B24="NO"), complete=True)
        with TemporaryDirectory() as directory:
            store = Path(directory) / "notes.json"
            with patch("karma.notes.STORE", store), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
                refresh_and_save(session, require_persistence=True)
                row = json.loads(store.read_text())["by_session"][session.id]
        restored = session_from_record(row)
        self.assertEqual(restored.answers["B24"], session.answers["B24"])
        self.assertNotIn("B24", restored.required_ids())
        self.assertEqual(restored.finalize_diagnosis()["primary"], "Complete bipolar assessment")


class ActivationQuestionScopeNormalizationTests(unittest.IsolatedAsyncioTestCase):
    def test_ambiguous_period_cannot_contribute_any_activation_criterion(self):
        for qid, value, reply in (
            ("B03", 14, "A different period lasted fourteen days."),
            ("B04", "YES", "I was different during another period."),
            ("B02", "PRESENT", "I slept less only in a different episode."),
            ("B08", "PRESENT", "I talked faster in another period."),
            ("B20", "PRESENT", "The serious work problems happened in a separate period."),
            ("B21", "PRESENT", "The admission was during another episode."),
            ("B22", "PRESENT", "I heard things in another period."),
            ("B09", "ABSENT", "I'm not sure if the thoughts were in that period."),
            *((qid, "PRESENT", "That symptom happened during a different period.")
              for qid in ACTIVATION_PERIOD_QUESTION_IDS if qid not in {"B03", "B04"}),
        ):
            with self.subTest(qid=qid):
                result = parse_normalize_payload(get_question_spec(qid), {"normalized": value, "evidence": reply}, reply)
                self.assertEqual(result["normalized"], "UNCERTAIN" if get_question_spec(qid).answer_kind.value == "symptom" else "UNSURE")
                self.assertEqual(result["evidence"], reply)

    def test_explicit_selected_period_evidence_can_be_extracted_from_a_mixed_reply(self):
        for value, evidence in (("PRESENT", "talked faster during that period"), ("ABSENT", "not during that period")):
            reply = f"I {evidence}; my sleep change was in another period."
            result = parse_normalize_payload(get_question_spec("B08"), {"normalized": value, "evidence": evidence}, reply)
            self.assertEqual(result["normalized"], value)
            self.assertEqual(result["evidence"], evidence)
        reply = "Three days during that period; another episode lasted fourteen days."
        result = parse_normalize_payload(get_question_spec("B03"), {"normalized": 3, "evidence": "Three days during that period"}, reply)
        self.assertEqual(result["normalized"], 3)

    async def test_all_scoped_chips_keep_the_existing_no_model_path(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Chip should not call model"))
        for qid in ACTIVATION_PERIOD_QUESTION_IDS:
            for label, value in chip_options_for(qid):
                result = await normalize_answer(get_question_spec(qid), label, client)
                self.assertEqual(result["normalized"], value)
        client.chat_json.assert_not_called()

    async def test_other_period_psychosis_cannot_trigger_current_psychosis_or_mania(self):
        session = Session(answers=period_answers(B03=2, B20="ABSENT", B22=None, B23="CURRENT"), current_qid="B22")
        reply = "That only happened during another episode."
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"normalized": "PRESENT", "evidence": reply})
        await _normalize_current_only(client, session, reply)
        self.assertEqual(session.answers["B22"]["value"], "UNCERTAIN")
        self.assertNotIn("psychosis", session.safety_flags)
        report = session.finalize_diagnosis()
        self.assertFalse(report["criteria"]["manic_episode"]["met"])
        self.assertFalse(report["criteria"]["manic_episode"]["duration_gate"])
        self.assertNotIn("B24", session.answers)

    async def test_another_period_symptom_cannot_supply_the_third_manic_feature(self):
        session = Session(
            answers=period_answers(B08=None, B09="ABSENT"), current_qid="B08",
        )
        reply = "The fast talking happened in another period."
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"normalized": "PRESENT", "evidence": reply})
        await _normalize_current_only(client, session, reply)
        report = session.finalize_diagnosis()
        mania = report["criteria"]["manic_episode"]
        self.assertEqual(mania["associated_count"], 2)
        self.assertEqual(mania["possible_associated_count"], 3)
        self.assertEqual(mania["status"], "unknown_incomplete")
        self.assertEqual(report["primary"], "Complete bipolar assessment")

    async def test_stale_client_answer_to_b24_is_not_normalized_or_stored(self):
        session = Session(answers=period_answers(), current_qid="B24")
        client = MagicMock()
        client.chat_json = AsyncMock()
        self.assertIsNone(await _normalize_current_only(client, session, "Yes"))
        self.assertNotIn("B24", session.answers)
        client.chat_json.assert_not_called()

    async def test_prompts_and_rationale_do_not_require_a_replacement_global_question(self):
        for qid in ACTIVATION_PERIOD_QUESTION_IDS:
            prompt = _build_user_prompt(get_question_spec(qid), "It was during another period.")
            self.assertIn("ONLY the one activation period selected at B03", prompt)
            self.assertIn("no later global clustering question", prompt)
        session = Session(answers=period_answers(), complete=True)
        output = build_cds_ai_rationale_fallback(session)
        self.assertFalse(any("B24" in item for item in output["still_missing"]))
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={})
        await write_cds_ai_rationale(client, session)
        prompt = client.chat_json.call_args.args[0][1]["content"]
        self.assertIn("B24 is retired", prompt)
        self.assertNotIn("activation_same_period", prompt)


if __name__ == "__main__":
    unittest.main()
