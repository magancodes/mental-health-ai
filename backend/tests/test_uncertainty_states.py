"""Uncertainty survives episode decisions, clinician views and persistence."""

import json
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from karma.clinical import build_clinical_record
from karma.db import _intake_row
from karma.mood_mvp_questions import MDE_DOMAINS, chip_options_for, get_question_spec
from karma.mood_rules import build_clinician_cds, build_diagnosis_report
from karma.normalizer import normalize_answer
from karma.notes import _cds_rationale_context, refresh_and_save, session_from_record
from karma.packet import build_doctor_packet
from karma.session import Session, Turn
from tests.test_assessed_periods import period_answers


MARKERS = ("B20", "B21", "B22")


class SeverityUncertaintyTests(unittest.TestCase):
    def test_all_severity_combinations_at_duration_boundaries(self):
        # 64 evidence combinations at each boundary, including mixed confirmed
        # positives and unknowns. Unknown must neither prove nor exclude mania.
        states = {"PRESENT": "present", "ABSENT": "absent", "UNCERTAIN": "uncertain", None: "not_assessed"}
        for duration in (3, 4, 7):
            for values in product(states, repeat=3):
                changes = dict(zip(MARKERS, values))
                with self.subTest(duration=duration, **changes):
                    report = build_diagnosis_report(period_answers(B03=duration, **changes))
                    mania = report["criteria"]["manic_episode"]
                    hypomania = report["criteria"]["hypomanic_episode"]
                    expected_findings = {qid: states[value] for qid, value in changes.items()}
                    self.assertEqual(mania["severity_findings"], expected_findings)
                    self.assertEqual(hypomania["severity_findings"], expected_findings)
                    all_negative = all(value == "ABSENT" for value in values)
                    mania_supported = values[1] == "PRESENT" or values[2] == "PRESENT" or (duration >= 7 and values[0] == "PRESENT")
                    self.assertEqual(mania["met"], mania_supported)
                    self.assertEqual(hypomania["met"], duration >= 4 and all_negative)
                    if mania_supported:
                        self.assertEqual(report["primary"], "Bipolar I")
                    elif not all_negative:
                        self.assertEqual(report["primary"], "Complete bipolar assessment")
                    if not any(value == "PRESENT" for value in values) and not all_negative:
                        self.assertEqual(report["statuses"]["lifetime_mania"], "unknown_incomplete")
                        self.assertEqual(hypomania["status"], "unknown_incomplete")
                    expected_state = (
                        "present" if "PRESENT" in values else "absent" if all_negative
                        else "uncertain" if "UNCERTAIN" in values else "not_assessed"
                    )
                    self.assertEqual(hypomania["severity_state"], expected_state)

    def test_legacy_unknown_and_invalid_values_never_clear_severity(self):
        for qid in MARKERS:
            for value in ("UNSURE", "UNKNOWN", "unknown", "not_asked", "NOT_ASSESSED", "invalid", False):
                with self.subTest(qid=qid, value=value):
                    changes = dict.fromkeys(MARKERS, "ABSENT")
                    changes[qid] = value
                    report = build_diagnosis_report(period_answers(B03=5, **changes))
                    self.assertEqual(report["primary"], "Complete bipolar assessment")
                    self.assertFalse(report["criteria"]["hypomanic_episode"]["met"])
                    self.assertNotEqual(report["criteria"]["hypomanic_episode"]["severity_findings"][qid], "absent")

    def test_explicit_states_reach_checklists_packet_and_rationale(self):
        answers = period_answers(B03=5, B20="UNCERTAIN", B21="ABSENT", B22=None)
        session = Session(answers=answers)
        session.finalize_diagnosis()
        cds = build_clinician_cds(answers)
        findings = {"B20": "uncertain", "B21": "absent", "B22": "not_assessed"}
        self.assertEqual(cds["activation"]["severity_findings"], findings)
        for qid, state in findings.items():
            item = next(item for item in cds["activation"]["items"] if item["text"].endswith(f"({qid})"))
            self.assertEqual(item["state"], state)
            self.assertFalse(item["ok"])
        packet = build_doctor_packet(session)
        self.assertEqual(packet["provisional_diagnosis"]["criteria"]["hypomanic_episode"]["severity_findings"], findings)
        context = _cds_rationale_context(session)
        self.assertEqual(context["activation"]["severity_findings"], findings)
        for qid in ("B20", "B22"):
            self.assertTrue(any(item["text"].endswith(f"({qid})") for item in context["activation"]["items"]))
            self.assertTrue(any(qid in item for item in packet["missing_information"]))

    def test_old_false_hypomania_result_is_recomputed_on_reload(self):
        answers = period_answers(B03=5, B20="UNCERTAIN", B21="UNCERTAIN", B22="UNCERTAIN")
        restored = session_from_record({
            "complete": True, "answers": answers, "diagnosis": "Bipolar II",
            "diagnosis_report": {"primary": "Bipolar II", "assessment_version": "assessed-period-psychosis-2"},
            "cds_ai_rationale": {"schema_version": 6, "summary": "Old hypomanic conclusion", "lead": "Old result"},
        })
        self.assertEqual(restored.diagnosis, "Complete bipolar assessment")
        self.assertEqual(restored.diagnosis_report["criteria"]["hypomanic_episode"]["severity_state"], "uncertain")
        self.assertIsNone(restored.cds_ai_rationale)


