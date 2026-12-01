"""PDD attachment reuses an explicitly linked depressive episode assessment."""
from copy import deepcopy
import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.chronic_features import parse_form_reply, serialize_form
from karma.clinical import cds_from_session
from karma.interviewer import _normalize_current_only
from karma.mixed_features import pdd_period_hash, pdd_relation
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, DIAGNOSTIC_BOUNDARY_ROUTE, get_question_spec
from karma.normalizer import parse_normalize_payload
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet
from karma.specifier_config import make_config
from tests.test_anxious_distress_pdd import pdd_anxiety_session
from tests.test_mixed_features_integration import mixed_answers


def link_period(session, relation):
    form = session.answer_form("MX01_DEP")
    text = serialize_form(form, {f["id"]: relation if f["id"] == "relation" else "YES" for f in form["fields"]})
    parsed = parse_form_reply(form, text)
    session.store_normalized_answer("MX01_DEP", normalized=parsed["normalized"], evidence=parsed["evidence"],
        raw=text, mixed_pdd_period=parsed["mixed_pdd_period"])
    return text


def unlinked_session():
    session = pdd_anxiety_session(True)
    session.store_normalized_answer("PDD04", normalized="UNSURE")
    return session


def episode_session():
    session = unlinked_session()
    # Existing episode evidence predates enabling the new attachment scope.
    session.assessment_config = make_config(DIAGNOSTIC_BOUNDARY_ROUTE)
    mixed_answers(session, ("B05", "B06", "B08"), pattern="NO")
    session.assessment_config = make_config(CURRENT_MOOD_ROUTE)
    return session


class PddMixedFeaturesTests(unittest.TestCase):
    def test_shared_episode_finding_requires_explicit_chronic_relationship(self):
        session = episode_session()
        before = session.mood_assessment()
        original = deepcopy(session.answers["MX01_DEP"])
        self.assertEqual(before["pdd_assessment"]["specifiers"]["mixed_features"]["status"], "relevant_period_unresolved")
        link_period(session, "YES")
        report = session.mood_assessment()
        finding = report["pdd_assessment"]["specifiers"]["mixed_features"]
        self.assertEqual(finding["status"], "requires_clinician_review")
        self.assertEqual(finding["criteria_status"], "supported")
        self.assertEqual(finding["confirmed_count"], report["mixed_features"]["confirmed_count"])
        self.assertEqual(finding["attachment_scope"], "relevant_depressive_episode")
        self.assertFalse(finding["standard_pdd_specifier"])
        self.assertEqual(finding["attachment_type"], "client_package_episode_finding")
        self.assertEqual(report["primary"], before["primary"])
        self.assertEqual(report["criteria"], before["criteria"])
        self.assertEqual(session.answers["MX01_DEP"]["value"], original["value"])
        self.assertEqual(session.answers["MX01_DEP"]["evidence"], original["evidence"])
        restored = session_from_record(_record(session))
        for view in (restored.mood_assessment(), cds_from_session(restored), build_doctor_packet(restored)):
            row = next(a for a in view["disorder_specifiers"]["PDD"]["assessments"] if a["id"] == "mixed_features")
            self.assertEqual(row["status"], "requires_clinician_review")
            self.assertFalse(row["diagnosis_confirmed"])

    def test_disabled_and_frozen_policy_skip_attachment_and_question_fields(self):
        session = unlinked_session()
        baseline = session.mood_assessment()["primary"]
        for config in (make_config(DIAGNOSTIC_BOUNDARY_ROUTE), make_config(CURRENT_MOOD_ROUTE, {"mixed_features": False})):
            session.assessment_config = config
            self.assertIsNone(session.answer_form("MX01_DEP"))
            self.assertNotIn("mixed_features", session.mood_assessment()["pdd_assessment"].get("specifiers", {}))
            self.assertEqual(session.mood_assessment()["primary"], baseline)

    def test_no_relevant_episode_does_not_convert_chronic_symptoms_into_mixed_count(self):
        session = pdd_anxiety_session(False)
        finding = session.mood_assessment()["pdd_assessment"]["specifiers"]["mixed_features"]
        self.assertEqual(finding["status"], "relevant_episode_not_identified")
        self.assertIsNone(session.answer_form("MX01_DEP"))
        self.assertEqual(finding["confirmed_count"], 0)

    def test_outside_or_unknown_relationship_cannot_attach_positive_episode(self):
        for relation, expected in (("NO", "not_applicable"), ("UNSURE", "relevant_period_unresolved")):
            session = episode_session()
            link_period(session, relation)
            report = session.mood_assessment()
            self.assertEqual(report["mixed_features"]["status"], "supported")
            self.assertEqual(report["pdd_assessment"]["specifiers"]["mixed_features"]["status"], expected)

    def test_episode_correction_invalidates_link_without_erasing_evidence(self):
        session = unlinked_session()
        link_period(session, "YES")
        original = deepcopy(session.answers["MX01_DEP"])
        session.store_normalized_answer("D21", normalized="PAST", evidence="Earlier episode")
        self.assertNotEqual(original["mixed_pdd_context_hash"], pdd_period_hash(session.answers))
        self.assertEqual(pdd_relation(session.answers)["value"], "UNSURE")
        self.assertEqual(session.answers["MX01_DEP"], original)

    def test_vague_reply_cannot_supply_temporal_relationship(self):
        session = unlinked_session()
        form = session.answer_form("MX01_DEP")
        spec = get_question_spec("MX01_DEP").model_copy(update={"metadata": {"period_form": form}})
        result = parse_normalize_payload(spec, {"mixed_pdd_findings": {"relation": {"value": "YES", "evidence": "Yes"}}}, "Yes")
        self.assertEqual(result["mixed_pdd_period"]["value"], "UNSURE")

    def test_model_cannot_turn_outside_episode_quote_into_positive_link(self):
        session = unlinked_session()
        spec = get_question_spec("MX01_DEP").model_copy(update={"metadata": {"period_form": session.answer_form("MX01_DEP")}})
        quote = "The particular depressive episode occurred outside the longer-term low-mood pattern."
        result = parse_normalize_payload(spec, {"mixed_pdd_findings": {"relation": {"value": "YES", "evidence": quote}}}, quote)
        self.assertEqual(result["mixed_pdd_period"]["value"], "UNSURE")

    def test_existing_current_episode_course_reuses_link_without_extra_question(self):
        session = pdd_anxiety_session(True)
        self.assertEqual(pdd_relation(session.answers)["source_question_id"], "PDD04")
        self.assertIsNone(session.answer_form("MX01_DEP"))
        self.assertNotIn("mixed_pdd_period", session.answers.get("MX01_DEP", {}))
        route = session.required_ids()
        self.assertLess(route.index("E04"), route.index("PDD04"))
        self.assertLess(route.index("PDD04"), route.index("MX01_DEP"))


class PddMixedFeaturesApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_linked_pdd_episode_through_live_path_and_resume(self):
        from tests import test_live_pathway_api as live
        values = live.interview_values(B01="NO", B26="NO", PDD01="YES", PDD02="3 years",
            PDD03="UP_TO_TWO_MONTHS", PDD04="PERSISTENT_MDE", AGE01=30,
            MX01_DEP="YES", MX02_DEP="NO", MX_B05_DEP="PRESENT", MX_B06_DEP="PRESENT", MX_B08_DEP="PRESENT")
        values["__chronic"] = {"energy": "PRESENT", "sleep": "PRESENT"}
        values["__chronic_impact"] = {"functioning": "MAJOR_DISRUPTION", "distress": "NO"}
        values["__mixed_pdd_relation"] = "YES"
        result = await live.LivePathwayApiTests().run_interview(values, "MDD", patient_age=30, resume_on_question="MX01_DEP")
        self.assertTrue(result["resumed"])
        for view in (result["report"], result["record_cds"], result["packet"]):
            finding = next(a for a in view["disorder_specifiers"]["PDD"]["assessments"] if a["id"] == "mixed_features")
            self.assertEqual(finding["status"], "supported")
            self.assertEqual(finding["chronic_period_relation"]["value"], "YES")
            self.assertEqual(finding["chronic_period_relation"]["source_question_id"], "PDD04")
        values["PDD04"] = "UNSURE"
        result = await live.LivePathwayApiTests().run_interview(values, "MDD", patient_age=30, resume_on_question="MX01_DEP")
        for view in (result["report"], result["record_cds"], result["packet"]):
            finding = next(a for a in view["disorder_specifiers"]["PDD"]["assessments"] if a["id"] == "mixed_features")
            self.assertEqual(finding["status"], "requires_clinician_review")
            self.assertEqual(finding["criteria_status"], "supported")
            self.assertEqual(finding["chronic_period_relation"]["value"], "YES")
            self.assertNotIn("source_question_id", finding["chronic_period_relation"])

    async def test_existing_form_buttons_normalize_without_model(self):
        session = unlinked_session()
        session.current_qid = "MX01_DEP"
        form = session.answer_form("MX01_DEP")
        text = serialize_form(form, {f["id"]: "YES" for f in form["fields"]})
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Buttons normalize locally"))
        await _normalize_current_only(client, session, text)
        client.chat_json.assert_not_called()
        self.assertEqual(pdd_relation(session.answers)["value"], "YES")
