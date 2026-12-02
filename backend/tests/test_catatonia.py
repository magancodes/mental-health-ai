from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import httpx

from karma.app import app
from karma.catatonia import SIGNS, PROCEDURE, confirmation_errors
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, get_question_spec
from karma.normalizer import parse_normalize_payload
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet
from karma.specifier_config import make_config
from tests.test_mdd_course import mdd_session
from tests.test_mood_episode_fixes import mania_session


def session():
    s = mdd_session(E04="NO")
    s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
    s.assigned_to = "doctor"
    for qid, value in (("CAT01", "CURRENT"), ("CAT02", "ABSENT"), ("CAT03", "ABSENT"), ("CAT04", "MOOD_LINKED")):
        s.store_normalized_answer(qid, normalized=value, evidence="Yes, happening now" if value == "CURRENT" else value)
    return s


def findings():
    return {**dict.fromkeys(PROCEDURE, True), "stupor": True, "mutism": True, "posturing": True}


def reviewed(s):
    context = s.mood_assessment()["additional_specifiers"]["catatonia"]
    s.causality_reviews["specifier_catatonia"] = {"source": "clinician", "clinician_id": "doctor", "decision": "CONFIRM",
        "rationale": "Dedicated examination, episode course, alternative causes and care needs reviewed",
        "target_disorder": "MDD", "episode_scope": "assessed_depression", "evidence_hash": context["evidence_hash"], "findings": findings()}


class CatatoniaTests(unittest.TestCase):
    def test_all_clinical_sign_combinations_require_at_least_three_and_the_procedure(self):
        for bits in product((True, False), repeat=12):
            data = {**dict.fromkeys(PROCEDURE, True), **dict(zip(SIGNS, bits))}
            self.assertEqual(not confirmation_errors(data, {}), sum(bits) >= 3)
        for key in PROCEDURE:
            self.assertTrue(confirmation_errors({**findings(), key: False}, {}))

    def test_screen_concern_is_not_a_catatonia_diagnosis_or_clinical_sign_count(self):
        s = session()
        for qid in ("CAT01", "CAT02", "CAT03"):
            s.store_normalized_answer(qid, normalized="CURRENT")
        assessment = s.mood_assessment()["additional_specifiers"]["catatonia"]
        self.assertIsNone(assessment["established"])
        self.assertIsNone(assessment["clinical_sign_count"])
        self.assertEqual(assessment["suggested_findings"], {})

    def test_clinician_assessment_attaches_without_changing_primary_and_survives_views(self):
        s = session(); before = s.mood_assessment()
        reviewed(s)
        after = s.mood_assessment()
        self.assertEqual(after["primary"], before["primary"])
        self.assertEqual(after["criteria"], before["criteria"])
        self.assertIn("with catatonia", after["diagnosis_label"])
        restored = session_from_record(_record(s))
        for view in (restored.mood_assessment(), cds_from_session(restored), build_doctor_packet(restored)):
            self.assertTrue(view["additional_specifiers"]["catatonia"]["established"])
            self.assertEqual(view["additional_specifiers"]["catatonia"]["clinical_sign_count"], 3)

    def test_current_concerns_and_existing_safety_override_remain_when_specifier_disabled(self):
        s = session(); reviewed(s)
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE, {"catatonia": False})
        self.assertNotIn("CAT01", s.required_ids())
        self.assertEqual(s.mood_assessment()["additional_specifiers"]["catatonia"]["status"], "deferred")
        self.assertTrue(s.mood_assessment()["clinical_review_flags"])
        s.safety_disposition = "urgent_stop"
        packet = build_doctor_packet(s)
        self.assertEqual(packet["primary"], "Safety urgent")
        self.assertTrue(packet["clinical_review_flags"])
        self.assertIn("specifier_catatonia", s.causality_reviews)

    def test_historical_screen_and_model_time_guess_do_not_become_current_concerns(self):
        s = session(); s.store_normalized_answer("CAT01", normalized="HISTORICAL")
        self.assertFalse(s.mood_assessment().get("clinical_review_flags"))
        self.assertTrue(s.mood_assessment()["additional_specifiers"]["catatonia"]["screen_concern"])
        quote = "Last year I barely moved during that episode."
        parsed = parse_normalize_payload(get_question_spec("CAT01"), {"normalized": "CURRENT", "evidence": quote}, quote)
        self.assertEqual(parsed["normalized"], "UNCERTAIN")

    def test_bipolar_attachment_stays_deferred_and_changed_evidence_invalidates_review(self):
        bipolar = mania_session(); bipolar.assessment_config = make_config(CURRENT_MOOD_ROUTE)
        self.assertNotIn("CAT01", bipolar.required_ids())
        self.assertFalse(bipolar.mood_assessment()["additional_specifiers"]["catatonia"]["applicable"])
        s = session(); reviewed(s)
        s.store_normalized_answer("CAT04", normalized="DIFFERENT_COURSE")
        self.assertFalse(s.mood_assessment()["additional_specifiers"]["catatonia"]["review"]["valid"])

    def test_recorded_catatonia_excludes_atypical_features_even_if_catatonia_display_is_disabled(self):
        from tests.test_atypical_features import reviewed as review_atypical
        s = session(); review_atypical(s); reviewed(s)
        primary = s.mood_assessment()["primary"]
        self.assertIsNone(s.mood_assessment()["additional_specifiers"]["atypical_features"]["established"])
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE, {"catatonia": False})
        self.assertIsNone(s.mood_assessment()["additional_specifiers"]["atypical_features"]["established"])
        self.assertEqual(s.mood_assessment()["primary"], primary)


class CatatoniaApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_dedicated_assessment_requires_exam_and_qualification(self):
        s = session()
        c = s.mood_assessment()["additional_specifiers"]["catatonia"]
        payload = {"specifier": "catatonia", "decision": "CONFIRM", "rationale": "Dedicated clinician examination completed",
            "target_disorder": "MDD", "evidence_hash": c["evidence_hash"], "findings": findings()}
        doctor = SimpleNamespace(id="doctor", role="clinician", name="Doctor")
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=doctor), patch("karma.app._load_session", return_value=s), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True), patch("karma.notes.STORE", Path(directory) / "notes.json"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                url = f"/api/clinician/session/{s.id}/specifier-review"
                for change in ({"stupor": False}, {"most_of_episode": False}, {"dedicated_assessment_completed": False}, {"medical_and_delirium_review": False}):
                    response = await client.post(url, json={**payload, "findings": {**findings(), **change}})
                    self.assertEqual(response.status_code, 400, response.text)
                negative = await client.post(url, json={**payload, "decision": "NOT_SUPPORTED", "findings": {}})
                self.assertEqual(negative.status_code, 400)
                response = await client.post(url, json=payload)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["assessment"]["primary"], "MDD")

    async def test_patient_current_and_historical_choices_through_live_path_and_resume(self):
        from tests import test_live_pathway_api as live
        result = await live.LivePathwayApiTests().run_interview(live.interview_values(B01="NO", B26="NO", CAT01="CURRENT", CAT02="HISTORICAL", CAT03="ABSENT", CAT04="MOOD_LINKED"),
            "MDD", resume_on_question="CAT01")
        self.assertTrue(result["resumed"])
        self.assertTrue(result["report"]["clinical_review_flags"])
        self.assertIsNone(result["report"]["additional_specifiers"]["catatonia"]["established"])
