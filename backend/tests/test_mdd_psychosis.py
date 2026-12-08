from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from karma.app import app, RECORD_CACHE
from karma.causality import evidence_hash
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, MVP_QUESTIONS
from karma.notes import _patient_provisional, _record, session_from_record
from karma.packet import build_doctor_packet
from karma.psychosis import congruence_context_hash
from tests.test_episode_causality_psychosis import psychosis_review
from tests.test_mdd_course import mdd_session


def psychotic_mdd(**values):
    s = mdd_session(E04="NO", P01="PRESENT", P02="YES", P03="NO", P06="PRESENT", **values)
    s.assigned_to = "clinician1"
    return s


def record_congruence(s, finding="MOOD_CONGRUENT"):
    review = {"source": "clinician", "clinician_id": "clinician1", "question_id": "P04",
        "episode_scope": "assessed_depression", "finding": finding, "rationale": "Reviewed content of depressive-episode experiences",
        "evidence_hash": evidence_hash(s.answers), "context_hash": congruence_context_hash(s.answers, s.causality_reviews.get("psychosis"))}
    s.causality_reviews["psychosis_congruence"] = review
    return review


class MddPsychosisTests(unittest.TestCase):
    def test_reported_depressive_psychosis_requires_clinician_assessment(self):
        s = psychotic_mdd()
        r = s.mood_assessment()
        self.assertEqual(r["primary"], "MDD")
        self.assertEqual(r["psychotic_features"]["status"], "requires_clinician_assessment")
        self.assertNotIn("with psychotic features", r["diagnosis_label"])
        self.assertTrue(any("PSYCHOSIS_COMPETING_EXPLANATION" in text for text in r["missing_information"]))

    def test_reviewed_depression_supports_features_with_unknown_congruence(self):
        s = psychotic_mdd()
        psychosis_review(s)
        r = s.mood_assessment()
        self.assertEqual(r["psychotic_features"]["status"], "supported")
        self.assertIn("with psychotic features", r["diagnosis_label"])
        self.assertEqual(r["psychotic_features"]["mood_congruence"]["finding"], "UNCLEAR")
        self.assertIn("unusual experiences", _patient_provisional(s)["impression_sentence"])

    def test_congruence_is_clinician_scoped_and_attached_to_specifier(self):
        for finding, expected in (("MOOD_CONGRUENT", "with mood-congruent psychotic features"),
                                  ("MOOD_INCONGRUENT", "with mood-incongruent psychotic features"),
                                  ("UNCLEAR", "with psychotic features")):
            with self.subTest(finding=finding):
                s = psychotic_mdd()
                psychosis_review(s)
                record_congruence(s, finding)
                r = s.mood_assessment()
                self.assertIn(expected, r["diagnosis_label"])
                self.assertEqual(r["psychotic_features"]["mood_congruence"]["finding"], finding)
                self.assertNotIn("mood-congruent", _patient_provisional(s)["impression_sentence"])
                self.assertNotIn("mood-incongruent", _patient_provisional(s)["impression_sentence"])
        self.assertNotIn("P04", MVP_QUESTIONS)

    def test_lifetime_or_activation_only_evidence_does_not_establish_depressive_features(self):
        s = mdd_session(P01="PRESENT", P02="YES", P03="NO", P06="ABSENT", E04="NO")
        r = s.mood_assessment()
        self.assertFalse(r["psychotic_features"]["psychotic_features"])
        self.assertNotIn("psychotic features", r["diagnosis_label"])
        s.store_normalized_answer("P06", normalized="UNCERTAIN")
        self.assertIsNone(s.mood_assessment()["psychotic_features"]["psychotic_features"])

    def test_better_explanation_holds_mdd_after_complete_interview(self):
        s = psychotic_mdd()
        psychosis_review(s, "BETTER_EXPLANATION")
        self.assertTrue(s.mvp_complete())
        r = s.finalize_diagnosis()
        self.assertEqual(r["primary"], "Psychosis review")
        self.assertEqual(r["assessment_status"], "PSYCHOSIS_REVIEW_REQUIRED")
        self.assertEqual(r["psychotic_features"]["status"], "held_for_competing_explanation_review")
        self.assertTrue(any(route["module"] == "Psychosis" for route in r["module_routes"]))
        self.assertNotIn("required (P04)", " ".join(r["missing_information"]))
        self.assertNotIn("major depressive disorder", _patient_provisional(s)["impression_sentence"])

    def test_stale_review_and_unresolved_review_do_not_silently_restore_mdd(self):
        s = psychotic_mdd()
        psychosis_review(s, "BETTER_EXPLANATION")
        s.store_normalized_answer("P06", normalized="PRESENT", raw="Additional clinical evidence")
        self.assertEqual(s.mood_assessment()["primary"], "Psychosis review")
        psychosis_review(s, "UNRESOLVED")
        self.assertEqual(s.mood_assessment()["primary"], "Psychosis review")
        psychosis_review(s)
        self.assertEqual(s.mood_assessment()["primary"], "MDD")

    def test_clinician_timing_corrections_preserve_patient_evidence(self):
        s = psychotic_mdd()
        original = deepcopy(s.answers)
        psychosis_review(s, timing={"P06": "ABSENT"})
        r = s.mood_assessment()
        self.assertEqual(s.answers, original)
        self.assertEqual(r["psychotic_features"]["during_depression_state"], "ABSENT")
        self.assertFalse(r["psychotic_features"]["psychotic_features"])

    def test_congruence_stales_with_answer_or_effective_review_changes(self):
        s = psychotic_mdd()
        psychosis_review(s)
        record_congruence(s)
        s.causality_reviews["psychosis"]["rationale"] = "Updated clinical review"
        c = s.mood_assessment()["psychotic_features"]["mood_congruence"]
        self.assertEqual(c["status"], "stale")
        self.assertEqual(c["finding"], "UNCLEAR")

    def test_packet_cds_and_reload_keep_specifier(self):
        s = psychotic_mdd()
        psychosis_review(s)
        record_congruence(s)
        restored = session_from_record(_record(s))
        expected = restored.mood_assessment()["psychotic_features"]
        self.assertEqual(expected["status"], "supported")
        self.assertEqual(cds_from_session(restored)["psychotic_features"], expected)
        self.assertEqual(build_doctor_packet(restored)["psychotic_features"], expected)


class MoodCongruenceApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_primary_route_defers_p04_but_keeps_psychosis_timing(self):
        s = psychotic_mdd()
        s.mood_route_version = CURRENT_MOOD_ROUTE
        psychosis_review(s)
        report = s.mood_assessment()
        self.assertEqual(report["primary"], "MDD")
        self.assertEqual(report["psychosis_timing"]["during_depression_state"], "PRESENT")
        self.assertIsNone(report["psychotic_features"])
        self.assertNotIn("mood_congruence", report["psychosis_timing"])
        self.assertFalse(any("P04" in text for text in report["missing_information"]))
        user = SimpleNamespace(id="clinician1", role="clinician", name="Doctor")
        with patch("karma.app.require_staff", return_value=user), patch("karma.app._load_session", return_value=s):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post(f"/api/clinician/session/{s.id}/psychosis-congruence",
                                             json={"finding": "MOOD_CONGRUENT", "rationale": "Reviewed"})
        self.assertEqual(response.status_code, 409)
        self.assertIn("deferred", response.json()["detail"])

    async def test_review_and_p04_have_separate_identifiers_and_preserve_history(self):
        s = psychotic_mdd()
        original = deepcopy(s.answers)
        user = SimpleNamespace(id="clinician1", role="clinician", name="Doctor")
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=user), patch("karma.app._load_session", return_value=s), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True), patch("karma.notes.STORE", Path(directory) / "notes.json"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                review_url = f"/api/clinician/session/{s.id}/psychosis-review"
                payload = {"decision": "NO_BETTER_EXPLANATION", "rationale": "Reviewed timeline", "evidence_hash": evidence_hash(s.answers)}
                response = await client.post(review_url, json=payload)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["review"]["review_id"], "PSYCHOSIS_COMPETING_EXPLANATION")
                url = f"/api/clinician/session/{s.id}/psychosis-congruence"
                for finding in ("MOOD_CONGRUENT", "MOOD_INCONGRUENT"):
                    context = s.mood_assessment()["psychosis_timing"]["mood_congruence"]
                    p04 = {"finding": finding, "rationale": "Reviewed psychotic content", "evidence_hash": context["evidence_hash"], "context_hash": context["context_hash"]}
                    response = await client.post(url, json=p04)
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertEqual(response.json()["review"]["question_id"], "P04")
                restored = session_from_record(json.loads((Path(directory) / "notes.json").read_text())["by_session"][s.id])
                self.assertEqual(len(restored.causality_reviews["_psychosis_congruence_history"]), 2)
                history = restored.causality_reviews["_psychosis_congruence_history"]
                self.assertIn("mood-congruent", history[0]["assessment_after"]["diagnosis_label"])
                self.assertNotIn("mood-incongruent", history[0]["assessment_after"]["diagnosis_label"])
                self.assertIn("mood-incongruent", history[1]["assessment_after"]["diagnosis_label"])
                self.assertEqual(s.answers, original)
                self.assertEqual(evidence_hash(restored.answers), evidence_hash(original))
                self.assertIn("mood-incongruent", restored.mood_assessment()["diagnosis_label"])
                self.assertEqual((await client.post(url, json={**p04, "context_hash": "old"})).status_code, 409)
                self.assertEqual((await client.post(url, json={**p04, "finding": "invented"})).status_code, 400)
                self.assertEqual((await client.post(url, json={**p04, "rationale": ""})).status_code, 400)
                better = await client.post(review_url, json={**payload, "decision": "BETTER_EXPLANATION"})
                self.assertEqual(better.status_code, 200, better.text)
                self.assertEqual(better.json()["assessment"]["primary"], "Psychosis review")
                audit = s.causality_reviews["_psychosis_history"][-1]
                self.assertEqual(audit["assessment_before"]["primary"], "MDD")
                self.assertEqual(audit["assessment_after"]["primary"], "Psychosis review")
                user.role = "nurse"
                self.assertEqual((await client.post(url, json=p04)).status_code, 403)
                user.role, user.id = "clinician", "other-clinician"
                self.assertEqual((await client.post(url, json=p04)).status_code, 403)
        RECORD_CACHE.pop(s.id, None)

    async def test_failed_congruence_save_does_not_modify_session(self):
        s = psychotic_mdd()
        psychosis_review(s)
        original = deepcopy(s.causality_reviews)
        c = s.mood_assessment()["psychosis_timing"]["mood_congruence"]
        with patch("karma.app.require_staff", return_value=SimpleNamespace(id="clinician1", role="clinician", name="Doctor")), patch("karma.app._load_session", return_value=s), patch("karma.notes.refresh_and_save", side_effect=RuntimeError("save failed")):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post(f"/api/clinician/session/{s.id}/psychosis-congruence", json={
                    "finding": "MOOD_CONGRUENT", "rationale": "Reviewed", "evidence_hash": c["evidence_hash"], "context_hash": c["context_hash"]})
                self.assertEqual(response.status_code, 503)
        self.assertEqual(s.causality_reviews, original)

    async def test_p04_cannot_be_entered_as_timing_or_without_depressive_psychosis(self):
        s = psychotic_mdd()
        user = SimpleNamespace(id="clinician1", role="clinician", name="Doctor")
        with patch("karma.app.require_staff", return_value=user), patch("karma.app._load_session", return_value=s):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post(f"/api/clinician/session/{s.id}/psychosis-review", json={
                    "decision": "NO_BETTER_EXPLANATION", "rationale": "Reviewed", "timing_findings": {"P04": "MOOD_CONGRUENT"},
                    "evidence_hash": evidence_hash(s.answers)})
                self.assertEqual(response.status_code, 400)
                s.store_normalized_answer("P06", normalized="ABSENT")
                response = await client.post(f"/api/clinician/session/{s.id}/psychosis-congruence", json={
                    "finding": "MOOD_CONGRUENT", "rationale": "Reviewed", "evidence_hash": evidence_hash(s.answers), "context_hash": "old"})
                self.assertEqual(response.status_code, 409)
