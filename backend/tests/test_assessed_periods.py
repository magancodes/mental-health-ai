"""Minimal single-period timing, clustering, routing and persistence contract."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from karma.interviewer import _normalize_current_only, _fixed_assistant_reply
from karma.mood_mvp_questions import (
    MVP_QUESTIONS, KNOWN_QUESTIONS, get_question_spec, mvp_route, next_mvp_question,
    patient_facing_text, chip_options_for,
)
from karma.mood_rules import build_clinician_cds, build_diagnosis_report
from karma.normalizer import normalize_answer, parse_normalize_payload, _build_user_prompt
from karma.notes import (
    _record, session_from_record, progress_payload, build_cds_ai_rationale_fallback,
    refresh_and_save, _rationale_needs_refresh,
)
from karma.db import _intake_row
from karma.clinical import build_clinical_record
from karma.packet import build_doctor_packet, packet_markdown
from karma.session import Session, Turn
from tests.test_mood_decision_table import _activation_core_features
from tests.test_mood_mvp_one_question import _mdd_session_answers


def period_answers(**values):
    answers = _mdd_session_answers()
    qids = {spec.feature: qid for qid, spec in MVP_QUESTIONS.items()}
    for feature, value in _activation_core_features(
        activation_duration_days=10, activation_marked_impairment="PRESENT",
    ).items():
        qid = qids[feature]
        answers[qid] = {"value": value, "feature": feature, "evidence": str(value)}
    if values.get("B22") == "PRESENT":
        values = {"P01": "PRESENT", "P02": "YES", "P03": "NO", **values}
    for qid, value in values.items():
        if value is None:
            answers.pop(qid, None)
        else:
            answers[qid] = {"value": value, "feature": KNOWN_QUESTIONS[qid].feature, "evidence": str(value)}
    return answers


class AssessedPeriodRulesTests(unittest.TestCase):
    def test_historical_mania_and_current_depression_are_separate(self):
        cds = build_clinician_cds(period_answers(B22="PRESENT"))
        self.assertEqual(cds["primary"], "Bipolar I")
        context = cds["episode_context"]
        self.assertEqual(context["activation_timing"], "historical")
        self.assertEqual(context["depression_timing"], "current")
        self.assertEqual(context["activation_psychosis"], "present")
        self.assertEqual(context["current_activation_psychosis"], "not_assessed")
        self.assertEqual(cds["rule_result"]["current_mde"], "MET")
        self.assertIn("Current depressive episode", cds["current_state"])
        self.assertIn("historical", cds["current_state"])

    def test_current_mania_is_explicitly_identified(self):
        cds = build_clinician_cds(period_answers(B23="CURRENT", B22="PRESENT"))
        self.assertEqual(cds["primary"], "Bipolar I")
        self.assertIn("Current assessed activation", cds["current_state"])
        self.assertEqual(cds["episode_context"]["current_activation_psychosis"], "present")

    def test_retired_clustering_is_not_required_but_explicit_legacy_conflicts_survive(self):
        for cluster in ("YES", "NO", "UNSURE", None):
            with self.subTest(cluster=cluster):
                report = build_diagnosis_report(period_answers(B03=3, B22="PRESENT", B24=cluster))
                mania = report["criteria"]["manic_episode"]
                self.assertEqual(mania["met"], cluster in {"YES", None})
                self.assertEqual(report["primary"] == "Bipolar I", cluster in {"YES", None})
                if cluster in {"NO", "UNSURE"}:
                    self.assertEqual(report["primary"], "Complete bipolar assessment")

    def test_unassessed_other_periods_prevent_lifetime_negative_and_bipolar_ii(self):
        for other in ("YES", "UNSURE", None):
            with self.subTest(other=other):
                report = build_diagnosis_report(period_answers(B03=5, B20="ABSENT", B25=other))
                self.assertFalse(report["criteria"]["manic_episode"]["met"])
                self.assertTrue(report["criteria"]["hypomanic_episode"]["met"])
                self.assertEqual(report["episode_context"]["lifetime_mania_status"], "unknown_incomplete")
                self.assertEqual(report["primary"], "Complete bipolar assessment")

    def test_complete_interview_keeps_history_review(self):
        answers = period_answers(B03=5, B20="ABSENT", B25="YES")
        session = Session(answers=answers)
        self.assertTrue(session.mvp_complete())
        self.assertEqual(session.finalize_diagnosis()["primary"], "Complete bipolar assessment")
        self.assertTrue(any("B25" in text for text in build_clinician_cds(answers)["unresolved"]))

    def test_interview_trail_explains_new_timing_and_history_findings(self):
        cds = build_clinician_cds(period_answers(B25="YES", B24="YES"))
        rows = {row["question_id"]: row for row in cds["interview_trail"]}
        self.assertIn("historical", " ".join(rows["B23"]["decisions"]))
        self.assertIn("same period", " ".join(rows["B24"]["decisions"]))
        self.assertIn("unassessed", " ".join(rows["B25"]["decisions"]))

    def test_other_history_does_not_erase_established_mania(self):
        cds = build_clinician_cds(period_answers(B25="YES"))
        self.assertEqual(cds["primary"], "Bipolar I")
        self.assertTrue(cds["episode_context"]["history_review_required"])

    def test_uncertain_or_missing_activation_timing_is_never_current(self):
        for timing, expected in (("UNSURE", "uncertain"), (None, "not_assessed")):
            with self.subTest(timing=timing):
                cds = build_clinician_cds(period_answers(B23=timing, D21="PAST", B22="PRESENT"))
                self.assertEqual(cds["primary"], "Bipolar I")
                self.assertEqual(cds["episode_context"]["activation_timing"], expected)
                self.assertEqual(cds["episode_context"]["current_activation_psychosis"], "not_assessed")
                self.assertNotIn("Current assessed activation", cds["current_state"])

    def test_depression_only_described_as_current_when_confirmed(self):
        for timing in ("CURRENT", "PAST", "UNSURE", None):
            with self.subTest(timing=timing):
                cds = build_clinician_cds(period_answers(D21=timing))
                self.assertTrue(cds["mde"]["met"])
                self.assertEqual(cds["rule_result"]["current_mde"] == "MET", timing == "CURRENT")
                if timing != "CURRENT":
                    self.assertNotIn("Current depressive episode", cds["current_state"])

    def test_current_duration_never_supplies_historical_depression_duration(self):
        for duration in ("NO", "UNSURE", None):
            with self.subTest(duration=duration):
                report = build_diagnosis_report(period_answers(M03=90, D20=duration, D21="PAST"))
                mde = report["criteria"]["major_depressive_episode"]
                self.assertFalse(mde["duration_two_weeks"])
                self.assertFalse(mde["met"])

    def test_current_duration_never_supplies_activation_duration(self):
        report = build_diagnosis_report(period_answers(M03=90, B03=3))
        self.assertFalse(report["criteria"]["manic_episode"]["duration_gate"])

    def test_missing_timing_never_becomes_current_and_missing_retired_question_is_not_a_gate(self):
        answers = period_answers(B23=None, B24=None, B25=None, D21=None)
        report = build_diagnosis_report(answers)
        self.assertTrue(report["criteria"]["manic_episode"]["met"])
        self.assertNotIn("B24", answers)
        for key in ("activation_timing", "depression_timing", "current_activation_psychosis"):
            self.assertEqual(report["episode_context"][key], "not_assessed")


class AssessedPeriodRoutingTests(unittest.TestCase):
    def test_new_bipolar_questions_only_when_gate_open(self):
        opened = mvp_route({"B01": {"value": "YES"}})
        closed = mvp_route({"B01": {"value": "NO"}})
        for qid in ("B23", "B25"):
            self.assertIn(qid, opened)
            self.assertNotIn(qid, closed)
        self.assertLess(opened.index("B03"), opened.index("B23"))
        self.assertNotIn("B24", opened)
        self.assertNotIn("B24", MVP_QUESTIONS)
        self.assertLess(opened.index("B22"), opened.index("B25"))

    def test_depression_timing_is_conditional(self):
        for value in ("PRESENT", "ABSENT", "UNCERTAIN"):
            self.assertEqual("D21" in mvp_route({"D01": {"value": value}}), value == "PRESENT")
        self.assertNotIn("D21", mvp_route({"D18": {"value": "PRESENT"}}))

    def test_selected_period_anchor_is_patient_facing(self):
        text = patient_facing_text("B03")
        self.assertIn("one particular", text)
        self.assertNotIn("at its longest", text)
        for qid in ("B05", "B06", "B02", "B07", "B08", "B09", "B11", "B12", "B13", "B16", "B20", "B21", "B22"):
            self.assertIn("same", patient_facing_text(qid), qid)

    def test_safety_resume_returns_to_pending_timing_question(self):
        session = Session(answers=period_answers(B23=None))
        self.assertEqual(session.next_question_id(), "B23")
        session.safety_triggered = True
        session.safety_only = True
        from karma.mood_mvp_questions import mvp_safety_route
        for qid in mvp_safety_route(session.answers, force=True):
            session.store_normalized_answer(qid, normalized="PRESENT" if qid == "SR13" else "ABSENT")
        self.assertEqual(session.next_question_id(), "B23")

    def test_progress_modules_include_every_new_question(self):
        session = Session(answers=period_answers())
        session.complete = True
        payload = progress_payload(session)
        self.assertTrue(session.mvp_complete())
        self.assertEqual(payload["route_count"], len(mvp_route(session.answers)))
        blob = json.dumps(payload)
        for qid in ("D21", "B23", "B25"):
            self.assertIn(qid, blob)


class AssessedPeriodNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_legacy_clinical_record_never_surfaces_stale_current_summary(self):
        session = Session(
            answers=period_answers(B23=None, B24=None, B25=None, D21=None),
            complete=True, diagnosis="Bipolar I",
            diagnosis_report={"primary": "Bipolar I", "engine_key": "Bipolar I"},
            cds_ai_rationale={"schema_version": 2, "summary": "Current manic episode with psychosis"},
            turns=[Turn(role="user", text="I discussed an earlier period.")],
        )
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("legacy missing questions must not call model"))
        record = await build_clinical_record(client, session)
        cds = record["mvp_cds"]
        self.assertNotIn("ai_rationale", cds)
        self.assertEqual(cds["episode_context"]["activation_timing"], "not_assessed")
        self.assertEqual(cds["episode_context"]["current_activation_psychosis"], "not_assessed")
        self.assertNotEqual(cds["rule_result"]["current_mde"], "MET")
        client.chat_json.assert_not_called()

    async def test_full_interview_replay_uses_new_questions_and_finishes(self):
        for timing in ("CURRENT", "PAST"):
            with self.subTest(timing=timing):
                expected_answers = period_answers(B23=timing, B22="PRESENT")
                session = Session()
                client = MagicMock()
                asked = []
                for _ in range(80):
                    qid = session.next_question_id()
                    if qid is None:
                        break
                    self.assertIn(qid, expected_answers)
                    value = expected_answers[qid]["value"]
                    reply = f"My answer for {qid} is {value}."
                    client.chat_json = AsyncMock(return_value={"normalized": value, "evidence": reply})
                    session.current_qid = qid
                    if qid == "B03":
                        self.assertIn("one particular", _fixed_assistant_reply(session))
                    await _normalize_current_only(client, session, reply)
                    asked.append(qid)
                self.assertTrue(session.mvp_complete())
                self.assertEqual(len(asked), len(set(asked)))
                for qid in ("D21", "B23", "B25"):
                    self.assertIn(qid, asked)
                self.assertEqual(session.finalize_diagnosis()["primary"], "Bipolar I")
                self.assertEqual(session.diagnosis_report["episode_context"]["activation_timing"], "current" if timing == "CURRENT" else "historical")

    async def test_all_new_chips_normalize_without_model(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("chip must not call model"))
        for qid in ("D21", "B23", "B25"):
            for label, value in chip_options_for(qid):
                output = await normalize_answer(get_question_spec(qid), label, client)
                self.assertEqual(output["normalized"], value)
        client.chat_json.assert_not_called()

    async def test_timing_free_text_and_one_question_per_turn(self):
        session = Session(answers=period_answers(B23=None, B24=None, B25=None))
        session.current_qid = "B23"
        reply = "That ended last year, but I had another period too."
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"normalized": "PAST", "evidence": "ended last year"})
        await _normalize_current_only(client, session, reply)
        self.assertEqual(session.answers["B23"]["value"], "PAST")
        self.assertNotIn("B25", session.answers)
        self.assertNotIn("B24", session.answers)
        prompt = _build_user_prompt(get_question_spec("B23"), reply)
        self.assertIn("CURRENT, PAST, or UNSURE", prompt)

    async def test_model_failure_leaves_timing_unsure(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("unavailable"))
        output = await normalize_answer(get_question_spec("B23"), "It was some time ago", client)
        self.assertEqual(output["normalized"], "UNSURE")

    def test_invalid_or_yes_no_timing_cannot_become_current(self):
        for value in ("YES", "NO", "PRESENT", "something else", None):
            result = parse_normalize_payload(get_question_spec("D21"), {"normalized": value}, "yes")
            self.assertEqual(result["normalized"], "UNSURE")


class AssessedPeriodPersistenceTests(unittest.TestCase):
    def test_actual_file_store_save_and_reload_preserves_new_answers(self):
        session = Session(answers=period_answers(B22="PRESENT"), complete=True)
        session.finalize_diagnosis()
        with TemporaryDirectory() as directory:
            store = Path(directory) / "notes.json"
            with patch("karma.notes.STORE", store), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
                refresh_and_save(session)
                record = json.loads(store.read_text())["by_session"][session.id]
            restored = session_from_record(record)
        for qid in ("D21", "B23", "B25"):
            self.assertEqual(restored.answers[qid], session.answers[qid])
        self.assertEqual(restored.diagnosis_report["episode_context"], session.diagnosis_report["episode_context"])
        self.assertEqual(restored.diagnosis_report["episode_context"]["current_activation_psychosis"], "not_assessed")

    def test_old_rationale_version_is_invalidated(self):
        self.assertTrue(_rationale_needs_refresh({
            "schema_version": 2, "summary": "Current mania", "lead": "Current mania",
        }))

    def test_local_record_round_trip_keeps_answers_and_pending_question(self):
        session = Session(answers=period_answers(B25=None, B22="PRESENT"), current_qid="B25")
        record = json.loads(json.dumps(_record(session)))
        restored = session_from_record(record)
        self.assertEqual(restored.answers, session.answers)
        self.assertEqual(restored.next_question_id(), "B25")
        self.assertEqual(restored.current_qid, "B25")
        self.assertEqual(build_diagnosis_report(restored.answers), build_diagnosis_report(session.answers))

    def test_database_row_adapter_preserves_timing_in_existing_json(self):
        session = Session(answers=period_answers(B22="PRESENT"))
        record = _record(session)
        row = _intake_row({"id": session.id, "answers": record["answers"], "clinician_meta": record["clinician_meta"]})
        restored = session_from_record(row)
        self.assertEqual(restored.answers["B23"]["value"], "PAST")
        self.assertEqual(build_clinician_cds(restored.answers)["episode_context"]["current_activation_psychosis"], "not_assessed")

    def test_packet_and_fallback_respect_historical_psychosis(self):
        session = Session(answers=period_answers(B22="PRESENT", D21="PAST"), complete=True)
        session.finalize_diagnosis()
        packet = build_doctor_packet(session)
        self.assertEqual(packet["episode_context"]["activation_timing"], "historical")
        self.assertEqual(packet["safety"]["current_activation_psychosis"], "not_assessed")
        self.assertIn("Assessed period timing", packet_markdown(packet))
        rationale = build_cds_ai_rationale_fallback(session)
        self.assertNotIn("A current major depressive episode", rationale["summary"])
        self.assertIn("historical", rationale["summary"])
        self.assertIn("Current activation psychosis: not assessed", rationale["summary"])


if __name__ == "__main__":
    unittest.main()
