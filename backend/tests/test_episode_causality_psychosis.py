import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from karma.app import app, RECORD_CACHE
from karma.causality import evidence_hash, scoped_evidence_hash
from karma.clinical import cds_from_session
from karma.interviewer import _fixed_assistant_reply, _normalize_current_only
from karma.mood_mvp_questions import EPISODE_REVIEW_ROUTE, chip_options_for
from karma.notes import _record, progress_payload, refresh_and_save, session_from_record
from karma.packet import build_doctor_packet
from karma.session import Session
from tests.test_hypomania_integration import hypomania_session


def assessed_session(**values):
    session = hypomania_session()
    session.mood_route_version = EPISODE_REVIEW_ROUTE
    session.assigned_to = "clinician1"
    for qid in ("SUB01", "MED01", "MEDC01"):
        session.answers.pop(qid)
    for suffix in ("ACT", "DEP"):
        for base in ("SUB01", "MED01", "MEDC01"):
            session.store_normalized_answer(f"{base}_{suffix}", normalized="NO")
    for qid, value in values.items():
        if value is None:
            session.answers.pop(qid, None)
        else:
            session.store_normalized_answer(qid, normalized=value)
    return session


def causal_review(session, scope, source, decision="UNLIKELY"):
    review = {
        "source": "clinician", "clinician_id": "clinician1",
        "episode_scope": scope, "decision": decision, "rationale": "Reviewed this period",
        "evidence_hash": scoped_evidence_hash(session.answers, scope),
    }
    session.causality_reviews.setdefault(scope, {})[source] = review
    return review


def psychosis_review(session, decision="NO_BETTER_EXPLANATION", timing=None):
    review = {
        "source": "clinician", "clinician_id": "clinician1", "decision": decision,
        "rationale": "Reviewed mood and psychosis timeline and competing explanations",
        "timing_findings": timing or {}, "evidence_hash": evidence_hash(session.answers),
    }
    session.causality_reviews["psychosis"] = review
    return review


class EpisodeCausalityTests(unittest.TestCase):
    def test_two_negative_episode_screens_support_bipolar_ii(self):
        session = assessed_session()
        result = session.mood_assessment()
        self.assertEqual(result["primary"], "Bipolar II")
        self.assertEqual(set(result["episode_exclusions"]), {"assessed_activation", "assessed_depression"})
        self.assertTrue(all(item["cleared"] for item in result["episode_exclusions"].values()))

    def test_missing_or_positive_screen_in_either_period_holds_conclusion(self):
        for suffix in ("ACT", "DEP"):
            for source in ("SUB01", "MED01", "MEDC01"):
                for value in (None, "YES", "UNSURE"):
                    with self.subTest(suffix=suffix, source=source, value=value):
                        session = assessed_session(**{f"{source}_{suffix}": value})
                        result = session.mood_assessment()
                        self.assertEqual(result["primary"], "Causality hold")
                        self.assertTrue(any(item["module"] == "Substance/Medical" for item in result["module_routes"]))

    def test_review_applies_to_only_one_period_and_stales_with_its_evidence(self):
        session = assessed_session(MED01_ACT="YES", MED01_DEP="YES")
        causal_review(session, "assessed_activation", "medication")
        self.assertEqual(session.mood_assessment()["primary"], "Causality hold")
        causal_review(session, "assessed_depression", "medication")
        self.assertEqual(session.mood_assessment()["primary"], "Bipolar II")
        session.store_normalized_answer("MED05_DEP", normalized="Medication name")
        result = session.mood_assessment()
        self.assertEqual(result["primary"], "Causality hold")
        self.assertTrue(result["episode_exclusions"]["assessed_activation"]["cleared"])
        self.assertTrue(result["episode_exclusions"]["assessed_depression"]["details"]["medication"]["review"]["stale"])

    def test_likely_cause_in_depression_routes_to_substance_medical(self):
        session = assessed_session(MEDC01_DEP="YES")
        causal_review(session, "assessed_depression", "medical", "LIKELY")
        result = session.mood_assessment()
        self.assertEqual(result["primary"], "Causality hold")
        task = next(item for item in result["module_routes"] if item["episode_scope"] == "assessed_depression")
        self.assertEqual(task["status"], "likely_causal")
        self.assertEqual(task["evidence"]["medical"]["review"]["decision"], "LIKELY")

    def test_negative_screen_with_conflicting_retained_exposure_needs_review(self):
        session = assessed_session(MED01_ACT="NO", MED05_ACT="Medication started during this period")
        self.assertEqual(session.mood_assessment()["primary"], "Causality hold")
        detail = session.mood_assessment()["episode_exclusions"]["assessed_activation"]["details"]["medication"]
        self.assertTrue(detail["contradictory_evidence"])
        causal_review(session, "assessed_activation", "medication")
        self.assertEqual(session.mood_assessment()["primary"], "Bipolar II")

    def test_positive_screens_open_scoped_timeline_and_persistence_questions(self):
        session = assessed_session(SUB01_ACT="YES", MED01_DEP="YES", MEDC01_DEP="YES")
        required = session.required_ids()
        for qid in ("SUB05_ACT", "SUB02_ACT", "SUB03_ACT", "SUB04_ACT", "SUB06_ACT",
                    "MED05_DEP", "MED02_DEP", "MED03_DEP", "MED04_DEP", "MED06_DEP", "MED07_DEP",
                    "MEDC07_DEP", "MEDC08_DEP", "MEDC09_DEP"):
            self.assertIn(qid, required)
        self.assertNotIn("SUB06_DEP", required)
        session.store_normalized_answer("SUB06_ACT", normalized="YES")
        session.store_normalized_answer("MEDC09_DEP", normalized="YES")
        views = session.mood_assessment()["episode_exclusions"]
        self.assertTrue(views["assessed_activation"]["details"]["substance"]["independence_evidence"])
        self.assertTrue(views["assessed_depression"]["details"]["medical"]["independence_evidence"])