class DepressionDomainUncertaintyTests(unittest.TestCase):
    def test_each_domain_preserves_all_supported_evidence_combinations(self):
        for domain, qids in MDE_DOMAINS.items():
            for values in product(("PRESENT", "ABSENT", "UNCERTAIN", None), repeat=len(qids)):
                with self.subTest(domain=domain, values=values):
                    cds = build_clinician_cds(period_answers(**dict(zip(qids, values))))
                    row = next(row for row in cds["mde"]["domains"] if row["id"] == domain)
                    expected = (
                        "present" if "PRESENT" in values
                        else "uncertain" if "UNCERTAIN" in values
                        else "absent" if all(value == "ABSENT" for value in values)
                        else "not_asked"
                    )
                    self.assertEqual(row["status"], expected)
                    self.assertEqual(row["ok"], expected == "present")

    def test_legacy_invalid_domain_answer_is_unknown_rather_than_absent(self):
        for value in ("UNSURE", "invalid", False):
            cds = build_clinician_cds(period_answers(D01=value))
            row = next(row for row in cds["mde"]["domains"] if row["id"] == "depressed_mood")
            self.assertEqual(row["status"], "uncertain")


class IntakeUncertaintyTests(unittest.IsolatedAsyncioTestCase):
    async def test_partial_group_is_not_displayed_as_a_confirmed_negative(self):
        session = Session(answers=period_answers(D10="ABSENT", D11=None), turns=[Turn(role="user", text="My appetite did not change.", qid="D10")])
        record = await build_clinical_record(MagicMock(), session)
        domain = next(item for item in record["mvp_cds"]["mde"]["domains"] if item["id"] == "appetite_or_weight")
        self.assertEqual(domain["status"], "not_asked")
        row = next(item for item in record["evidence"] if item["r"] == ["D10", "D11"])
        self.assertEqual(row["sl"], "Not assessed")
        self.assertEqual(row["s"], "amber")

    async def test_uncertain_chips_survive_completed_route_save_reload_and_evidence_view(self):
        session = Session(answers=period_answers(B03=5, B20="ABSENT", B21="ABSENT", B22="ABSENT", P01="UNCERTAIN", P02="UNSURE", P03="UNSURE"))
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("chips do not need a model"))
        for qid in (*MARKERS, "D01"):
            label = next(label for label, value in chip_options_for(qid) if value == "UNCERTAIN")
            normalized = await normalize_answer(get_question_spec(qid), label, client)
            self.assertEqual(normalized["normalized"], "UNCERTAIN")
            session.store_normalized_answer(qid, normalized=normalized["normalized"], evidence=normalized["evidence"], raw=label)
        client.chat_json.assert_not_called()
        self.assertTrue(session.mvp_complete())
        session.complete = True
        session.turns = [Turn(role="user", text="I am not sure.", qid="D01")]
        session.finalize_diagnosis()
        self.assertEqual(session.diagnosis, "Complete bipolar assessment")
        with TemporaryDirectory() as directory:
            store = Path(directory) / "notes.json"
            with patch("karma.notes.STORE", store), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
                refresh_and_save(session, require_persistence=True)
                record = json.loads(store.read_text())["by_session"][session.id]
        db_record = _intake_row({"id": session.id, "answers": record["answers"], "complete": True, "clinician_meta": record["clinician_meta"], "transcript": record["transcript"]})
        for saved in (record, db_record):
            restored = session_from_record(saved)
            self.assertEqual(restored.finalize_diagnosis()["primary"], "Complete bipolar assessment")
            for qid in (*MARKERS, "D01"):
                self.assertEqual(restored.answers[qid]["value"], "UNCERTAIN")
            model = MagicMock()
            model.chat_json = AsyncMock(return_value={})
            with patch("karma.notes.refresh_and_save"):
                clinical = await build_clinical_record(model, restored)
            self.assertEqual(clinical["mvp_cds"]["activation"]["severity_state"], "uncertain")
            row = next(row for row in clinical["evidence"] if row["r"] == ["D01"])
            self.assertEqual(row["sl"], "Uncertain")

    async def test_normalizer_failure_is_not_a_negative_answer(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
        answers = period_answers(B03=5, B20="ABSENT", B21="ABSENT", B22="ABSENT")
        for qid in (*MARKERS, "D01"):
            result = await normalize_answer(get_question_spec(qid), "I cannot remember enough to answer that question.", client)
            self.assertEqual(result["normalized"], "UNCERTAIN")
            answers[qid]["value"] = result["normalized"]
        report = build_diagnosis_report(answers)
        self.assertEqual(report["primary"], "Complete bipolar assessment")
        self.assertEqual(report["criteria"]["hypomanic_episode"]["severity_state"], "uncertain")


if __name__ == "__main__":
    unittest.main()
