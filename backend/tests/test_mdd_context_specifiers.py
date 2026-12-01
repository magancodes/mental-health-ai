from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from karma.app import app, RECORD_CACHE
from karma.causality import evidence_hash
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import MDD_DETAILS_ROUTE, MVP_QUESTIONS, get_question_spec
from karma.normalizer import normalize_answer, _kind_instructions
from karma.notes import _record, session_from_record, _patient_provisional
from karma.packet import build_doctor_packet
from tests.test_mdd_course import mdd_session


def context_session(**values):
    s = mdd_session(E04="NO", **values)
    s.assigned_to = "clinician1"
    return s


class ContextSpecifierTests(unittest.TestCase):
    def test_negative_screens_skip_followups_and_do_not_add_specifiers(self):
        s = context_session()
        self.assertTrue({"SEA01", "PP01"} <= set(s.required_ids()))
        self.assertFalse({"SEA02", "SEA03", "SEA04", "PP02", "PP03"} & set(s.required_ids()))
        for finding in s.mood_assessment()["context_specifiers"].values():
            self.assertEqual(finding["status"], "not_triggered")
            self.assertFalse(finding["established"])

    def test_seasonal_screens_and_history_never_auto_establish(self):
        s = context_session(SEA01="YES", SEA02="YES", SEA03="YES", SEA04="Winter onset and spring improvement for several years")
        r = s.mood_assessment()
        f = r["context_specifiers"]["seasonal_pattern"]
        self.assertTrue({"SEA02", "SEA03", "SEA04"} <= set(s.required_ids()))
        self.assertIsNone(f["established"])
        self.assertEqual(f["status"], "insufficient_evidence")
        self.assertTrue(any(row["question_id"] == "E04" for row in f["episode_history_evidence"]))
        self.assertTrue(any(task.get("specifier") == "seasonal_pattern" for task in r["module_routes"]))
        self.assertNotIn("with seasonal pattern", r["diagnosis_label"])

    def test_uncertain_screens_open_only_relevant_followups(self):
        s = context_session(SEA01="UNSURE", PP01="UNSURE")
        self.assertTrue({"SEA02", "SEA03", "SEA04", "PP02"} <= set(s.required_ids()))
        self.assertNotIn("PP03", s.required_ids())
        s.store_normalized_answer("PP02", normalized="POSTPARTUM")
        self.assertIn("PP03", s.required_ids())

    def test_after_childbirth_without_timing_remains_unresolved(self):
        s = context_session(PP01="YES", PP02="POSTPARTUM", PP03="UNSURE")
        f = s.mood_assessment()["context_specifiers"]["peripartum_onset"]
        self.assertIsNone(f["established"])
        self.assertTrue(any("PP03" in gap for gap in f["missing_information"]))
        s.store_normalized_answer("PP03", normalized="six weeks after delivery", raw="six weeks after delivery")
        self.assertIsNone(s.mood_assessment()["context_specifiers"]["peripartum_onset"]["established"])

    def test_historical_scope_saved_reports_and_no_dates_or_catatonia(self):
        s = context_session(D21="PAST", PP01="YES", PP02="PREGNANCY", PP03="second trimester")
        r = s.mood_assessment()
        self.assertEqual(r["context_specifiers"]["peripartum_onset"]["temporal_status"], "historical")
        self.assertFalse({"D22", "REM01", "CAT01", "CAT02", "CAT03", "CAT04"} & set(s.required_ids()))
        self.assertFalse(s.assessment_configuration()["specifiers"]["catatonia"]["enabled"])
        restored = session_from_record(_record(s))
        expected = restored.mood_assessment()["context_specifiers"]
        self.assertEqual(build_doctor_packet(restored)["context_specifiers"], expected)
        self.assertEqual(cds_from_session(restored)["context_specifiers"], expected)

    def test_old_routes_do_not_gain_new_questions(self):
        s = context_session()
        s.mood_route_version = MDD_DETAILS_ROUTE
        self.assertNotIn("SEA01", s.required_ids())
        self.assertNotIn("PP01", s.required_ids())
        self.assertIsNone(s.mood_assessment()["context_specifiers"])


class ContextNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_screen_and_phase_buttons_are_local(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("button"))
        for qid, text, expected in (("SEA01", "Yes", "YES"), ("PP01", "No / does not apply", "NO"),
                                    ("PP02", "After giving birth", "POSTPARTUM"), ("PP03", "Not sure", "UNSURE")):
            self.assertEqual((await normalize_answer(get_question_spec(qid), text, client))["normalized"], expected)
        client.chat_json.assert_not_called()
        self.assertIn("onset", _kind_instructions(get_question_spec("PP02")))


class ContextReviewApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_clinician_determination_timing_validation_history_and_staleness(self):
        s = context_session(SEA01="YES", SEA02="YES", SEA03="YES", SEA04="winter onset, spring improvement", PP01="YES", PP02="POSTPARTUM", PP03="UNSURE")
        original = deepcopy(s.answers)
        user = SimpleNamespace(id="clinician1", role="clinician", name="Doctor")
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=user), patch("karma.app._load_session", return_value=s), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True), patch("karma.notes.STORE", Path(directory) / "notes.json"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                url = f"/api/clinician/session/{s.id}/mdd-context-specifier-review"
                payload = {"specifier": "seasonal_pattern", "decision": "CONFIRM", "rationale": "Reviewed longitudinal history and clinical criteria", "evidence_hash": evidence_hash(s.answers)}
                response = await client.post(url, json=payload)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertIn("with seasonal pattern", response.json()["assessment"]["diagnosis_label"])
                postpartum = {**payload, "specifier": "peripartum_onset"}
                self.assertEqual((await client.post(url, json=postpartum)).status_code, 400)
                self.assertEqual((await client.post(url, json={**postpartum, "onset_phase": "POSTPARTUM", "onset_timing": "after childbirth"})).status_code, 400)
                for interval, unit in ((True, "WEEKS"), (-1, "DAYS"), (2, "TRIMESTER")):
                    self.assertEqual((await client.post(url, json={**postpartum, "onset_phase": "POSTPARTUM", "onset_interval": interval, "onset_unit": unit})).status_code, 400)
                response = await client.post(url, json={**postpartum, "onset_phase": "POSTPARTUM", "onset_interval": 2, "onset_unit": "WEEKS"})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertTrue(response.json()["assessment"]["context_specifiers"]["peripartum_onset"]["established"])
                self.assertIn("after childbirth", _patient_provisional(s)["impression_sentence"])
                self.assertEqual(s.answers, original)
                stored = json.loads((Path(directory) / "notes.json").read_text())["by_session"][s.id]
                restored = session_from_record(stored)
                self.assertEqual(len(restored.causality_reviews["_mdd_context_specifier_history"]), 2)
                self.assertIn("assessment_before", restored.causality_reviews["_mdd_context_specifier_history"][0])
                self.assertTrue(restored.mood_assessment()["context_specifiers"]["peripartum_onset"]["established"])
                self.assertEqual((await client.post(url, json={**payload, "evidence_hash": "old"})).status_code, 409)
                self.assertEqual((await client.post(url, json={**payload, "specifier": "catatonia"})).status_code, 400)
                user.role = "nurse"
                self.assertEqual((await client.post(url, json=payload)).status_code, 403)
                user.role, user.id = "clinician", "other-clinician"
                self.assertEqual((await client.post(url, json=payload)).status_code, 403)
        s.store_normalized_answer("SEA03", normalized="UNSURE")
        self.assertIsNone(s.mood_assessment()["context_specifiers"]["seasonal_pattern"]["established"])
        RECORD_CACHE.pop(s.id, None)

    async def test_failed_save_does_not_modify_active_review(self):
        s = context_session(SEA01="YES")
        original = deepcopy(s.causality_reviews)
        with patch("karma.app.require_staff", return_value=SimpleNamespace(id="clinician1", role="clinician", name="Doctor")), patch("karma.app._load_session", return_value=s), patch("karma.notes.refresh_and_save", side_effect=RuntimeError("save failed")):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post(f"/api/clinician/session/{s.id}/mdd-context-specifier-review", json={
                    "specifier": "seasonal_pattern", "decision": "DEFER", "rationale": "Need more history", "evidence_hash": evidence_hash(s.answers)})
                self.assertEqual(response.status_code, 503)
        self.assertEqual(s.causality_reviews, original)