class CompetingPsychosisTests(unittest.TestCase):
    def test_stale_or_unresolved_clinician_review_holds_even_after_negative_screen(self):
        session = assessed_session()
        psychosis_review(session, "UNRESOLVED")
        self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")
        psychosis_review(session, "BETTER_EXPLANATION")
        session.store_normalized_answer("SUB01_ACT", normalized="NO", raw="No substance use")
        self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")
        self.assertTrue(session.mood_assessment()["psychosis_timing"]["review"]["stale"])
        psychosis_review(session)
        self.assertEqual(session.mood_assessment()["primary"], "Bipolar II")

    def test_outside_mood_psychosis_requires_review_even_with_complete_timing(self):
        session = assessed_session(P01="PRESENT", P02="NO", P03="YES", P05=20, P06="ABSENT")
        result = session.mood_assessment()
        self.assertEqual(result["primary"], "Psychosis review")
        self.assertEqual(result["assessment_status"], "PSYCHOSIS_REVIEW_REQUIRED")
        self.assertTrue(any(item["module"] == "Psychosis" for item in result["module_routes"]))
        psychosis_review(session)
        self.assertEqual(session.mood_assessment()["primary"], "Bipolar II")
        psychosis_review(session, "BETTER_EXPLANATION")
        self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")

    def test_psychosis_in_depression_is_separate_from_activation(self):
        session = assessed_session(P01="PRESENT", P02="YES", P03="NO", P06="PRESENT")
        self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")
        psychosis_review(session)
        result = session.mood_assessment()
        self.assertEqual(result["primary"], "Bipolar II")
        self.assertEqual(result["psychosis_timing"]["during_depression_state"], "PRESENT")
        self.assertEqual(result["psychosis_timing"]["during_activation_state"], "ABSENT")
        self.assertEqual(result["statuses"]["mania"], "not_met")

    def test_missing_or_conflicting_timing_needs_explicit_clinician_findings(self):
        session = assessed_session(P01="ABSENT", P02="NO", P03="UNSURE", P06="PRESENT")
        original = deepcopy(session.answers)
        psychosis_review(session)
        self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")
        psychosis_review(session, timing={"P01": "PRESENT", "P02": "YES", "P03": "NO"})
        self.assertEqual(session.mood_assessment()["primary"], "Bipolar II")
        self.assertEqual(session.answers, original)
        session.store_normalized_answer("P05", normalized=10)
        self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")

    def test_missing_outside_duration_cannot_be_cleared_by_review_decision_alone(self):
        session = assessed_session(P01="PRESENT", P02="NO", P03="YES", P06="ABSENT")
        psychosis_review(session)
        self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")
        psychosis_review(session, timing={"P05": 15})
        self.assertEqual(session.mood_assessment()["primary"], "Bipolar II")

    def test_positive_depression_evidence_keeps_followups_after_lifetime_denial(self):
        session = assessed_session(P01="ABSENT", P06="PRESENT")
        self.assertTrue({"P02", "P03", "P06"}.issubset(session.required_ids()))
        self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")

    def test_uncertain_depression_timing_still_requires_episode_specific_psychosis_evidence(self):
        session = assessed_session(P01="PRESENT", P02="YES", P03="NO", D21=None)
        psychosis_review(session)
        self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")

    def test_broad_mood_overlap_conflicting_with_both_episode_denials_holds(self):
        session = assessed_session(P01="PRESENT", P02="YES", P03="YES", P05=20, P06="ABSENT")
        psychosis_review(session)
        self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")
        psychosis_review(session, timing={"P02": "NO"})
        self.assertEqual(session.mood_assessment()["primary"], "Bipolar II")


class EpisodeReviewIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_intake_replay_has_independent_health_blocks_and_reload(self):
        fixture = assessed_session()
        fixture.answers["M00"]["value"] = "I've been feeling low"
        fixture.answers["M03"]["value"] = 14
        fixture.answers["B03"]["value"] = 4
        session = Session(mood_route_version=EPISODE_REVIEW_ROUTE)
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Button replies normalize locally"))
        asked = []
        while qid := session.next_question_id():
            asked.append(qid)
            session.current_qid = qid
            wording = _fixed_assistant_reply(session)
            desired = fixture.answers[qid]["value"]
            reply = next(label for label, value in chip_options_for(qid) if value == desired)
            await _normalize_current_only(client, session, reply)
            if qid == "SUB01_ACT":
                self.assertIn("high-energy", wording)
                session = session_from_record(_record(session))
            if qid == "SUB01_DEP":
                self.assertIn("low-mood", wording)
        client.chat_json.assert_not_called()
        self.assertLess(asked.index("F07"), asked.index("SUB01_ACT"))
        self.assertLess(asked.index("MEDC01_ACT"), asked.index("SUB01_DEP"))
        self.assertEqual(session.answers["SUB01_ACT"]["episode_scope"], "assessed_activation")
        self.assertEqual(session.answers["SUB01_DEP"]["episode_scope"], "assessed_depression")
        self.assertEqual(session.finalize_diagnosis()["primary"], "Bipolar II")
        self.assertEqual(progress_payload(session)["coverage_pct"], 100)
        self.assertEqual(build_doctor_packet(session)["episode_exclusions"], cds_from_session(session)["episode_exclusions"])

    async def test_review_apis_scope_auth_stale_hash_persistence_and_corrections(self):
        session = assessed_session(MED01_ACT="YES", MED01_DEP="YES",
                                   P01="PRESENT", P02="YES", P03="UNSURE", P06="PRESENT")
        user = SimpleNamespace(id="clinician1", role="clinician", name="Doctor")
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=user), patch("karma.app._load_session", return_value=session), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
            store = Path(directory) / "notes.json"
            with patch("karma.notes.STORE", store):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                    url = f"/api/clinician/session/{session.id}/causality-review"
                    for scope in ("assessed_activation", "assessed_depression"):
                        payload = {"source": "medication", "decision": "UNLIKELY", "rationale": "Reviewed this episode",
                                   "episode_scope": scope, "evidence_hash": scoped_evidence_hash(session.answers, scope)}
                        response = await client.post(url, json={**payload, "evidence_hash": "old"})
                        self.assertEqual(response.status_code, 409)
                        response = await client.post(url, json=payload)
                        self.assertEqual(response.status_code, 200, response.text)
                        self.assertEqual(response.json()["review"]["episode_scope"], scope)
                    self.assertEqual(session.mood_assessment()["primary"], "Psychosis review")
                    psych_url = f"/api/clinician/session/{session.id}/psychosis-review"
                    psy = {"decision": "NO_BETTER_EXPLANATION", "rationale": "Clinician confirmed mood-only experiences",
                           "timing_findings": {"P03": "NO"}, "evidence_hash": evidence_hash(session.answers)}
                    bad = await client.post(psych_url, json={**psy, "timing_findings": {"P05": True}})
                    self.assertEqual(bad.status_code, 400)
                    response = await client.post(psych_url, json=psy)
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertEqual(response.json()["assessment"]["primary"], "Bipolar II")
                    restored = session_from_record(json.loads(store.read_text())["by_session"][session.id])
                    self.assertEqual(restored.mood_assessment()["primary"], "Bipolar II")
                    self.assertEqual(restored.answers["P03"]["value"], "UNSURE")
                    self.assertEqual(len(restored.causality_reviews["_history"]), 2)
                    self.assertEqual(len(restored.causality_reviews["_psychosis_history"]), 1)
                    user.id = "other-clinician"
                    self.assertEqual((await client.post(psych_url, json=psy)).status_code, 403)
        RECORD_CACHE.pop(session.id, None)

    async def test_failed_review_save_does_not_change_active_session(self):
        session = assessed_session(P01="PRESENT", P02="YES", P03="NO", P06="PRESENT")
        original = deepcopy(session.causality_reviews)
        with patch("karma.app.require_staff", return_value=SimpleNamespace(id="clinician1", role="clinician", name="Doctor")), patch("karma.app._load_session", return_value=session), patch("karma.notes.refresh_and_save", side_effect=RuntimeError("save failed")):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post(f"/api/clinician/session/{session.id}/psychosis-review", json={
                    "decision": "NO_BETTER_EXPLANATION", "rationale": "Reviewed",
                    "evidence_hash": evidence_hash(session.answers),
                })
        self.assertEqual(response.status_code, 503)
        self.assertEqual(session.causality_reviews, original)
