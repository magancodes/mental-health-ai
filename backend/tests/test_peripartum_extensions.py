from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import httpx

from karma.app import app
from karma.causality import evidence_hash
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, patient_facing_text
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet
from karma.peripartum_onset import CRITERIA, RULESET, confirmation_errors, patient_onset_hint, timing_valid
from karma.specifier_config import make_config
from tests.test_mdd_course import mdd_session
from tests.test_episode_causality_psychosis import assessed_session
from tests.test_mood_episode_fixes import mania_session


def session(disorder="MDD", hypomanic=False):
    s = (mdd_session(E04="NO") if disorder == "MDD" else mania_session(B23="CURRENT") if disorder == "Bipolar I"
        else assessed_session(D21="PAST" if hypomanic else "CURRENT", B23="CURRENT" if hypomanic else "PAST", MX02_DEP="YES"))
    s.mood_route_version = CURRENT_MOOD_ROUTE
    s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
    s.assigned_to = "doctor"
    for qid, value in (("PP01", "YES"), ("PP02", "POSTPARTUM"), ("PP03", "3 weeks")):
        s.store_normalized_answer(qid, normalized=value, raw=value, evidence=value)
    return s


def context(s):
    return s.mood_assessment()["context_specifiers"]["peripartum_onset"]


def findings():
    return {**dict.fromkeys(CRITERIA, True), "onset_phase": "POSTPARTUM", "onset_interval": 3, "onset_unit": "WEEKS"}


def reviewed(s):
    c = context(s)
    s.causality_reviews.setdefault("mdd_context_specifiers", {})["peripartum_onset"] = {"source": "clinician", "clinician_id": "doctor",
        "specifier": "peripartum_onset", "decision": "CONFIRM", "rationale": "Verified episode identity, first onset, birth relationship and other explanations",
        "episode_scope": c["episode_scope"], "episode_type": c["episode_type"], "target_disorder": c["target_disorder"],
        "ruleset": RULESET, "evidence_hash": c["evidence_hash"], "findings": findings(),
        "onset_phase": "POSTPARTUM", "onset_interval": 3, "onset_unit": "WEEKS", "onset_timing": "3 weeks after delivery"}


