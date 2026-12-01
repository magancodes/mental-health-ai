from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import httpx

from karma.app import app
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet
from karma.rapid_cycling import assess, qualified_episodes, confirmation_errors, window
from karma.specifier_config import make_config
from tests.test_mood_episode_fixes import mania_session


def session():
    s = mania_session()
    s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
    with patch("karma.chronic_duration.reference_date", return_value="2026-12-01"):
        s.store_normalized_answer("RC01", normalized="FOUR_OR_MORE", evidence="Four or more separate periods")
    return s


def episodes():
    return [{"episode_type": kind, "start_date": f"2026-{month:02}-01", "end_date": f"2026-{month:02}-20",
        "full_criteria_met": True, "criteria_met_within_window": True, "causal_exclusions_cleared": True}
        for month, kind in ((1, "depressed"), (3, "hypomanic"), (6, "depressed"), (9, "manic"))]


def context(s):
    return s.mood_assessment()["additional_specifiers"]["rapid_cycling"]


def reviewed(s, rows=None):
    c = context(s)
    s.causality_reviews["specifier_rapid_cycling"] = {"source": "clinician", "clinician_id": "doctor", "decision": "CONFIRM",
        "rationale": "Qualified each episode and reviewed separation and causal exclusions", "findings": {"episodes": rows or episodes()},
        "target_disorder": c["target_disorder"], "evidence_hash": c["evidence_hash"], "window_end": c["window_end"]}


class RapidCyclingTests(unittest.TestCase):
    def test_reported_count_alone_never_establishes_rapid_cycling(self):
        s = session()
        self.assertIn("RC01", s.required_ids())
        self.assertIn("E06", s.required_ids())
        self.assertIsNone(context(s)["established"])
        self.assertIsNone(context(s)["qualified_count"])
        self.assertNotIn("with rapid cycling", s.mood_assessment()["diagnosis_label"])

    def test_four_qualified_episodes_attach_without_changing_primary_and_survive_views(self):
        s = session()
        before = s.mood_assessment()["primary"]
        reviewed(s)
        report = s.mood_assessment()
        self.assertEqual(report["primary"], before)
        self.assertEqual(context(s)["qualified_count"], 4)
        self.assertTrue(context(s)["established"])
        self.assertIn("with rapid cycling", report["diagnosis_label"])
        restored = session_from_record(_record(s))
        for view in (restored.mood_assessment(), cds_from_session(restored), build_doctor_packet(restored)):
            self.assertTrue(view["additional_specifiers"]["rapid_cycling"]["established"])
            self.assertEqual(view["primary"], before)

    def test_qualification_exclusions_duration_and_window_are_enforced(self):
        s = session()
        c = context(s)
        for mutation in ({"full_criteria_met": False}, {"causal_exclusions_cleared": False},
                         {"criteria_met_within_window": False}, {"start_date": "2025-01-01", "end_date": "2025-01-20"},
                         {"start_date": "2026-01-01", "end_date": "2026-01-02"}):
            rows = episodes(); rows[0].update(mutation)
            self.assertTrue(confirmation_errors({"episodes": rows}, c), mutation)
        self.assertTrue(confirmation_errors({"episodes": episodes()[:3]}, c))
        rows = episodes(); rows[1].update(start_date="2026-01-10")
        self.assertTrue(confirmation_errors({"episodes": rows}, c))

    def test_mania_and_hypomania_are_same_pole_and_require_two_calendar_months_remission(self):
        rows = episodes()[:2]
        rows[0].update(episode_type="manic", end_date="2026-01-07")
        rows[1].update(start_date="2026-03-09", end_date="2026-03-20", remission_start="2026-01-08",
            remission_end="2026-03-08", remission_between_confirmed=True)
        start, end = window(session().answers)
        self.assertFalse(qualified_episodes({"episodes": rows}, start, end)[1])
        rows[1]["remission_end"] = "2026-03-07"
        self.assertTrue(qualified_episodes({"episodes": rows}, start, end)[1])

    def test_bipolar_ii_cannot_be_attached_a_manic_episode_count(self):
        c = {**context(session()), "target_disorder": "Bipolar II"}
        self.assertTrue(confirmation_errors({"episodes": episodes()}, c))
        rows = episodes(); rows[-1]["episode_type"] = "hypomanic"
        self.assertFalse(confirmation_errors({"episodes": rows}, c))

    def test_negative_determination_cannot_contradict_four_qualified_episodes(self):
        s = session(); reviewed(s)
        s.causality_reviews["specifier_rapid_cycling"]["decision"] = "NOT_SUPPORTED"
        self.assertEqual(context(s)["status"], "requires_clinician_review")
        self.assertIsNone(context(s)["established"])

    def test_saved_reference_window_leap_day_staleness_and_disabled_policy(self):
        s = session(); reviewed(s)
        s.store_normalized_answer("E06", normalized="Corrected episode history")
        self.assertFalse(context(s)["review"]["valid"])
        before = s.mood_assessment()["primary"]
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE, {"rapid_cycling": False})
        self.assertNotIn("RC01", s.required_ids())
        self.assertEqual(context(s)["status"], "deferred")
        self.assertEqual(s.mood_assessment()["primary"], before)
        self.assertIn("specifier_rapid_cycling", s.causality_reviews)
        self.assertEqual(window({"RC01": {"assessment_reference_date": "2024-02-29"}}), (date(2023, 2, 28), date(2024, 2, 29)))


class RapidCyclingApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_clinician_confirmation_validation_audit_and_failed_persistence(self):
        s = session()
        doctor = SimpleNamespace(id="doctor", role="clinician", name="Doctor")
        c = context(s)
        payload = {"specifier": "rapid_cycling", "decision": "CONFIRM", "rationale": "Reviewed qualifying episodes and separation",
            "target_disorder": c["target_disorder"], "evidence_hash": c["evidence_hash"], "findings": {"episodes": episodes()}}
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=doctor), patch("karma.app._load_session", return_value=s), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True), patch("karma.notes.STORE", Path(directory) / "notes.json"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                url = f"/api/clinician/session/{s.id}/specifier-review"
                invalid = await client.post(url, json={**payload, "findings": {"episodes": episodes()[:3]}})
                self.assertEqual(invalid.status_code, 400, invalid.text)
                stale = await client.post(url, json={**payload, "evidence_hash": "old"})
                self.assertEqual(stale.status_code, 409)
                original = deepcopy(s.causality_reviews)
                with patch("karma.notes.refresh_and_save", side_effect=RuntimeError("offline")):
                    failure = await client.post(url, json=payload)
                self.assertEqual(failure.status_code, 503)
                self.assertEqual(s.causality_reviews, original)
                response = await client.post(url, json=payload)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertTrue(response.json()["assessment"]["additional_specifiers"]["rapid_cycling"]["established"])
                self.assertEqual(len(s.causality_reviews["_specifier_review_history"]), 1)

    async def test_live_patient_count_and_timeline_remain_screening_evidence(self):
        from tests import test_live_pathway_api as live
        result = await live.LivePathwayApiTests().run_interview(
            live.interview_values(RC01="FOUR_OR_MORE", E06="Four changes during the past year, dates unclear"),
            "Bipolar II", resume_on_question="RC01")
        self.assertTrue(result["resumed"])
        finding = result["report"]["additional_specifiers"]["rapid_cycling"]
        self.assertIsNone(finding["established"])
        self.assertEqual(finding["status"], "requires_clinician_review")
