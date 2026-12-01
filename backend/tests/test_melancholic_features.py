from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import httpx

from karma.app import app
from karma.clinical import cds_from_session
from karma.melancholic_features import FEATURES, confirmation_errors
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet
from karma.specifier_config import make_config
from tests.test_mdd_course import mdd_session
from tests.test_anxious_distress_pdd import pdd_anxiety_session
from tests.test_mood_episode_fixes import mania_session


def session():
    s = mdd_session(E04="NO")
    s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
    s.assigned_to = "doctor"
    for qid, value in (("MEL01", "YES"), ("MEL02", "NO"), ("MEL03", "YES")):
        s.store_normalized_answer(qid, normalized=value)
    return s


def findings():
    return {"most_severe_phase": True, "non_reactivity": True, "near_total_anhedonia": False,
        "morning_worse": True, "early_waking_two_hours": True, "marked_psychomotor": True}


def reviewed(s, data=None):
    c = s.mood_assessment()["additional_specifiers"]["melancholic_features"]
    s.causality_reviews["specifier_melancholic_features"] = {"source": "clinician", "clinician_id": "doctor",
        "decision": "CONFIRM", "rationale": "Verified the most severe episode phase and each specific criterion",
        "target_disorder": c["target_disorder"], "episode_scope": "assessed_depression", "evidence_hash": c["evidence_hash"],
        "findings": data or findings()}


class MelancholicTests(unittest.TestCase):
    def test_all_gate_feature_and_phase_combinations(self):
        for gate1, gate2, phase in product((True, False), repeat=3):
            for bits in product((True, False), repeat=6):
                data = {**dict(zip(FEATURES, bits)), "non_reactivity": gate1, "near_total_anhedonia": gate2, "most_severe_phase": phase}
                self.assertEqual(not confirmation_errors(data, {}), phase and (gate1 or gate2) and sum(bits) >= 3)

    def test_patient_answers_and_broad_core_details_cannot_establish_specific_criteria(self):
        s = session()
        r = s.mood_assessment()
        assessment = r["additional_specifiers"]["melancholic_features"]
        self.assertIsNone(assessment["established"])
        self.assertNotIn("excessive_guilt", assessment["suggested_findings"])
        self.assertNotIn("early_waking_two_hours", assessment["suggested_findings"])
        self.assertNotIn("MEL04", s.required_ids())

    def test_review_extends_all_views_without_changing_primary_or_core_criteria(self):
        s = session(); before = s.mood_assessment()
        reviewed(s)
        r = s.mood_assessment()
        self.assertEqual(r["primary"], before["primary"])
        self.assertEqual(r["criteria"], before["criteria"])
        self.assertIn("with melancholic features", r["diagnosis_label"])
        restored = session_from_record(_record(s))
        for view in (restored.mood_assessment(), cds_from_session(restored), build_doctor_packet(restored)):
            self.assertTrue(view["additional_specifiers"]["melancholic_features"]["established"])
            row = next(a for a in view["specifiers"]["assessments"] if a["id"] == "melancholic_features")
            self.assertEqual(row["status"], "supported")

    def test_pdd_attachment_reuses_existing_course_and_stays_unconfirmed(self):
        s = pdd_anxiety_session(True)
        reviewed(s)
        row = s.mood_assessment()["pdd_assessment"]["specifiers"]["melancholic_features"]
        self.assertEqual(row["status"], "supported")
        self.assertEqual(row["chronic_period_relation"]["source_question_id"], "PDD04")
        self.assertFalse(row["standard_pdd_specifier"])
        self.assertFalse(row["diagnosis_confirmed"])
        pure = pdd_anxiety_session(False).mood_assessment()["pdd_assessment"]["specifiers"]["melancholic_features"]
        self.assertEqual(pure["status"], "relevant_episode_not_identified")

    def test_disabled_and_bipolar_scope_do_not_change_primary_or_erase_reviews(self):
        s = session(); reviewed(s)
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE, {"melancholic_features": False})
        self.assertNotIn("MEL01", s.required_ids())
        self.assertEqual(s.mood_assessment()["primary"], "MDD")
        self.assertEqual(s.mood_assessment()["additional_specifiers"]["melancholic_features"]["status"], "deferred")
        self.assertIn("specifier_melancholic_features", s.causality_reviews)
        bipolar = mania_session(); bipolar.assessment_config = make_config(CURRENT_MOOD_ROUTE)
        self.assertNotIn("MEL01", bipolar.required_ids())
        self.assertFalse(bipolar.mood_assessment()["additional_specifiers"]["melancholic_features"]["applicable"])

    def test_changed_evidence_invalidates_the_review(self):
        s = session(); reviewed(s)
        s.store_normalized_answer("MEL03", normalized="NO")
        self.assertFalse(s.mood_assessment()["additional_specifiers"]["melancholic_features"]["review"]["valid"])


class MelancholicApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_clinician_evaluator_rejects_missing_gate_phase_or_threshold(self):
        s = session()
        c = s.mood_assessment()["additional_specifiers"]["melancholic_features"]
        payload = {"specifier": "melancholic_features", "decision": "CONFIRM", "rationale": "Verified episode phase and specific criteria",
            "target_disorder": c["target_disorder"], "evidence_hash": c["evidence_hash"], "findings": findings()}
        doctor = SimpleNamespace(id="doctor", role="clinician", name="Doctor")
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=doctor), patch("karma.app._load_session", return_value=s), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True), patch("karma.notes.STORE", Path(directory) / "notes.json"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                url = f"/api/clinician/session/{s.id}/specifier-review"
                for change in ({"most_severe_phase": False}, {"non_reactivity": False}, {"marked_psychomotor": False}):
                    response = await client.post(url, json={**payload, "findings": {**findings(), **change}})
                    self.assertEqual(response.status_code, 400, response.text)
                invalid_type = await client.post(url, json={**payload, "decision": "NOT_SUPPORTED", "findings": {"most_severe_phase": {"value": True}}})
                self.assertEqual(invalid_type.status_code, 400)
                response = await client.post(url, json=payload)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["assessment"]["primary"], "MDD")

    async def test_existing_mel_questions_through_live_path_and_resume(self):
        from tests import test_live_pathway_api as live
        result = await live.LivePathwayApiTests().run_interview(live.interview_values(B01="NO", B26="NO", MEL01="YES", MEL02="NO", MEL03="YES"),
            "MDD", resume_on_question="MEL01")
        self.assertTrue(result["resumed"])
        self.assertIsNone(result["report"]["additional_specifiers"]["melancholic_features"]["established"])
