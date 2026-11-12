"""Exposure/causation separation, review provenance and live-route regression."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from karma.app import app, RECORD_CACHE
from karma.causality import SOURCES, evidence_hash
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import (
    MVP_QUESTIONS, RULE_OUT_FOLLOWUPS, chip_options_for, get_question_spec,
    mvp_route, next_mvp_question,
)
from karma.mood_rules import build_diagnosis_report, build_clinician_cds
from karma.normalizer import normalize_answer, parse_normalize_payload, _build_user_prompt
from karma.interviewer import _normalize_current_only, _fixed_assistant_reply
from karma.notes import refresh_and_save, session_from_record, progress_payload, build_cds_ai_rationale_fallback, _record
from karma.packet import build_doctor_packet, packet_markdown
from karma.db import _intake_row
from karma.session import Session
from tests.test_assessed_periods import period_answers


def reviewed(answers, source="substance", decision="LIKELY"):
    return {source: {
        "source": "clinician", "clinician_id": "c1", "clinician_name": "Test clinician",
        "decision": decision, "rationale": "Synthetic clinical adjudication for the assessed period",
        "reviewed_at": "2026-11-11T00:00:00Z", "evidence_hash": evidence_hash(answers),
    }}


def complete_followups(answers):
    answers = {key: dict(value) for key, value in answers.items()}
    for screen, ids in RULE_OUT_FOLLOWUPS.items():
        if (answers.get(screen) or {}).get("value") in {"YES", "UNSURE"}:
            for qid in ids:
                answers.setdefault(qid, {"value": "UNSURE", "feature": MVP_QUESTIONS[qid].feature})
    return answers


class CausalityRulesTests(unittest.TestCase):
    def test_negative_screens_keep_provisional_diagnosis(self):
        report = build_diagnosis_report(period_answers())
        self.assertEqual(report["primary"], "Bipolar I")
        self.assertEqual(report["assessment_status"], "PROVISIONAL_DIAGNOSIS")
        self.assertEqual(report["criteria"]["exclusions"]["missing_information"], [])
        self.assertTrue(any("depressive period" in item for item in report["missing_information"]))

    def test_each_unasked_uncertain_or_positive_screen_is_explicitly_unresolved(self):
        for source, (qid, _, _) in SOURCES.items():
            for value in (None, "UNSURE", "YES", "not_asked"):
                with self.subTest(source=source, value=value):
                    report = build_diagnosis_report(period_answers(**{qid: value}))
                    self.assertEqual(report["primary"], "Bipolar I")
                    self.assertEqual(report["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")
                    exclusions = report["criteria"]["exclusions"]
                    self.assertIn(source, exclusions["unresolved"])
                    self.assertFalse(exclusions["blocks_primary_mood_diagnosis"])
                    self.assertTrue(any(qid in item for item in report["missing_information"]))

    def test_patient_association_pattern_never_proves_likely_causation(self):
        answers = complete_followups(period_answers(SUB01="YES", SUB02="AFTER", SUB03="NO", SUB04="RESOLVED"))
        report = build_diagnosis_report(answers)
        self.assertTrue(report["route_complete"])
        self.assertEqual(report["primary"], "Bipolar I")
        self.assertEqual(report["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")
        self.assertTrue(report["criteria"]["exclusions"]["details"]["substance"]["temporal_association_evidence"])

    def test_independence_is_evidence_without_automatic_causal_clearance(self):
        report = build_diagnosis_report(complete_followups(period_answers(SUB01="YES", SUB02="BEFORE", SUB03="YES", SUB04="NOT_STOPPED")))
        detail = report["criteria"]["exclusions"]["details"]["substance"]
        self.assertEqual(detail["state"], "unresolved")
        self.assertEqual(len(detail["independence_evidence"]), 2)

    def test_each_authenticated_likely_cause_blocks_primary_bipolar(self):
        for source, (qid, _, _) in SOURCES.items():
            with self.subTest(source=source):
                answers = complete_followups(period_answers(**{qid: "YES"}))
                report = build_diagnosis_report(answers, reviewed(answers, source))
                self.assertTrue(report["criteria"]["manic_episode"]["met"])
                self.assertEqual(report["primary"], "Causality hold")
                self.assertEqual(report["assessment_status"], "PRIMARY_BIPOLAR_DIAGNOSIS_BLOCKED_BY_CAUSAL_ALTERNATIVE")

    def test_unlikely_and_unresolved_clinician_decisions_are_distinct(self):
        answers = complete_followups(period_answers(SUB01="YES"))
        for decision, status in (("UNLIKELY", "PROVISIONAL_DIAGNOSIS"), ("UNRESOLVED", "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")):
            with self.subTest(decision=decision):
                report = build_diagnosis_report(answers, reviewed(answers, decision=decision))
                self.assertEqual(report["primary"], "Bipolar I")
                self.assertEqual(report["assessment_status"], status)

    def test_clearance_of_one_source_does_not_clear_others(self):
        answers = period_answers(SUB01="YES", MED01="UNSURE")
        report = build_diagnosis_report(answers, reviewed(answers, decision="UNLIKELY"))
        self.assertEqual(report["criteria"]["exclusions"]["unresolved"], ["medication"])
        self.assertEqual(report["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")

    def test_changed_evidence_invalidates_both_prior_likely_and_unlikely_review(self):
        for decision in ("LIKELY", "UNLIKELY"):
            with self.subTest(decision=decision):
                answers = period_answers(SUB01="YES")
                reviews = reviewed(answers, decision=decision)
                changed = complete_followups(answers)
                report = build_diagnosis_report(changed, reviews)
                self.assertEqual(report["primary"], "Bipolar I")
                detail = report["criteria"]["exclusions"]["details"]["substance"]
                self.assertTrue(detail["review"]["stale"])
                self.assertEqual(detail["state"], "unresolved")

    def test_invalid_patient_or_unattributed_causal_assertions_are_not_trusted(self):
        answers = period_answers(SUB01="YES")
        for change in ({"source": "patient"}, {"clinician_id": ""}, {"rationale": ""}, {"evidence_hash": "bad"}):
            reviews = reviewed(answers)
            reviews["substance"].update(change)
            report = build_diagnosis_report(answers, reviews)
            self.assertEqual(report["primary"], "Bipolar I")
            self.assertEqual(report["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")

    def test_report_cds_and_packet_have_identical_status_and_missing_information(self):
        answers = period_answers(SUB01="UNSURE")
        report = build_diagnosis_report(answers)
        cds = build_clinician_cds(answers)
        packet = build_doctor_packet(Session(answers=answers))
        for output in (cds, packet):
            self.assertEqual(output["assessment_status"], report["assessment_status"])
            self.assertEqual(output["missing_information"], report["missing_information"])
        self.assertEqual(report["criteria"]["exclusions"]["scope"], "assessed_activation")
        self.assertEqual(packet["provisional_diagnosis"]["assessment_status"], report["assessment_status"])
        self.assertIn("PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS", packet_markdown(packet))

    def test_fallback_does_not_clear_all_exclusions_when_one_screen_is_negative(self):
        answers = period_answers(MED01="UNSURE")
        session = Session(answers=answers)
        session.finalize_diagnosis()
        rationale = build_cds_ai_rationale_fallback(session)
        self.assertEqual(rationale["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")
        self.assertNotIn("Causality exclusions cleared", rationale["key_factors"])
        self.assertEqual(rationale["missing_information"], session.diagnosis_report["missing_information"])

    def test_cds_explicitly_labels_clinician_likely_causation(self):
        answers = period_answers(MED01="YES")
        cds = build_clinician_cds(answers, causality_reviews=reviewed(answers, "medication"))
        self.assertEqual(cds["rule_result"]["exclusions"], "LIKELY CAUSAL")


class CausalityInterviewTests(unittest.IsolatedAsyncioTestCase):
    def test_followups_are_conditional_and_immediately_follow_their_screen(self):
        for source, (screen, _, _) in SOURCES.items():
            for value in (None, "NO", "YES", "UNSURE"):
                with self.subTest(source=source, value=value):
                    answers = period_answers(**{screen: value})
                    route = mvp_route(answers)
                    ids = RULE_OUT_FOLLOWUPS[screen]
                    for qid in ids:
                        self.assertEqual(qid in route, value in {"YES", "UNSURE"})
                    if value in {"YES", "UNSURE"}:
                        self.assertEqual(route[route.index(screen)+1:route.index(screen)+1+len(ids)], ids)

    def test_exposure_followups_are_in_progress_modules_and_gate_counts(self):
        session = Session(answers=period_answers(SUB01="YES", MED01="UNSURE", MEDC01="YES"))
        progress = progress_payload(session)
        gates = {item["id"]: item for item in progress["open_gates"]}
        for qid, ids in RULE_OUT_FOLLOWUPS.items():
            self.assertEqual(gates[qid.lower()+"_followups"]["questions_added"], len(ids))
            for followup in ids:
                self.assertIn(followup, json.dumps(progress))

    def test_health_questions_anchor_to_assessed_period(self):
        for gate, expected in ((True, "high-energy"), (False, "low-mood")):
            session = Session(current_qid="SUB01", bipolar_block_open=gate)
            self.assertIn(expected, _fixed_assistant_reply(session))

    async def test_new_chips_normalize_without_model_calls(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("no model for chips"))
        for ids in RULE_OUT_FOLLOWUPS.values():
            for qid in ids:
                for label, value in chip_options_for(qid):
                    out = await normalize_answer(get_question_spec(qid), label, client)
                    self.assertEqual(out["normalized"], value)
        client.chat_json.assert_not_called()

    def test_invalid_sequence_or_response_cannot_become_causation(self):
        for qid in ("SUB02", "SUB04", "MED03"):
            out = parse_normalize_payload(get_question_spec(qid), {"normalized": "LIKELY", "evidence": "yes"}, "yes")
            self.assertEqual(out["normalized"], "UNSURE")
        prompt = _build_user_prompt(get_question_spec("SUB01"), "yes")
        self.assertIn("not causation", prompt)

    async def test_replay_each_positive_screen_collects_followups_and_stays_provisional(self):
        for source, (screen, _, _) in SOURCES.items():
            with self.subTest(source=source):
                expected = complete_followups(period_answers(**{screen: "YES"}))
                session = Session()
                client = MagicMock()
                for _ in range(100):
                    qid = session.next_question_id()
                    if qid is None:
                        break
                    session.current_qid = qid
                    value = expected[qid]["value"]
                    reply = f"For {qid}, the answer is {value}."
                    client.chat_json = AsyncMock(return_value={"normalized": value, "evidence": reply})
                    await _normalize_current_only(client, session, reply)
                self.assertTrue(session.mvp_complete())
                report = session.finalize_diagnosis()
                self.assertEqual(report["primary"], "Bipolar I")
                self.assertEqual(report["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")


class CausalityPersistenceTests(unittest.TestCase):
    def test_database_row_adapter_preserves_causal_adjudication(self):
        answers = complete_followups(period_answers(SUB01="YES"))
        session = Session(answers=answers, complete=True, causality_reviews=reviewed(answers))
        session.finalize_diagnosis()
        record = _record(session)
        row = _intake_row({"id": session.id, "complete": True, "answers": record["answers"], "clinician_meta": record["clinician_meta"]})
        restored = session_from_record(row)
        self.assertEqual(restored.causality_reviews, session.causality_reviews)
        self.assertEqual(restored.finalize_diagnosis()["primary"], "Causality hold")

    def test_review_provenance_and_hash_survive_actual_file_round_trip(self):
        answers = complete_followups(period_answers(SUB01="YES"))
        session = Session(answers=answers, complete=True, causality_reviews=reviewed(answers))
        session.finalize_diagnosis()
        with TemporaryDirectory() as directory:
            store = Path(directory) / "notes.json"
            with patch("karma.notes.STORE", store), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
                refresh_and_save(session, require_persistence=True)
                saved = json.loads(store.read_text())["by_session"][session.id]
            restored = session_from_record(saved)
        self.assertEqual(evidence_hash(restored.answers), evidence_hash(answers))
        self.assertEqual(restored.causality_reviews, session.causality_reviews)
        self.assertEqual(restored.finalize_diagnosis()["primary"], "Causality hold")
        self.assertEqual(cds_from_session(restored)["exclusions"]["details"]["substance"]["review"]["clinician_id"], "c1")

    def test_legacy_exposure_hold_is_not_reinterpreted_as_likely_cause(self):
        row = {"complete": True, "answers": period_answers(SUB01="YES"), "diagnosis": "Causality hold", "diagnosis_report": {"primary": "Causality hold"}}
        session = session_from_record(row)
        self.assertEqual(session.diagnosis_report["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")
        self.assertEqual(session.diagnosis, "Bipolar I")

    def test_changed_patient_answer_invalidates_cached_reports_and_review(self):
        answers = complete_followups(period_answers(SUB01="YES"))
        session = Session(answers=answers, causality_reviews=reviewed(answers), complete=True)
        session.finalize_diagnosis()
        session.store_normalized_answer("SUB02", normalized="BEFORE", evidence="before")
        self.assertIsNone(session.diagnosis_report)
        self.assertEqual(session.finalize_diagnosis()["assessment_status"], "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS")


class CausalityApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        answers = complete_followups(period_answers(SUB01="YES"))
        self.session = Session(id="causal-test", answers=answers, assigned_to="c1", complete=True)
        self.user = SimpleNamespace(id="c1", name="Clinician", role="clinician")
        self.payload = {"source": "substance", "decision": "LIKELY", "rationale": "Reviewed temporal and independent evidence", "evidence_hash": evidence_hash(answers)}
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def asyncTearDown(self):
        await self.client.aclose()
        RECORD_CACHE.pop(self.session.id, None)

    async def post_review(self, payload=None, user=None, persist_error=None):
        with patch("karma.app.require_staff", return_value=user or self.user), patch("karma.app._load_session", return_value=self.session), patch("karma.notes.refresh_and_save", side_effect=persist_error) as save:
            response = await self.client.post(f"/api/clinician/session/{self.session.id}/causality-review", json=self.payload if payload is None else payload)
            return response, save

    async def test_requires_authentication(self):
        response = await self.client.post(f"/api/clinician/session/{self.session.id}/causality-review", json=self.payload)
        self.assertIn(response.status_code, (401, 403))

    async def test_only_assigned_clinician_can_adjudicate(self):
        for role, identity in (("patient", "c1"), ("nurse", "c1"), ("admin", "c1"), ("clinician", "other")):
            response, save = await self.post_review(user=SimpleNamespace(id=identity, name="Other", role=role))
            self.assertEqual(response.status_code, 403)
            save.assert_not_called()

    async def test_rejects_invalid_input_and_stale_review_snapshot(self):
        for change, status in (({"source": "invalid"}, 400), ({"source": []}, 400), ({"decision": []}, 400), ({"decision": "PRESENT"}, 400), ({"rationale": ""}, 400), ({"rationale": {}}, 400), ({"evidence_hash": "old"}, 409)):
            response, save = await self.post_review({**self.payload, **change})
            self.assertEqual(response.status_code, status, response.text)
            save.assert_not_called()
            self.assertEqual(self.session.causality_reviews, {})

    async def test_success_records_provenance_recomputes_and_invalidates_cache(self):
        RECORD_CACHE[self.session.id] = (0, {"stale": True})
        response, save = await self.post_review()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["assessment"]["primary"], "Causality hold")
        self.assertEqual(self.session.causality_reviews["substance"]["clinician_id"], "c1")
        self.assertNotIn(self.session.id, RECORD_CACHE)
        self.assertTrue(save.call_args.kwargs["require_persistence"])

    async def test_persistence_failure_does_not_apply_in_memory_review(self):
        response, _ = await self.post_review(persist_error=RuntimeError("disk unavailable"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.session.causality_reviews, {})
        self.assertIsNone(self.session.diagnosis)

    async def test_http_review_saves_to_real_temporary_file_and_reloads(self):
        with TemporaryDirectory() as directory:
            store = Path(directory) / "notes.json"
            with patch("karma.app.require_staff", return_value=self.user), patch("karma.app._load_session", return_value=self.session), patch("karma.notes.STORE", store), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
                response = await self.client.post(f"/api/clinician/session/{self.session.id}/causality-review", json=self.payload)
                self.assertEqual(response.status_code, 200, response.text)
                restored = session_from_record(json.loads(store.read_text())["by_session"][self.session.id])
        self.assertEqual(restored.finalize_diagnosis()["primary"], "Causality hold")
        self.assertEqual(restored.causality_reviews["substance"]["decision"], "LIKELY")


if __name__ == "__main__":
    unittest.main()