class PeripartumExtensionTests(unittest.TestCase):
    def test_exact_postpartum_boundary_and_pregnancy_units(self):
        for amount, unit, expected in ((0, "DAYS", True), (28, "DAYS", True), (29, "DAYS", False),
                                       (4, "WEEKS", True), (4.1, "WEEKS", False), (1, "MONTHS", False),
                                       (True, "WEEKS", False), (-1, "DAYS", False), (float("inf"), "DAYS", False)):
            self.assertEqual(timing_valid("POSTPARTUM", amount, unit), expected)
        self.assertTrue(timing_valid("PREGNANCY", 2, "TRIMESTER"))
        self.assertFalse(timing_valid("PREGNANCY", 4, "TRIMESTER"))
        self.assertFalse(timing_valid("POSTPARTUM", 2, {}))

    def test_all_requested_disorders_and_both_bipolar_ii_episode_types_preserve_primary(self):
        for disorder, hypo, kind in (("MDD", False, "depressed"), ("Bipolar I", False, "manic"),
                                     ("Bipolar II", False, "depressed"), ("Bipolar II", True, "hypomanic")):
            s = session(disorder, hypo); before = s.mood_assessment()
            self.assertIsNone(context(s)["established"])
            reviewed(s)
            r = s.mood_assessment()
            self.assertEqual(r["primary"], before["primary"])
            self.assertEqual(r["criteria"], before["criteria"])
            self.assertEqual(context(s)["episode_type"], kind)
            self.assertTrue(context(s)["established"])
            self.assertIn("with peripartum onset", r["diagnosis_label"])

    def test_first_onset_episode_identity_timing_and_core_exclusions_are_required(self):
        c = context(session())
        for key in CRITERIA:
            self.assertTrue(confirmation_errors({**findings(), key: False}, c))
        self.assertTrue(confirmation_errors(findings(), {**c, "core_exclusions_cleared": False}))
        self.assertTrue(confirmation_errors(findings(), {**c, "episode_type": "not_yet_determined"}))

    def test_patient_timing_reuses_exact_information_without_guessing_months(self):
        s = session(); original = deepcopy(s.answers)
        self.assertEqual(patient_onset_hint(s.answers), {"onset_phase": "POSTPARTUM", "onset_interval": 3.0, "onset_unit": "WEEKS"})
        self.assertEqual(s.answers, original)
        s.store_normalized_answer("PP03", normalized="one month")
        self.assertNotIn("onset_interval", patient_onset_hint(s.answers))
        s.store_normalized_answer("PP03", normalized="about three weeks")
        self.assertNotIn("onset_interval", patient_onset_hint(s.answers))
        s.store_normalized_answer("PP02", normalized="PREGNANCY")
        s.store_normalized_answer("PP03", normalized="second trimester")
        self.assertEqual(patient_onset_hint(s.answers)["onset_unit"], "TRIMESTER")

    def test_unknown_recency_does_not_frame_unipolar_questions_as_activation(self):
        s = session(); s.store_normalized_answer("D21", normalized="UNSURE")
        question = patient_facing_text("PP01", answers=s.answers, mood_route_version=CURRENT_MOOD_ROUTE, assessment_config=s.assessment_config)
        self.assertIn("low-mood episode", question)

    def test_views_resume_disable_and_evidence_correction(self):
        s = session(); reviewed(s)
        restored = session_from_record(_record(s))
        for view in (restored.mood_assessment(), cds_from_session(restored), build_doctor_packet(restored)):
            self.assertTrue(view["context_specifiers"]["peripartum_onset"]["established"])
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE, {"peripartum_onset": False})
        self.assertNotIn("PP01", s.required_ids())
        self.assertEqual(context(s)["status"], "deferred")
        self.assertEqual(s.mood_assessment()["primary"], "MDD")
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
        s.store_normalized_answer("PP03", normalized="five weeks")
        self.assertFalse(context(s)["review"]["valid"])

    def test_historical_onset_can_describe_the_most_recent_episode_during_remission(self):
        s = mania_session(REM01="MOSTLY_USUAL", REM02="3 months")
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
        for qid, value in (("PP01", "YES"), ("PP02", "POSTPARTUM"), ("PP03", "3 weeks")):
            s.store_normalized_answer(qid, normalized=value)
        reviewed(s)
        from tests.test_remission_extensions import review as review_remission
        review_remission(s, "Bipolar I")
        r = s.mood_assessment()
        self.assertEqual(context(s)["temporal_status"], "historical")
        self.assertIn("full remission", r["diagnosis_label"])
        self.assertIn("with peripartum onset", r["diagnosis_label"])


class PeripartumExtensionApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_extended_clinician_action_checks_window_and_preserves_scope(self):
        s = session("Bipolar II", True)
        c = context(s)
        payload = {"specifier": "peripartum_onset", "decision": "CONFIRM", "rationale": "Verified onset of the selected hypomanic episode",
            "target_disorder": "Bipolar II", "evidence_hash": c["evidence_hash"], "findings": findings(),
            "onset_phase": "POSTPARTUM", "onset_interval": 3, "onset_unit": "WEEKS"}
        doctor = SimpleNamespace(id="doctor", role="clinician", name="Doctor")
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=doctor), patch("karma.app._load_session", return_value=s), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True), patch("karma.notes.STORE", Path(directory) / "notes.json"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                url = f"/api/clinician/session/{s.id}/context-specifier-review"
                for change in ({"onset_interval": 29, "onset_unit": "DAYS"}, {"onset_interval": 1, "onset_unit": "MONTHS"},
                               {"findings": {**findings(), "onset_not_only_worsening": False}}):
                    response = await client.post(url, json={**payload, **change})
                    self.assertEqual(response.status_code, 400, response.text)
                response = await client.post(url, json=payload)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["review"]["episode_scope"], "assessed_activation")
                self.assertEqual(response.json()["assessment"]["primary"], "Bipolar II")

    async def test_bipolar_onset_questions_resume_and_remain_a_screen(self):
        from tests import test_live_pathway_api as live
        result = await live.LivePathwayApiTests().run_interview(live.interview_values(PP01="YES", PP02="POSTPARTUM", PP03="3 weeks"),
            "Bipolar II", resume_on_question="PP02")
        self.assertTrue(result["resumed"])
        self.assertIsNone(result["report"]["context_specifiers"]["peripartum_onset"]["established"])
