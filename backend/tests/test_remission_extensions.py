from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import httpx
from karma.app import app
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, patient_facing_text
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from karma.remission_extensions import RULESET, validation_errors
from karma.specifier_config import make_config
from tests.test_mdd_course import mdd_session
from tests.test_mood_episode_fixes import mania_session
from tests.test_episode_causality_psychosis import assessed_session
from tests.test_anxious_distress_pdd import pdd_anxiety_session


def session(target="MDD"):
    s = mdd_session(D21="PAST") if target == "MDD" else mania_session() if target == "Bipolar I" else assessed_session(D21="PAST", B23="PAST", D22="2025-06-01", B30="2025-01-01", MX02_DEP="YES") if target == "Bipolar II" else pdd_anxiety_session()
    s.mood_route_version = CURRENT_MOOD_ROUTE
    s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
    s.assigned_to = "doctor"
    for q, v in (("REM01", "MOSTLY_USUAL"), ("REM02", "3 months")):
        s.store_normalized_answer(q, normalized=v, raw=v, evidence=v)
    return s


def context(s, target):
    return next(c for c in s.mood_assessment()["remission_assessments"] if c["target_disorder"] == target)


def findings(**overrides):
    return {"underlying_disorder_verified": True, "index_period_verified": True, "current_full_episode_absent": True,
        "symptom_state": "SYMPTOM_FREE", "recovery_interval": "AT_LEAST_TWO_MONTHS", **overrides}


def review(s, target, decision="FULL", f=None):
    c = context(s, target)
    s.causality_reviews[c["review_key"]] = {"source": "clinician", "clinician_id": "doctor", "decision": decision,
        "rationale": "Verified preceding disorder, recovery state and calendar duration", "target_disorder": target,
        "episode_type": c["episode_type"], "episode_scope": c["episode_scope"], "ruleset": RULESET,
        "evidence_hash": c["evidence_hash"], "findings": f or findings()}


