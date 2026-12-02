"""Optional assessments share evidence without owning the primary diagnosis."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from karma.app import app
from karma.causality import evidence_hash
from karma.clinical import cds_from_session
from karma.db import _intake_row
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PMDD_EXCLUSIONS_ROUTE
from karma.notes import _record, session_from_record, _patient_provisional, progress_payload, _rationale_conflicts
from karma.packet import build_doctor_packet, packet_markdown
from karma.session import Session, SESSIONS, get_or_create
from karma.specifier_config import make_config, registry, validate_config
from tests.test_episode_causality_psychosis import assessed_session, psychosis_review
from tests.test_mdd_course import mdd_session
from tests.test_mixed_features_integration import mixed_answers
from tests.test_mood_episode_fixes import mania_session


def configured(source, overrides):
    return Session(answers=deepcopy(source.answers), causality_reviews=deepcopy(source.causality_reviews),
        mood_route_version=CURRENT_MOOD_ROUTE,
        assessment_config=make_config(CURRENT_MOOD_ROUTE, overrides), assigned_to="doctor")


def supported_depression():
    session = mdd_session(E04="NO", A01_DEP="PRESENT", A02_DEP="PRESENT",
        P01="PRESENT", P02="YES", P03="NO", P06="PRESENT", SEA01="YES", PP01="YES",
        PP02="POSTPARTUM", PP03="Two weeks after delivery")
    mixed_answers(session, ("B05", "B06", "B08"), pattern="NO")
    psychosis_review(session)
    session.causality_reviews["mdd_context_specifiers"] = {
        identifier: {"source": "clinician", "clinician_id": "doctor", "specifier": identifier,
            "episode_scope": "assessed_depression", "decision": "CONFIRM", "rationale": "Reviewed criteria",
            "evidence_hash": evidence_hash(session.answers),
            **({"onset_phase": "POSTPARTUM", "onset_interval": 2, "onset_unit": "WEEKS"} if identifier == "peripartum_onset" else {})}
        for identifier in ("seasonal_pattern", "peripartum_onset")}
    return session


class SpecifierControlTests(unittest.TestCase):
    def test_defaults_and_target_attachments_do_not_claim_unimplemented_support(self):
        policy = make_config(CURRENT_MOOD_ROUTE)["specifiers"]
        self.assertEqual(len(policy), 10)
        self.assertEqual(sum(item["enabled"] for item in policy.values()), 10)
        self.assertEqual(policy["psychotic_features"]["target_attachments"]["Bipolar II"], ["depressed"])
        self.assertIn("PDD", policy["anxious_distress"]["implemented_attachments"])
        self.assertIn("PDD", policy["anxious_distress"]["target_attachments"])
        self.assertTrue(policy["rapid_cycling"]["enabled"])
        self.assertTrue(policy["melancholic_features"]["enabled"])
        self.assertTrue(policy["atypical_features"]["enabled"])
        self.assertTrue(policy["catatonia"]["enabled"])
        self.assertEqual(policy["catatonia"]["implemented_attachments"], {"MDD": ["depressed"]})

    def test_each_switch_removes_only_its_active_finding_and_label(self):
        source = supported_depression()
        baseline = source.mood_assessment()
        self.assertEqual(baseline["primary"], "MDD")
        for identifier, suffix in (("anxious_distress", "with anxious distress"),
                ("mixed_features", "with mixed features"), ("psychotic_features", "with psychotic features"),
                ("seasonal_pattern", "with seasonal pattern"), ("peripartum_onset", "with peripartum onset")):
            with self.subTest(specifier=identifier):
                self.assertIn(suffix, baseline["diagnosis_label"])
                session = configured(source, {identifier: False})
                report = session.mood_assessment()
                self.assertEqual(report["primary"], baseline["primary"])
                self.assertEqual(report["assessment_status"], baseline["assessment_status"])
                self.assertEqual(report["primary_diagnosis_label"], baseline["primary_diagnosis_label"])
                self.assertNotIn(suffix, report["diagnosis_label"])
                self.assertEqual(report["specifier_assessments"][identifier]["status"], "deferred")
                self.assertNotIn(identifier, {r["id"] for r in report["specifiers"]["supported"]})
                self.assertEqual(report["specifier_assessments"][identifier]["missing_question_ids"], [])
                forbidden = set(registry()[identifier]["additional_question_ids"])
                self.assertFalse(forbidden & set(session.required_ids()))
                self.assertFalse(forbidden & set(report["assessment_coverage"]["specifiers"]["missing_question_ids"]))
                self.assertEqual(session.answers, source.answers)
                self.assertEqual(session.causality_reviews, source.causality_reviews)
                for criterion in ("major_depressive_episode", "manic_episode", "hypomanic_episode", "exclusions"):
                    self.assertEqual(report["criteria"][criterion], baseline["criteria"][criterion])

    def test_all_disabled_skips_evaluators_and_preserves_shared_core_clarification(self):
        source = supported_depression()
        session = configured(source, {key: False for key in registry()})
        original = deepcopy(session.answers)
        with patch("karma.anxious_distress.derive_anxious_distress", side_effect=AssertionError("disabled")), \
             patch("karma.mixed_features.derive_mixed_features", side_effect=AssertionError("disabled")), \
             patch("karma.psychosis.derive_mdd_psychotic_features", side_effect=AssertionError("disabled")), \
             patch("karma.mdd_context_specifiers.assess_context_specifiers", side_effect=AssertionError("disabled")), \
             patch("karma.bipolar_remission.assess_remission", side_effect=AssertionError("disabled")):
            report = session.mood_assessment()
        self.assertEqual(report["primary"], "MDD")
        self.assertNotIn("with ", report["diagnosis_label"])
        self.assertTrue(all(f["status"] == "deferred" for f in report["specifier_assessments"].values()))
        self.assertFalse(report["specifiers"]["supported"])
        self.assertFalse(report["specifiers"]["unresolved"])
        self.assertEqual(session.answers, original)
        self.assertIn("MX02_DEP", session.required_ids())
        self.assertIn("P01", session.required_ids())
        for result in (cds_from_session(session), build_doctor_packet(session)):
            self.assertEqual(result["assessment_config"], session.assessment_config)
            self.assertEqual(result["specifier_assessments"], report["specifier_assessments"])
        impression = _patient_provisional(session)["impression_sentence"]
        self.assertNotIn("mixed features", impression)
        self.assertNotIn("psychotic features", impression)
        markdown = packet_markdown(build_doctor_packet(session))
        self.assertIn("Deferred / not assessed:", markdown)
        self.assertNotIn("None of 5", markdown)

    def test_remission_toggle_preserves_bipolar_identity_and_review_history(self):
        from tests.test_remission_extensions import review
        source = configured(mania_session(REM01="MOSTLY_USUAL", REM02="A few months"), {})
        review(source, "Bipolar I")
        self.assertIn("in full remission", source.mood_assessment()["diagnosis_label"])
        off = configured(source, {"remission": False})
        report = off.mood_assessment()
        self.assertEqual(report["primary"], "Bipolar I")
        self.assertEqual(report["remission_assessment"]["status"], "deferred")
        self.assertNotIn("remission", report["diagnosis_label"])
        self.assertNotEqual(report["episode_classification"]["temporal_status"], "current")
        self.assertFalse({"REM01", "REM02"} & set(off.required_ids()))
        self.assertEqual(off.causality_reviews, source.causality_reviews)
        restored_on = configured(off, {"remission": True})
        self.assertIn("in full remission", restored_on.mood_assessment()["diagnosis_label"])

    def test_disabled_psychotic_specifier_does_not_clear_core_psychosis_hold(self):
        source = mdd_session(E04="NO", P01="PRESENT", P02="NO", P03="YES", P05=14, P06="ABSENT")
        psychosis_review(source, decision="BETTER_EXPLANATION")
        off = configured(source, {"psychotic_features": False})
        self.assertEqual(off.mood_assessment()["primary"], source.mood_assessment()["primary"])
        self.assertEqual(off.mood_assessment()["primary"], "Psychosis review")
        self.assertIn("P05", off.required_ids())
        self.assertIsNone(off.mood_assessment()["psychosis_timing"]["mood_congruence"])

    def test_missing_specifiers_do_not_reduce_core_coverage_and_disabled_denominator_is_empty(self):
        source = mdd_session(E04="NO")
        for policy in registry().values():
            for qid in policy["additional_question_ids"]:
                source.answers.pop(qid, None)
        on = configured(source, {})
        before = on.assessment_coverage()
        self.assertEqual(before["core"]["percentage"], 100)
        self.assertEqual(before["specifiers"]["status"], "incomplete")
        off = configured(source, {key: False for key in registry()})
        coverage = off.assessment_coverage()
        self.assertEqual(coverage["core"], before["core"])
        self.assertEqual(coverage["specifiers"]["required"], 0)
        self.assertIsNone(coverage["specifiers"]["percentage"])
        self.assertEqual(coverage["specifiers"]["status"], "not_applicable")
        self.assertIsNone(off.next_question_id())
        self.assertEqual(progress_payload(off)["assessment_coverage"], coverage)
        bipolar = configured(assessed_session(), {"mixed_features": False, "anxious_distress": False})
        self.assertIn("MX02_DEP", bipolar.required_ids())
        self.assertEqual(bipolar.mood_assessment()["primary"], "Complete bipolar assessment")

    def test_configuration_round_trips_and_new_defaults_only_affect_new_sessions(self):
        with patch.dict("os.environ", {"MOOD_SPECIFIER_OVERRIDES": json.dumps({"anxious_distress": False})}):
            session = get_or_create(None)
            SESSIONS.pop(session.id)
            session.store_normalized_answer("M00", normalized="Feeling low", raw="Feeling low")
            record = _record(session)
            before = session.required_ids()
        with patch.dict("os.environ", {"MOOD_SPECIFIER_OVERRIDES": json.dumps({"mixed_features": False})}):
            restored = session_from_record(record)
            self.assertEqual(restored.assessment_config, session.assessment_config)
            self.assertEqual(restored.required_ids(), before)
            db_record = _intake_row({"id": session.id, "answers": record["answers"], "clinician_meta": record["clinician_meta"]})
            self.assertEqual(session_from_record(db_record).assessment_config, session.assessment_config)
            fresh = get_or_create(None)
            SESSIONS.pop(fresh.id)
            self.assertTrue(fresh.assessment_config["specifiers"]["anxious_distress"]["enabled"])
            self.assertFalse(fresh.assessment_config["specifiers"]["mixed_features"]["enabled"])

    def test_missing_historical_config_uses_compatibility_profile_not_deployment_defaults(self):
        source = mdd_session(E04="NO")
        for version in (CURRENT_MOOD_ROUTE, PMDD_EXCLUSIONS_ROUTE):
            record = _record(source)
            record.pop("assessment_config")
            record["clinician_meta"].pop("assessment_config")
            record["clinician_meta"]["mood_route_version"] = version
            with patch.dict("os.environ", {"MOOD_SPECIFIER_OVERRIDES": '{"anxious_distress":false}'}):
                restored = session_from_record(record)
                self.assertTrue(restored.assessment_config["specifiers"]["anxious_distress"]["enabled"])
                self.assertEqual(restored.mood_route_version, version)
                if version != CURRENT_MOOD_ROUTE:
                    with self.assertRaises(ValueError):
                        make_config(version, {"anxious_distress": False})

    def test_saved_configuration_is_validated_without_filling_or_resetting_flags(self):
        config = make_config(CURRENT_MOOD_ROUTE)
        for change in (lambda c: c["specifiers"].pop("anxious_distress"),
                       lambda c: c["specifiers"]["mixed_features"].update(enabled="false"),
                       lambda c: c.update(schema_version="unknown"),
                       lambda c: c["specifiers"]["anxious_distress"]["additional_question_ids"].append("NEW_QUESTION")):
            malformed = deepcopy(config)
            change(malformed)
            with self.assertRaises(ValueError):
                validate_config(malformed, CURRENT_MOOD_ROUTE)
        record = _record(mdd_session())
        record["assessment_config"] = None
        with self.assertRaises(ValueError):
            session_from_record(record)
        with patch("karma.notes.resolve_session", side_effect=ValueError("invalid saved policy")):
            with self.assertRaises(ValueError):
                get_or_create("invalid-saved-session")
        self.assertNotIn("invalid-saved-session", SESSIONS)

    def test_clinician_narrative_cannot_reintroduce_deferred_findings_or_work(self):
        ctx = {"assessment_config": make_config(CURRENT_MOOD_ROUTE, {key: False for key in registry()})}
        for prose in ({"lead": "MDD with mixed features"}, {"lead": "Bipolar I in full remission"},
                      {"lead": "Anxious distress is supported."},
                      {"lead": "There is no anxious distress."},
                      {"still_missing": ["A01_DEP is unanswered"]},
                      {"still_missing": ["Assess anxious distress"]}):
            self.assertTrue(_rationale_conflicts(prose, ctx))
        self.assertEqual(_rationale_conflicts({"lead": "Optional assessments are deferred."}, ctx), [])


class SpecifierControlApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_core_psychosis_review_remains_available_when_specifier_is_deferred(self):
        source = mdd_session(E04="NO", P01="PRESENT", P02="NO", P03="YES", P05=14, P06="ABSENT")
        psychosis_review(source, decision="BETTER_EXPLANATION")
        session = configured(source, {"psychotic_features": False})
        answers = deepcopy(session.answers)
        user = SimpleNamespace(id="doctor", name="Doctor", role="clinician")
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=user), \
             patch("karma.app._load_session", return_value=session), patch("karma.db.db_available", return_value=False), \
             patch("karma.notes._use_file_store", return_value=True), patch("karma.notes.STORE", Path(directory) / "notes.json"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post(f"/api/clinician/session/{session.id}/psychosis-review", json={
                    "decision": "NO_BETTER_EXPLANATION", "rationale": "Reviewed competing explanations", "evidence_hash": evidence_hash(session.answers)})
                self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(session.mood_assessment()["primary"], "MDD")
        self.assertEqual(session.mood_assessment()["psychotic_features"]["status"], "deferred")
        self.assertEqual(session.answers, answers)

    async def test_deferred_reviews_are_rejected_without_erasing_saved_reviews(self):
        session = configured(supported_depression(), {key: False for key in registry()})
        original = deepcopy(session.causality_reviews)
        user = SimpleNamespace(id="doctor", name="Doctor", role="clinician")
        with patch("karma.app.require_staff", return_value=user), patch("karma.app._load_session", return_value=session):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                for endpoint, body in (
                    ("mdd-context-specifier-review", {"specifier": "seasonal_pattern", "decision": "CONFIRM", "rationale": "Reviewed"}),
                    ("mdd-context-specifier-review", {"specifier": "peripartum_onset", "decision": "CONFIRM", "rationale": "Reviewed"}),
                    ("psychosis-congruence", {"finding": "MOOD_CONGRUENT", "rationale": "Reviewed"}),
                    ("bipolar-remission-review", {"decision": "FULL", "rationale": "Reviewed"}),
                ):
                    response = await client.post(f"/api/clinician/session/{session.id}/{endpoint}", json=body)
                    self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(session.causality_reviews, original)

    async def test_disabled_default_live_route_survives_resume_and_preserves_primary(self):
        from tests import test_live_pathway_api as live
        with patch.dict("os.environ", {"MOOD_SPECIFIER_OVERRIDES": json.dumps({key: False for key in registry()})}):
            result = await live.LivePathwayApiTests().run_interview(
                live.interview_values(MX02_DEP="YES"), "Bipolar II", resume_on_question="MX02_DEP")
        asked = {step["id"] for step in result["steps"]}
        self.assertIn("MX02_DEP", asked)
        forbidden = set().union(*(set(p["additional_question_ids"]) for p in registry().values()))
        self.assertFalse(forbidden & asked)
        for view in (result["report"], result["record_cds"], result["packet"]):
            self.assertTrue(all(f["status"] == "deferred" for f in view["specifier_assessments"].values()))
            self.assertEqual(view["assessment_coverage"]["core"]["percentage"], 100)
            self.assertIsNone(view["assessment_coverage"]["specifiers"]["percentage"])


if __name__ == "__main__":
    unittest.main()
