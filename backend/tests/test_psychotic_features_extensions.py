from copy import deepcopy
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
from karma.packet import build_doctor_packet, packet_markdown
from karma.specifier_config import make_config
from tests.test_episode_causality_psychosis import assessed_session, psychosis_review
from tests.test_mdd_psychosis import psychotic_mdd, record_congruence
from tests.test_mood_episode_fixes import mania_session
from tests.test_anxious_distress_pdd import pdd_anxiety_session


DETAILS = {"hallucinations": "PRESENT", "delusions": "ABSENT", "content": "Auditory experiences whose content concerns the assessed episode mood."}


def upgrade(session):
    session.mood_route_version = CURRENT_MOOD_ROUTE
    session.assessment_config = make_config(CURRENT_MOOD_ROUTE)
    return session


def review_details(session, **changes):
    context = session.mood_assessment()["psychotic_features"]["mood_congruence"]
    review = record_congruence(session)
    review.update({"episode_scope": context["episode_scope"], "phenomenology": deepcopy(DETAILS), **changes})
    return review


class PsychoticFeatureExtensionTests(unittest.TestCase):
    def test_mdd_details_are_optional_to_core_diagnosis_but_required_for_specifier(self):
        session = upgrade(psychotic_mdd())
        psychosis_review(session)
        before = session.mood_assessment()
        self.assertEqual(before["psychotic_features"]["status"], "requires_clinician_assessment")
        review_details(session)
        after = session.mood_assessment()
        self.assertEqual(after["primary"], before["primary"])
        for criterion in ("major_depressive_episode", "manic_episode", "hypomanic_episode", "exclusions"):
            self.assertEqual(after["criteria"][criterion], before["criteria"][criterion])
        for key in ("presence", "during_activation_state", "during_depression_state", "competing_explanation_status"):
            self.assertEqual(after["psychosis_timing"][key], before["psychosis_timing"][key])
        self.assertEqual(after["psychotic_features"]["status"], "supported")
        self.assertIn("mood-congruent psychotic features", after["diagnosis_label"])
        session.assessment_config = make_config(CURRENT_MOOD_ROUTE, {"psychotic_features": False})
        self.assertEqual(session.mood_assessment()["primary"], before["primary"])

    def test_bipolar_i_manic_and_depressive_scopes_reuse_existing_core_evidence(self):
        for manic in (True, False):
            session = upgrade(mania_session(B23="CURRENT" if manic else "PAST", D21="PAST" if manic else "CURRENT",
                D01="ABSENT" if manic else "PRESENT", D02="ABSENT" if manic else "PRESENT",
                B22="PRESENT" if manic else "ABSENT", P01="PRESENT", P02="YES", P03="NO", P06="ABSENT" if manic else "PRESENT"))
            session.answers.pop("P05", None)  # The generic mania fixture seeds an unrelated outside-mood duration.
            psychosis_review(session)
            before = session.mood_assessment()["primary"]
            review_details(session)
            report = session.mood_assessment()
            self.assertEqual(report["primary"], before)
            self.assertEqual(report["primary"], "Bipolar I")
            self.assertEqual(report["psychotic_features"]["episode_scope"], "assessed_activation" if manic else "assessed_depression")
            self.assertEqual(report["psychotic_features"]["status"], "supported")

    def test_bipolar_ii_support_is_depressive_only_and_cannot_create_psychotic_hypomania(self):
        session = upgrade(assessed_session(D21="CURRENT", B23="PAST", MX02_DEP="YES", P01="PRESENT", P02="YES", P03="NO", P06="PRESENT"))
        psychosis_review(session)
        review_details(session)
        self.assertEqual(session.mood_assessment()["primary"], "Bipolar II")
        self.assertEqual(session.mood_assessment()["psychotic_features"]["status"], "supported")
        session.store_normalized_answer("D21", normalized="PAST")
        session.store_normalized_answer("B23", normalized="CURRENT")
        self.assertEqual(session.mood_assessment()["psychotic_features"]["status"], "not_applicable")
        session.store_normalized_answer("B22", normalized="PRESENT")
        self.assertNotEqual(session.mood_assessment()["criteria"]["hypomanic_episode"]["status"], "met")

    def test_type_denial_conflicts_and_stale_review_never_establish_optional_finding(self):
        session = upgrade(psychotic_mdd())
        psychosis_review(session)
        review_details(session, phenomenology={**DETAILS, "hallucinations": "ABSENT"})
        report = session.mood_assessment()
        self.assertEqual(report["psychotic_features"]["status"], "requires_clinician_assessment")
        self.assertTrue(report["psychotic_features"]["conflicts"])
        self.assertEqual(report["primary"], "MDD")
        review_details(session)
        session.store_normalized_answer("P06", normalized="PRESENT", evidence="Additional episode detail")
        self.assertNotEqual(session.mood_assessment()["psychotic_features"]["status"], "supported")

    def test_pdd_package_finding_is_linked_to_episode_and_survives_views_and_resume(self):
        session = pdd_anxiety_session(True)
        for qid, value in (("P01", "PRESENT"), ("P02", "YES"), ("P03", "NO"), ("P06", "PRESENT")):
            session.store_normalized_answer(qid, normalized=value)
        psychosis_review(session)
        review_details(session)
        restored = session_from_record(_record(session))
        for report in (restored.mood_assessment(), cds_from_session(restored), build_doctor_packet(restored)):
            finding = next(a for a in report["disorder_specifiers"]["PDD"]["assessments"] if a["id"] == "psychotic_features")
            self.assertIn(finding["status"], {"supported", "requires_clinician_review"})
            self.assertEqual(finding["chronic_period_relation"]["value"], "YES")
            self.assertFalse(finding["standard_pdd_specifier"])
            self.assertFalse(finding["diagnosis_confirmed"])
        self.assertIn("Auditory experiences", packet_markdown(build_doctor_packet(restored)))

    def test_pdd_unknown_relationship_requires_clarification_and_cannot_attach_by_default(self):
        from tests.test_mixed_features_pdd import unlinked_session
        session = unlinked_session()
        for qid, value in (("P01", "PRESENT"), ("P02", "YES"), ("P03", "NO"), ("P06", "PRESENT")):
            session.store_normalized_answer(qid, normalized=value)
        psychosis_review(session)
        before = session.mood_assessment()
        self.assertTrue(before["psychosis_timing"]["mood_congruence"]["pdd_relationship_required"])
        review_details(session)
        finding = session.mood_assessment()["pdd_assessment"]["specifiers"]["psychotic_features"]
        self.assertEqual(finding["status"], "relevant_period_unresolved")
        review_details(session, pdd_period_relation="YES")
        after = session.mood_assessment()
        finding = after["pdd_assessment"]["specifiers"]["psychotic_features"]
        self.assertEqual(finding["status"], "requires_clinician_review")
        self.assertEqual(finding["criteria_status"], "supported")
        self.assertEqual(after["primary"], before["primary"])


class PsychoticFeatureExtensionApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_p04_endpoint_validates_scope_types_and_persists_without_changing_primary(self):
        session = upgrade(mania_session(B23="CURRENT", B22="PRESENT", P01="PRESENT", P02="YES", P03="NO", P06="ABSENT"))
        session.answers.pop("P05", None)
        psychosis_review(session)
        clinician = SimpleNamespace(id="doctor", role="clinician", name="Doctor")
        before = session.mood_assessment()["primary"]
        context = session.mood_assessment()["psychotic_features"]["mood_congruence"]
        payload = {"finding": "MOOD_CONGRUENT", "rationale": "Reviewed episode content", "evidence_hash": context["evidence_hash"],
            "context_hash": context["context_hash"], "episode_scope": "assessed_activation", "phenomenology": DETAILS}
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=clinician), patch("karma.app._load_session", return_value=session), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True), patch("karma.notes.STORE", Path(directory) / "notes.json"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                url = f"/api/clinician/session/{session.id}/psychosis-congruence"
                for change, expected in (({"episode_scope": "assessed_depression"}, 409), ({"phenomenology": {"hallucinations": []}}, 400), ({"phenomenology": {**DETAILS, "hallucinations": "ABSENT"}}, 400)):
                    response = await client.post(url, json={**payload, **change})
                    self.assertEqual(response.status_code, expected, response.text)
                response = await client.post(url, json=payload)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["assessment"]["primary"], before)
                self.assertEqual(response.json()["review"]["phenomenology"], DETAILS)
                restored = session_from_record(_record(session))
                self.assertEqual(restored.mood_assessment()["psychotic_features"]["status"], "supported")
