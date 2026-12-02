from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import httpx

from karma.app import app
from karma.atypical_features import FEATURES, confirmation_errors
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from karma.specifier_config import make_config
from tests.test_mdd_course import mdd_session
from tests.test_anxious_distress_pdd import pdd_anxiety_session
from tests.test_mood_episode_fixes import mania_session


def session():
    s = mdd_session(E04="NO")
    s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
    s.assigned_to = "doctor"
    s.store_normalized_answer("MEL01", normalized="NO")
    return s


def findings():
    return {"mood_reactivity": True, "majority_of_days": True, "hypersomnia": True,
        "leaden_limbs": True, "same_period_exclusions_cleared": True}


def reviewed(s, target="MDD", data=None, decision="CONFIRM"):
    key = "atypical_features_pdd" if target == "PDD" else "atypical_features"
    context = s.mood_assessment()["additional_specifiers"][key]
    s.causality_reviews[context["review_key"]] = {"source": "clinician", "clinician_id": "doctor", "decision": decision,
        "rationale": "Verified reactivity, predominance, qualifying symptoms and exclusions in this specific presentation",
        "target_disorder": target, "episode_scope": context["episode_scope"], "evidence_hash": context["evidence_hash"], "findings": data or findings()}


class AtypicalTests(unittest.TestCase):
    def test_all_gate_frequency_threshold_and_exclusion_combinations(self):
        for reactive, frequency, exclusion_clear, established_exclusion in product((True, False), repeat=4):
            for bits in product((True, False), repeat=4):
                data = {**dict(zip(FEATURES, bits)), "mood_reactivity": reactive, "majority_of_days": frequency, "same_period_exclusions_cleared": exclusion_clear}
                self.assertEqual(not confirmation_errors(data, {"same_period_exclusion": established_exclusion}),
                    reactive and frequency and exclusion_clear and not established_exclusion and sum(bits) >= 2)

    def test_existing_reactivity_answer_is_reused_without_manufacturing_at01(self):
        s = session()
        self.assertNotIn("AT01", s.required_ids())
        self.assertNotIn("AT01", s.answers)
        context = s.mood_assessment()["additional_specifiers"]["atypical_features"]
        self.assertTrue(context["suggested_findings"]["mood_reactivity"])
        self.assertIsNone(context["established"])
        self.assertNotIn("AT02", s.required_ids())
        self.assertNotIn("AT03", s.required_ids())

    def test_formal_pdd_scope_is_chronic_and_independent_of_melancholic_policy(self):
        policy = make_config(CURRENT_MOOD_ROUTE)["specifiers"]
        self.assertEqual(policy["atypical_features"]["implemented_attachments"]["PDD"], ["chronic_depression"])
        self.assertEqual(policy["melancholic_features"]["implemented_attachments"]["PDD"], ["relevant_depressive_episode"])

    def test_unknown_episode_recency_does_not_create_a_chronic_question_context(self):
        from karma.mood_mvp_questions import patient_facing_text
        s = session(); s.store_normalized_answer("D21", normalized="UNSURE")
        text = patient_facing_text("AT01", answers=s.answers, mood_route_version=CURRENT_MOOD_ROUTE)
        self.assertIn("particular depressive episode", text)

    def test_episode_and_chronic_reviews_are_independent_and_persisted(self):
        s = pdd_anxiety_session(True)
        reviewed(s)
        self.assertIsNone(s.mood_assessment()["additional_specifiers"]["atypical_features_pdd"]["established"])
        reviewed(s, "PDD", {**findings(), "mood_reactivity": False}, "NOT_SUPPORTED")
        restored = session_from_record(_record(s))
        for view in (restored.mood_assessment(), cds_from_session(restored), build_doctor_packet(restored)):
            self.assertTrue(view["additional_specifiers"]["atypical_features"]["established"])
            self.assertFalse(view["additional_specifiers"]["atypical_features_pdd"]["established"])
            self.assertFalse(view["additional_specifiers"]["atypical_features_pdd"]["diagnosis_confirmed"])
        text = packet_markdown(build_doctor_packet(restored))
        self.assertIn("Atypical features — MDD", text)
        self.assertIn("Atypical features — PDD", text)

    def test_chronic_sleep_symptom_does_not_supply_hypersomnia(self):
        s = pdd_anxiety_session(True)
        context = s.mood_assessment()["additional_specifiers"]["atypical_features_pdd"]
        self.assertNotIn("hypersomnia", context["suggested_findings"])
        self.assertNotIn("increased_appetite_or_weight_gain", context["suggested_findings"])

    def test_pure_pdd_has_its_own_formal_assessment_without_a_major_episode(self):
        s = pdd_anxiety_session(False)
        before = s.mood_assessment()["primary"]
        s.store_normalized_answer("AT01", normalized="YES")
        s.store_normalized_answer("AT04", normalized="YES")
        self.assertEqual(s.answers["AT01"]["atypical_patient_scope"], "chronic_depression")
        reviewed(s, "PDD")
        r = s.mood_assessment()
        self.assertEqual(r["primary"], before)
        self.assertTrue(r["additional_specifiers"]["atypical_features_pdd"]["established"])
        self.assertTrue(r["additional_specifiers"]["atypical_features_pdd"]["standard_pdd_specifier"])
        self.assertEqual(r["specifier_assessments"]["atypical_features"]["target_disorder"], "PDD")

    def test_melancholic_precedence_removes_optional_label_without_changing_primary(self):
        from tests.test_melancholic_features import reviewed as review_melancholic
        s = session(); reviewed(s)
        before = s.mood_assessment()["primary"]
        self.assertTrue(s.mood_assessment()["additional_specifiers"]["atypical_features"]["established"])
        review_melancholic(s)
        r = s.mood_assessment()
        self.assertEqual(r["primary"], before)
        self.assertIsNone(r["additional_specifiers"]["atypical_features"]["established"])
        self.assertNotIn("with atypical features", r["diagnosis_label"])

    def test_disabled_bipolar_and_stale_reviews_preserve_core_identity(self):
        s = session(); reviewed(s)
        s.store_normalized_answer("AT04", normalized="NO")
        self.assertFalse(s.mood_assessment()["additional_specifiers"]["atypical_features"]["review"]["valid"])
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE, {"atypical_features": False})
        self.assertNotIn("AT04", s.required_ids())
        self.assertEqual(s.mood_assessment()["primary"], "MDD")
        self.assertIn("specifier_atypical_features", s.causality_reviews)
        bipolar = mania_session(); bipolar.assessment_config = make_config(CURRENT_MOOD_ROUTE)
        self.assertNotIn("AT01", bipolar.required_ids())


class AtypicalApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_clinician_action_selects_and_persists_the_correct_disorder_scope(self):
        s = pdd_anxiety_session(True); s.assigned_to = "doctor"
        doctor = SimpleNamespace(id="doctor", role="clinician", name="Doctor")
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=doctor), patch("karma.app._load_session", return_value=s), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True), patch("karma.notes.STORE", Path(directory) / "notes.json"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                url = f"/api/clinician/session/{s.id}/specifier-review"
                for target, key in (("MDD", "atypical_features"), ("PDD", "atypical_features_pdd")):
                    c = s.mood_assessment()["additional_specifiers"][key]
                    payload = {"specifier": "atypical_features", "decision": "CONFIRM", "rationale": "Reviewed this particular presentation", "target_disorder": target,
                        "evidence_hash": c["evidence_hash"], "findings": findings()}
                    bad = await client.post(url, json={**payload, "findings": {**findings(), "majority_of_days": False}})
                    self.assertEqual(bad.status_code, 400)
                    response = await client.post(url, json=payload)
                    self.assertEqual(response.status_code, 200, response.text)
                self.assertIn("specifier_atypical_features", s.causality_reviews)
                self.assertIn("specifier_atypical_features:PDD", s.causality_reviews)

    async def test_chronic_patient_questions_resume_and_never_auto_establish_a_specifier(self):
        from tests import test_live_pathway_api as live
        values = live.interview_values(B01="NO", B26="NO", D01="ABSENT", D02="ABSENT", PDD01="YES", PDD02="3 years",
            PDD03="UP_TO_TWO_MONTHS", PDD04="PURE_DYSTHYMIC", F07="NONE_OR_MINIMAL", F08="NO", AGE01=30,
            AT01="YES", AT04="YES", AT05="YES")
        values["__chronic"] = {"energy": "PRESENT", "sleep": "PRESENT"}
        values["__chronic_impact"] = {"functioning": "MAJOR_DISRUPTION", "distress": "NO"}
        result = await live.LivePathwayApiTests().run_interview(values, "Criteria not established", patient_age=30, resume_on_question="AT01")
        self.assertTrue(result["resumed"])
        self.assertIsNone(result["report"]["additional_specifiers"]["atypical_features_pdd"]["established"])
