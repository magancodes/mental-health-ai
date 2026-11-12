"""Psychosis outside mood episodes: capture, uncertainty and reference policy."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from karma.clinical import build_clinical_record, cds_from_session
from karma.db import _intake_row
from karma.interviewer import _normalize_current_only, _fixed_assistant_reply
from karma.mood_mvp_questions import (
    MVP_QUESTIONS, chip_options_for, get_question_spec, mvp_route,
    psychosis_route, mvp_safety_route,
)
from karma.mood_rules import build_diagnosis_report, build_clinician_cds
from karma.normalizer import normalize_answer, parse_normalize_payload, _build_user_prompt
from karma.notes import (
    _record, refresh_and_save, session_from_record, progress_payload,
    build_cds_ai_rationale_fallback, _rationale_needs_refresh,
)
from karma.packet import build_doctor_packet, packet_markdown
from karma.session import Session
from tests.test_assessed_periods import period_answers
from tests.test_exclusion_causality import reviewed


def outside_answers(**changes):
    return period_answers(**{"P01": "PRESENT", "P02": "YES", "P03": "YES", "P05": 14, **changes})


class PsychosisRoutingTests(unittest.TestCase):
    def test_screen_applies_even_without_bipolar_gate(self):
        route = mvp_route({"B01": {"value": "NO"}})
        self.assertIn("P01", route)
        self.assertNotIn("B03", route)
        self.assertLess(route.index("P01"), route.index("SUB01"))

    def test_negative_lifetime_screen_skips_followups(self):
        self.assertEqual(psychosis_route(period_answers()), ("P01",))

    def test_positive_or_uncertain_screen_opens_both_timing_questions(self):
        for value in ("PRESENT", "UNCERTAIN"):
            self.assertEqual(psychosis_route(period_answers(P01=value)), ("P01", "P02", "P03"))

    def test_activation_or_command_evidence_cannot_be_hidden_by_negative_screen(self):
        for changes in ({"B22": "PRESENT", "P01": "ABSENT"}, {"B22": "UNCERTAIN"}, {"SR10": "PRESENT"}):
            route = psychosis_route(period_answers(**changes))
            self.assertIn("P02", route)
            self.assertIn("P03", route)

    def test_duration_only_asked_when_outside_experiences_endorsed(self):
        for value in ("YES", "NO", "UNSURE", None):
            self.assertEqual("P05" in psychosis_route(period_answers(P01="PRESENT", P03=value)), value == "YES")

    def test_positive_outside_evidence_keeps_followups_even_if_screen_denied(self):
        self.assertEqual(psychosis_route(period_answers(P01="ABSENT", P03="YES")), ("P01", "P02", "P03", "P05"))

    def test_progress_accounts_for_new_questions_and_gates(self):
        session = Session(answers=outside_answers(), complete=True)
        payload = progress_payload(session)
        gate = next(item for item in payload["open_gates"] if item["id"] == "psychosis_timing")
        self.assertEqual(gate["question_ids"], ["P02", "P03", "P05"])
        self.assertEqual(gate["questions_added"], 3)
        self.assertEqual(payload["route_count"], len(mvp_route(session.answers)))
        for qid in ("P01", "P02", "P03", "P05"):
            self.assertIn(qid, json.dumps(payload))

    def test_safety_resume_returns_to_pending_psychosis_timing(self):
        session = Session(answers=period_answers(P01="PRESENT", P02=None, P03=None))
        self.assertEqual(session.next_question_id(), "P02")
        session.safety_triggered = True
        session.safety_only = True
        for qid in mvp_safety_route(session.answers, force=True):
            session.store_normalized_answer(qid, normalized="PRESENT" if qid == "SR13" else "ABSENT")
        self.assertEqual(session.next_question_id(), "P02")


class PsychosisDecisionTests(unittest.TestCase):
    def test_positive_outside_psychosis_retains_bipolar_and_raises_alternative(self):
        report = build_diagnosis_report(outside_answers())
        self.assertEqual(report["primary"], "Bipolar I")
        self.assertEqual(report["assessment_status"], "PROVISIONAL_WITH_PSYCHOSIS_DIFFERENTIAL")
        self.assertEqual(report["psychosis_timing"]["outside_duration_days"], 14)
        alternative = report["differential"][0]
        self.assertEqual(alternative["priority"], 1)
        self.assertEqual(alternative["status"], "CONSIDERATION_ONLY")
        self.assertFalse(alternative["criteria_established"])
        self.assertTrue(alternative["requires_clinician_validation"])
        self.assertEqual(alternative["evidence_question_ids"], ["P03", "P05"])
        self.assertNotIn("code", alternative)
        self.assertFalse(report["psychosis_timing"]["blocks_bipolar_automatically"])

    def test_duration_does_not_independently_establish_spectrum_diagnosis(self):
        for days in (0, 1, 7, 14, 90):
            answers = outside_answers()
            answers["P05"]["value"] = days
            report = build_diagnosis_report(answers)
            self.assertEqual(report["primary"], "Bipolar I")
            self.assertEqual(report["psychosis_timing"]["outside_duration_days"], days)
            self.assertFalse(report["differential"][0]["criteria_established"])

    def test_unknown_duration_remains_unknown_and_alternative_visible(self):
        for days in (None, "UNSURE", "not_asked"):
            answers = outside_answers()
            if days is None:
                answers.pop("P05")
            else:
                answers["P05"]["value"] = days
            report = build_diagnosis_report(answers)
            self.assertIsNone(report["psychosis_timing"]["outside_duration_days"])
            self.assertTrue(report["differential"])
            self.assertEqual(report["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")
            self.assertTrue(any("P05" in item for item in report["missing_information"]))

    def test_uncertain_or_unasked_outside_timing_never_becomes_absent(self):
        for value, state in (("UNSURE", "uncertain"), (None, "not_assessed")):
            report = build_diagnosis_report(period_answers(P01="PRESENT", P02="YES", P03=value))
            self.assertEqual(report["primary"], "Bipolar I")
            self.assertEqual(report["psychosis_timing"]["outside_mood_state"], state)
            self.assertEqual(report["differential"], [])
            self.assertTrue(any("P03" in item for item in report["missing_information"]))

    def test_lifetime_denial_is_different_from_unasked(self):
        negative = build_diagnosis_report(period_answers())
        unknown = build_diagnosis_report(period_answers(P01=None))
        self.assertEqual(negative["psychosis_timing"]["outside_mood_state"], "absent")
        self.assertEqual(unknown["psychosis_timing"]["outside_mood_state"], "not_assessed")
        self.assertEqual(unknown["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")

    def test_psychosis_only_with_mood_does_not_raise_outside_alternative(self):
        report = build_diagnosis_report(period_answers(P01="PRESENT", P02="YES", P03="NO"))
        self.assertEqual(report["psychosis_timing"]["outside_mood_state"], "absent")
        self.assertEqual(report["differential"], [])

    def test_conflicting_overlap_denials_are_flagged_not_silently_cleared(self):
        report = build_diagnosis_report(period_answers(P01="PRESENT", P02="NO", P03="NO"))
        self.assertEqual(report["psychosis_timing"]["outside_mood_state"], "uncertain")
        self.assertTrue(report["contradictory_evidence"])
        self.assertEqual(report["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")

    def test_negative_screen_does_not_erase_positive_outside_answer(self):
        answers = outside_answers()
        answers["P01"]["value"] = "ABSENT"
        report = build_diagnosis_report(answers)
        self.assertTrue(report["differential"])
        self.assertTrue(report["contradictory_evidence"])
        self.assertEqual(report["primary"], "Bipolar I")

    def test_global_psychosis_never_supplies_activation_duration_exception(self):
        report = build_diagnosis_report(outside_answers(B03=3, B22="ABSENT"))
        self.assertFalse(report["criteria"]["manic_episode"]["met"])
        self.assertFalse(report["criteria"]["manic_episode"]["duration_gate"])
        self.assertNotEqual(report["primary"], "Bipolar I")

    def test_lifetime_findings_do_not_establish_current_activation_psychosis(self):
        report = build_diagnosis_report(outside_answers(B22="ABSENT", B23="PAST"))
        self.assertEqual(report["episode_context"]["current_activation_psychosis"], "not_assessed")
        self.assertEqual(report["episode_context"]["activation_psychosis"], "absent")

    def test_likely_causal_hold_still_applies_independently(self):
        answers = outside_answers(SUB01="YES")
        report = build_diagnosis_report(answers, reviewed(answers))
        self.assertEqual(report["primary"], "Causality hold")
        self.assertTrue(report["differential"])


class PsychosisNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_chips_normalize_without_model(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("chips must not use model"))
        for qid in ("P01", "P02", "P03", "P05"):
            for label, value in chip_options_for(qid):
                result = await normalize_answer(get_question_spec(qid), label, client)
                self.assertEqual(result["normalized"], value)
        client.chat_json.assert_not_called()

    async def test_full_interview_replay_keeps_positive_finding_as_review(self):
        expected = outside_answers()
        session = Session()
        client = MagicMock()
        for _ in range(100):
            qid = session.next_question_id()
            if qid is None:
                break
            value = expected[qid]["value"]
            reply = f"My answer for {qid} is {value}."
            client.chat_json = AsyncMock(return_value={"normalized": value, "evidence": reply})
            session.current_qid = qid
            if qid == "P01":
                self.assertIn("At any time", _fixed_assistant_reply(session))
            await _normalize_current_only(client, session, reply)
        self.assertTrue(session.mvp_complete())
        report = session.finalize_diagnosis()
        self.assertEqual(report["primary"], "Bipolar I")
        self.assertTrue(report["differential"])
        self.assertIn("psychosis_outside_mood_review", session.safety_flags)
        self.assertNotEqual(session.safety_disposition, "urgent_stop")

    async def test_answer_does_not_credit_future_duration_question(self):
        session = Session(answers=period_answers(P01="PRESENT", P02="YES"), current_qid="P03")
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"normalized": "YES", "evidence": "yes"})
        await _normalize_current_only(client, session, "yes, for three weeks")
        self.assertEqual(session.answers["P03"]["value"], "YES")
        self.assertNotIn("P05", session.answers)
        self.assertEqual(session.next_question_id(), "P05")

    async def test_provider_failure_preserves_uncertainty(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
        result = await normalize_answer(get_question_spec("P03"), "I cannot place when it happened", client)
        self.assertEqual(result["normalized"], "UNSURE")

    def test_normalizer_instructions_do_not_infer_timing_from_presence(self):
        prompt = _build_user_prompt(get_question_spec("P03"), "yes")
        self.assertIn("Do not infer this from B22", prompt)
        result = parse_normalize_payload(get_question_spec("P03"), {"normalized": "SCHIZOAFFECTIVE"}, "unclear")
        self.assertEqual(result["normalized"], "UNSURE")


class PsychosisPersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_engine_clinical_cds_and_packet_share_review_finding(self):
        session = Session(answers=outside_answers(), complete=True)
        report = session.finalize_diagnosis()
        record = await build_clinical_record(MagicMock(), session)
        cds = cds_from_session(session)
        packet = build_doctor_packet(session)
        for output in (record["mvp_cds"], cds, packet):
            self.assertEqual(output["psychosis_timing"], report["psychosis_timing"])
            self.assertEqual(output["differential"], report["differential"])
            self.assertEqual(output["assessment_status"], report["assessment_status"])
        self.assertEqual(record["differential"][0]["status"], "CONSIDERATION_ONLY")
        self.assertIn("Consideration only", packet_markdown(packet))

    def test_actual_file_round_trip_preserves_outside_timing_and_duration(self):
        session = Session(answers=outside_answers(), complete=True)
        session.finalize_diagnosis()
        with TemporaryDirectory() as directory:
            store = Path(directory) / "notes.json"
            with patch("karma.notes.STORE", store), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
                refresh_and_save(session, require_persistence=True)
                row = json.loads(store.read_text())["by_session"][session.id]
        restored = session_from_record(row)
        self.assertEqual(restored.finalize_diagnosis()["psychosis_timing"], session.diagnosis_report["psychosis_timing"])
        self.assertEqual(restored.answers["P05"]["value"], 14)

    def test_database_adapter_preserves_answers_without_schema_change(self):
        session = Session(answers=outside_answers(), complete=True)
        session.finalize_diagnosis()
        record = _record(session)
        row = _intake_row({"id": session.id, "answers": record["answers"], "clinician_meta": record["clinician_meta"], "complete": True})
        restored = session_from_record(row)
        self.assertEqual(restored.finalize_diagnosis()["differential"], session.diagnosis_report["differential"])

    def test_legacy_records_keep_new_timing_not_assessed(self):
        row = {"complete": True, "answers": period_answers(P01=None), "diagnosis": "Bipolar I", "diagnosis_report": {"primary": "Bipolar I"}}
        restored = session_from_record(row)
        self.assertEqual(restored.diagnosis_report["psychosis_timing"]["outside_mood_state"], "not_assessed")
        self.assertEqual(restored.diagnosis_report["differential"], [])
        self.assertTrue(any("P03" in item for item in restored.diagnosis_report["missing_information"]))

    def test_rationale_preserves_review_policy_and_old_cache_is_invalidated(self):
        session = Session(answers=outside_answers(), complete=True)
        session.finalize_diagnosis()
        rationale = build_cds_ai_rationale_fallback(session)
        self.assertEqual(rationale["differential"], session.diagnosis_report["differential"])
        self.assertIn("criteria are not established", rationale["summary"])
        self.assertTrue(_rationale_needs_refresh({"schema_version": 4, "summary": "old", "lead": "old"}))


if __name__ == "__main__":
    unittest.main()
