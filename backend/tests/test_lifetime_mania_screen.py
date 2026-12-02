import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from karma.clinical import build_clinical_record, cds_from_session
from karma.db import _intake_row
from karma.interviewer import _fixed_assistant_reply, _normalize_current_only
from karma.mood_mvp_questions import BIPOLAR_ORDER, LIFETIME_MANIA_ROUTE, chip_options_for
from karma.notes import _record, progress_payload, refresh_and_save, session_from_record
from karma.packet import build_doctor_packet
from karma.session import SESSIONS, Session, Turn, get_or_create
from tests.test_assessed_periods import period_answers
from tests.test_exclusion_causality import reviewed
from tests.test_mood_mvp_one_question import _mdd_session_answers


def fresh_intake():
    session = get_or_create(None)
    SESSIONS.pop(session.id)
    session.mood_route_version = LIFETIME_MANIA_ROUTE
    from karma.specifier_config import make_config
    session.assessment_config = make_config(LIFETIME_MANIA_ROUTE)
    return session


def ready_after_safety():
    session = fresh_intake()
    answers = _mdd_session_answers()
    for qid in session.required_ids():
        if qid == "B26":
            break
        session.answers[qid] = answers[qid]
    return session


def early_episode(**overrides):
    session = fresh_intake()
    values = {
        "B26": "YES", "B27": "YES", "B28": "At the start of last summer", "B01": None,
        **overrides,
    }
    session.answers = period_answers(**values)
    return session


class LifetimeManiaRoutingTests(unittest.TestCase):
    def test_screen_follows_negative_safety_and_preserves_later_activation_screen(self):
        session = ready_after_safety()
        self.assertEqual(session.next_question_id(), "B26")
        self.assertEqual(progress_payload(session)["active_module"], "past")
        session.store_normalized_answer("B26", normalized="NO")
        self.assertEqual(session.next_question_id(), "D19")
        self.assertIn("B01", session.required_ids())
        self.assertNotIn("B27", session.required_ids())

    def test_yes_and_not_sure_open_immediate_episode_followup(self):
        for screen in ("YES", "UNSURE"):
            with self.subTest(screen=screen):
                session = ready_after_safety()
                session.store_normalized_answer("B26", normalized=screen)
                self.assertEqual(session.next_question_id(), "B27")
                session.store_normalized_answer("B27", normalized="YES")
                self.assertEqual(session.next_question_id(), "B28")
                session.store_normalized_answer("B28", normalized="Last summer")
                self.assertEqual(session.next_question_id(), "B03")
                self.assertNotIn("B01", session.required_ids())

    def test_safety_ladder_and_earlier_interrupt_resume(self):
        for disposition, expected in (("PRESENT", "B26"), ("ABSENT", None), ("UNCERTAIN", None)):
            with self.subTest(disposition=disposition):
                session = ready_after_safety()
                session.store_normalized_answer("D18", normalized="PRESENT")
                self.assertEqual(session.next_question_id(), "SR02")
                for qid in session.required_ids():
                    if qid.startswith("SR") and qid != "SR13":
                        session.store_normalized_answer(qid, normalized="ABSENT")
                self.assertEqual(session.next_question_id(), "SR13")
                session.store_normalized_answer("SR13", normalized=disposition)
                self.assertEqual(session.next_question_id(), expected)

        session = ready_after_safety()
        session.answers.pop("D11")
        session.store_normalized_answer("D18", normalized="PRESENT")
        session.safety_only = True
        self.assertEqual(session.next_question_id(), "SR02")
        self.assertNotIn("B26", session.required_ids())
        for qid in session.required_ids():
            session.store_normalized_answer(qid, normalized="PRESENT" if qid == "SR13" else "ABSENT")
        self.assertEqual(session.next_question_id(), "D11")

    def test_saved_legacy_intake_keeps_original_route(self):
        session = ready_after_safety()
        row = _record(session)
        row["clinician_meta"].pop("mood_route_version")
        restored = session_from_record(row)
        self.assertEqual(restored.next_question_id(), "D19")
        self.assertNotIn("B26", restored.required_ids())