class RemissionTests(unittest.TestCase):
    def test_all_requested_targets_preserve_primary_and_core_episode(self):
        for target in ("MDD", "Bipolar I", "Bipolar II", "PDD"):
            s = session(target); before = s.mood_assessment()
            self.assertIsNone(context(s, target)["remission"])
            review(s, target)
            after = s.mood_assessment()
            self.assertEqual(context(s, target)["remission"], "full", target)
            for key in ("primary", "primary_diagnosis_label", "criteria", "episode_classification"):
                self.assertEqual(before[key], after[key], (target, key))
            if target == "PDD":
                self.assertFalse(after["pdd_assessment"]["diagnosis_confirmed"])
                self.assertNotEqual(after["primary"], "PDD")
            else:
                self.assertIn("in full remission", after["diagnosis_label"])
            s.assessment_config = make_config(CURRENT_MOOD_ROUTE, {"remission": False})
            disabled = s.mood_assessment()
            for key in ("primary", "primary_diagnosis_label", "criteria", "episode_classification"):
                self.assertEqual(before[key], disabled[key])
            self.assertNotIn("in full remission", disabled["diagnosis_label"])

    def test_threshold_partial_full_and_conflicting_negatives(self):
        c = context(session(), "MDD")
        self.assertFalse(validation_errors("FULL", findings(), c))
        self.assertTrue(validation_errors("FULL", findings(recovery_interval="LESS_THAN_TWO_MONTHS"), c))
        self.assertTrue(validation_errors("FULL", findings(symptom_state="RESIDUAL"), c))
        for f in (findings(symptom_state="RESIDUAL"), findings(recovery_interval="LESS_THAN_TWO_MONTHS")):
            self.assertFalse(validation_errors("PARTIAL", f, c))
        self.assertTrue(validation_errors("PARTIAL", findings(), c))
        self.assertTrue(validation_errors("NOT_IN_REMISSION", findings(), c))
        self.assertTrue(validation_errors("FULL", findings(), {**c, "core_current_full_episode": True}))
        self.assertTrue(validation_errors("FULL", findings(), {**c, "core_exclusions_cleared": False}))
        self.assertTrue(validation_errors("FULL", findings(current_full_episode_absent="true"), c))
        self.assertTrue(validation_errors("FULL", findings(symptom_state=[]), c))
        self.assertTrue(validation_errors("FULL", findings(recovery_interval={}), c))

    def test_existing_questions_reused_without_new_current_state_branch(self):
        s = session(); original = deepcopy(s.answers)
        self.assertIn("REM01", s.required_ids())
        self.assertIn("REM02", s.required_ids())
        self.assertIn("mood now", patient_facing_text("REM01", answers=s.answers, mood_route_version=CURRENT_MOOD_ROUTE, assessment_config=s.assessment_config))
        self.assertEqual(s.answers, original)
        s.store_normalized_answer("D21", normalized="CURRENT")
        self.assertNotIn("REM01", s.required_ids())
        self.assertTrue(context(s, "MDD")["core_current_full_episode"])

    def test_resume_exports_staleness_and_partial_recovery(self):
        s = session(); review(s, "MDD", "PARTIAL", findings(symptom_state="RESIDUAL"))
        restored = session_from_record(_record(s))
        for view in (restored.mood_assessment(), cds_from_session(restored), build_doctor_packet(restored)):
            self.assertEqual(view["remission_assessment"]["remission"], "partial")
        self.assertIn("in partial remission", packet_markdown(build_doctor_packet(restored)))
        restored.store_normalized_answer("REM01", normalized="MOST_REMAIN")
        self.assertIsNone(context(restored, "MDD")["remission"])
        self.assertTrue(context(restored, "MDD")["review"]["stale"])

    def test_pdd_long_recovery_gap_requires_historical_validation_without_changing_persistence(self):
        s = session("PDD")
        s.store_normalized_answer("PDD03", normalized="OVER_TWO_MONTHS", raw="Longer than two months", evidence="Longer than two months")
        before = s.mood_assessment()
        self.assertEqual(before["chronic_mood"]["persistence"]["status"], "not_met")
        review(s, "PDD")
        after = s.mood_assessment()
        self.assertEqual(context(s, "PDD")["remission"], "full")
        self.assertFalse(after["pdd_assessment"]["diagnosis_confirmed"])
        self.assertEqual(after["pdd_assessment"]["status"], before["pdd_assessment"]["status"])
        self.assertEqual(after["primary"], before["primary"])

    def test_pdd_and_episode_reviews_are_separate(self):
        s = pdd_anxiety_session(True); s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
        targets = {c["target_disorder"] for c in s.mood_assessment()["remission_assessments"]}
        self.assertIn("PDD", targets)
        self.assertIn("MDD", targets)
        # A current qualifying MDE blocks either recovery conclusion.
        review(s, "PDD")
        self.assertIsNone(context(s, "PDD")["remission"])
        self.assertIsNone(context(s, "MDD")["remission"])


class RemissionApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_recovery_questions_reuse_live_route_and_resume(self):
        from tests import test_live_pathway_api as live
        result = await live.LivePathwayApiTests().run_interview(live.interview_values(D21="PAST", B23="PAST",
            D22="2025-06-01", B30="2025-01-01", REM01="MOSTLY_USUAL", REM02="3 months"),
            "Bipolar II", resume_on_question="REM02")
        self.assertTrue(result["resumed"])
        self.assertIsNone(result["report"]["remission_assessment"]["remission"])
        self.assertEqual(result["report"]["remission_assessment"]["duration"], "3 months")

    async def test_shared_endpoint_validates_targets_threshold_and_staleness(self):
        s = session("Bipolar II"); c = context(s, "Bipolar II")
        payload = {"decision": "FULL", "rationale": "Verified recovery and duration", "target_disorder": "Bipolar II", "evidence_hash": c["evidence_hash"], "findings": findings()}
        doctor = SimpleNamespace(id="doctor", role="clinician", name="Doctor")
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=doctor), patch("karma.app._load_session", return_value=s), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True), patch("karma.notes.STORE", Path(directory) / "notes.json"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                url = f"/api/clinician/session/{s.id}/remission-review"
                for change, status in (({"findings": findings(recovery_interval="LESS_THAN_TWO_MONTHS")}, 400), ({"target_disorder": "MDD"}, 409), ({"evidence_hash": "old"}, 409)):
                    response = await client.post(url, json={**payload, **change})
                    self.assertEqual(response.status_code, status, response.text)
                response = await client.post(url, json=payload)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["assessment"]["primary"], "Bipolar II")
                self.assertEqual(response.json()["assessment"]["remission_assessment"]["remission"], "full")