class LifetimeManiaDecisionTests(unittest.TestCase):
    def test_supported_mania_and_clear_hypomania_keep_their_distinct_routes(self):
        session = early_episode()
        result = session.finalize_diagnosis()
        self.assertEqual(result["primary"], "Bipolar I")
        self.assertEqual(result["statuses"]["lifetime_mania"], "met")
        self.assertEqual(result["criteria"]["exclusions"]["scope"], "assessed_activation")
        self.assertEqual(result["criteria"]["major_depressive_episode"]["exclusion_status"], "unknown")
        self.assertNotIn("B01", session.answers)

        session = early_episode(B26="NO", B27=None, B28=None, B01="YES", B20="ABSENT", B03=5)
        self.assertEqual(session.finalize_diagnosis()["primary"], "Bipolar II")

    def test_each_boundary_finding_routes_to_review_with_evidence_and_discriminators(self):
        for qid, label in (("B20", "Marked impairment"), ("B21", "Hospitalization"), ("B22", "Psychosis")):
            with self.subTest(qid=qid):
                overrides = {"B20": "ABSENT", "B21": "ABSENT", "B22": "ABSENT", "B04": "UNSURE", qid: "PRESENT"}
                session = early_episode(**overrides)
                cds = cds_from_session(session)
                self.assertEqual(cds["primary"], "Evaluate mania")
                self.assertEqual(cds["mania_review"]["findings"], [{"question_id": qid, "label": label}])
                self.assertEqual(cds["mania_review"]["period_description"], "At the start of last summer")
                self.assertIn(label.lower(), cds["current_state"])
                self.assertTrue(any("B04" in item for item in cds["mania_review"]["remaining_criteria"]))
                self.assertEqual(session.mood_assessment()["statuses"]["lifetime_mania"], "unknown_incomplete")

    def test_later_episode_boundary_report_is_retained_despite_early_negative(self):
        session = early_episode(B26="NO", B27=None, B28=None, B01="YES", B03=3)
        result = session.mood_assessment()
        self.assertEqual(result["primary"], "Evaluate mania")
        self.assertTrue(result["mania_review"]["conflicts"])
        self.assertTrue(any("duration" in item for item in result["mania_review"]["remaining_criteria"]))

    def test_causality_hold_keeps_boundary_review_visible(self):
        session = early_episode(B03=3, SUB01="YES")
        session.causality_reviews = reviewed(session.answers, decision="LIKELY")
        cds = cds_from_session(session)
        self.assertEqual(cds["primary"], "Causality hold")
        self.assertEqual(cds["mania_review"]["findings"][0]["question_id"], "B20")
        self.assertTrue(any("marked impairment reported" in item for item in cds["unresolved"]))

    def test_unidentified_conflicting_and_additional_periods_cannot_clear_history(self):
        for overrides in (
            {"B26": "UNSURE", "B27": "NO", "B28": None, "B01": "NO", "B20": None},
            {"B26": "YES", "B20": "ABSENT", "B03": 5},
            {"B26": "UNSURE", "B20": "ABSENT", "B03": 5, "B25": "YES"},
        ):
            with self.subTest(overrides=overrides):
                session = early_episode(**overrides)
                if overrides.get("B27") == "NO":
                    self.assertNotIn("B28", session.required_ids())
                report = session.mood_assessment()
                self.assertEqual(report["primary"], "Complete bipolar assessment")
                self.assertEqual(report["statuses"]["lifetime_mania"], "unknown_incomplete")


class LifetimeManiaIntakeTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_intake_replay_reload_progress_and_clinician_output(self):
        session = fresh_intake()
        fixture = period_answers(
            M00="I've been feeling low", M03=14, B03=14, B26="YES", B27="YES",
            B28="I know the period but not when", B01=None,
        )
        replies = {
            qid: next(label for label, value in chip_options_for(qid) if value == item["value"])
            for qid, item in fixture.items()
        }
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Button replies should normalize locally"))
        with TemporaryDirectory() as directory:
            store = Path(directory) / "notes.json"
            with patch("karma.notes.STORE", store), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
                while qid := session.next_question_id():
                    session.current_qid = qid
                    session.record_question_shown(qid)
                    wording = _fixed_assistant_reply(session)
                    if qid == "B03":
                        self.assertIn("same period you just identified", wording)
                    session.turns.append(Turn(role="assistant", text=wording, qid=qid))
                    session.turns.append(Turn(role="user", text=replies[qid], qid=qid))
                    result = await _normalize_current_only(client, session, replies[qid])
                    self.assertEqual(result["normalized"], fixture[qid]["value"])
                    if qid == "B27":
                        refresh_and_save(session, require_persistence=True)
                        session = session_from_record(json.loads(store.read_text())["by_session"][session.id])
                        self.assertEqual(session.next_question_id(), "B28")
                session.complete = True
                session.finalize_diagnosis()
                refresh_and_save(session, require_persistence=True)
                persisted = json.loads(store.read_text())["by_session"][session.id]

        client.chat_json.assert_not_called()
        restored = session_from_record(persisted)
        self.assertEqual(restored.mood_route_version, LIFETIME_MANIA_ROUTE)
        db_row = _intake_row({"id": restored.id, "clinician_meta": persisted["clinician_meta"], "answers": persisted["answers"]})
        self.assertEqual(session_from_record(db_row).mood_route_version, LIFETIME_MANIA_ROUTE)
        start = restored.asked_order.index("D18")
        self.assertEqual(restored.asked_order[start + 1:start + 4], ["B26", "B27", "B28"])
        self.assertEqual(restored.asked_order[start + 4:start + 4 + len(BIPOLAR_ORDER)], list(BIPOLAR_ORDER))
        self.assertEqual(restored.asked_order.count("B03"), 1)
        self.assertEqual(progress_payload(restored)["coverage_pct"], 100.0)
        self.assertEqual(build_doctor_packet(restored)["provisional_diagnosis"]["primary"], "Bipolar I")
        with patch("karma.notes.write_cds_ai_rationale", new=AsyncMock()), patch("karma.notes.refresh_and_save"):
            record = await build_clinical_record(client, restored)
        self.assertEqual(record["mvp_cds"]["primary"], "Bipolar I")
        self.assertEqual(record["mvp_cds"]["mania_review"]["findings"][0]["question_id"], "B20")
        self.assertTrue(any(row["question_id"] == "B28" for row in record["interview_trail"]))
