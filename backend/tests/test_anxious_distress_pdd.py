"""The existing five anxiety items, independently scoped to the PDD pattern."""
from copy import deepcopy
from itertools import product
import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.anxious_distress import chronic_answered, chronic_hash, derive_anxious_distress
from karma.chronic_features import parse_form_reply, serialize_form
from karma.clinical import cds_from_session
from karma.interviewer import _normalize_current_only
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, DIAGNOSTIC_BOUNDARY_ROUTE, get_question_spec
from karma.normalizer import parse_normalize_payload
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from karma.session import Session
from karma.specifier_config import make_config
from tests.test_chronic_course import course_session, answer_course
from tests.test_chronic_features import answer_shared
from tests.test_chronic_impact import answer_impact


def pdd_anxiety_session(full=False):
    old = course_session(full)
    for qid, findings in (("D03", {"energy": "PRESENT"}), ("D04", {"sleep": "PRESENT"}), ("D10", {}), ("D12", {}), ("D14", {})):
        answer_shared(old, qid, "PRESENT" if full or qid in {"D03", "D04"} else "ABSENT", **findings)
    old.store_normalized_answer("PDD03", normalized="UP_TO_TWO_MONTHS", raw="Two months or less", evidence="Two months or less")
    answer_impact(old, "F07", "CLEAR_BUT_MANAGEABLE", "MAJOR_DISRUPTION")
    answer_impact(old, "F08", "NO", "NO")
    answer_course(old, "PERSISTENT_MDE" if full else "PURE_DYSTHYMIC")
    return Session(answers=deepcopy(old.answers), mood_route_version=CURRENT_MOOD_ROUTE, patient_age=30)


def answer_anxiety(session, qid, chronic, episode="ABSENT"):
    form = session.answer_form(qid)
    text = serialize_form(form, {field["id"]: chronic if field["id"] == "chronic" else episode for field in form["fields"]})
    parsed = parse_form_reply(form, text)
    session.store_normalized_answer(qid, normalized=parsed["normalized"], evidence=parsed["evidence"], raw=text,
        anxious_chronic=parsed["anxious_chronic"], asked=form["question"])


class PddAnxiousDistressTests(unittest.TestCase):
    def test_all_1024_chronic_states_share_threshold_without_episode_leakage(self):
        source = pdd_anxiety_session().answers
        context = chronic_hash(source)
        for states in product(("PRESENT", "ABSENT", "UNCERTAIN", None), repeat=5):
            answers = deepcopy(source)
            for i, value in enumerate(states, 1):
                answers[f"A0{i}_DEP"] = {"value": "PRESENT", "anxious_chronic_context_hash": context,
                    "anxious_chronic": {"value": value, "evidence": "Longer-term pattern, most days"} if value else {}}
            finding = derive_anxious_distress(answers, {"type": "chronic_depression", "temporal_status": "assessed_chronic_period"}, chronic=True)
            present, possible = states.count("PRESENT"), 5 - states.count("ABSENT")
            self.assertEqual(finding["confirmed_count"], present)
            self.assertEqual(finding["status"], "supported" if present >= 2 else "insufficient_evidence" if possible >= 2 else "not_supported")

    def test_chronic_only_answers_preserve_episode_answers_and_primary(self):
        session = pdd_anxiety_session()
        before = session.mood_assessment()
        original = deepcopy(session.answers["A01_DEP"])
        for i in range(1, 6):
            answer_anxiety(session, f"A0{i}_DEP", "PRESENT" if i <= 2 else "ABSENT")
        report = session.mood_assessment()
        self.assertEqual(report["primary"], before["primary"])
        self.assertEqual(report["criteria"]["major_depressive_episode"], before["criteria"]["major_depressive_episode"])
        self.assertEqual(session.answers["A01_DEP"]["value"], original["value"])
        self.assertEqual(session.answers["A01_DEP"].get("evidence"), original.get("evidence"))
        finding = report["pdd_assessment"]["specifiers"]["anxious_distress"]
        self.assertEqual(finding["status"], "supported")
        self.assertEqual(finding["episode_scope"], "chronic_depression")
        self.assertFalse(report["pdd_assessment"]["diagnosis_confirmed"])
        self.assertNotIn("PDD_specific_specifiers", {row["id"] for row in report["pdd_assessment"]["deferred_assessments"]})
        self.assertNotIn("anxious_distress", {row["id"] for row in report["pdd_assessment"]["deferred_assessments"]})
        self.assertNotIn("with anxious distress", report["diagnosis_label"])
        restored = session_from_record(_record(session))
        self.assertEqual(restored.answers["A01_DEP"]["anxious_chronic"], session.answers["A01_DEP"]["anxious_chronic"])
        for view in (restored.mood_assessment(), cds_from_session(restored), build_doctor_packet(restored)):
            self.assertEqual(view["disorder_specifiers"]["PDD"]["assessments"][0]["status"], "supported")
        self.assertIn("chronic_depression", packet_markdown(build_doctor_packet(restored)))

    def test_episode_and_chronic_fields_are_independent_in_same_turn(self):
        session = pdd_anxiety_session(True)
        session.answers.pop("A01_DEP", None)
        form = session.answer_form("A01_DEP")
        self.assertEqual({f["id"] for f in form["fields"]}, {"episode", "chronic"})
        answer_anxiety(session, "A01_DEP", "PRESENT", episode="ABSENT")
        self.assertEqual(session.answers["A01_DEP"]["value"], "ABSENT")
        self.assertEqual(session.answers["A01_DEP"]["anxious_chronic"]["value"], "PRESENT")
        self.assertIsNone(session.answer_form("A01_DEP"))

    def test_legacy_policy_and_disabled_flag_do_not_add_chronic_questions(self):
        session = pdd_anxiety_session()
        session.assessment_config = make_config(DIAGNOSTIC_BOUNDARY_ROUTE)
        self.assertIsNone(session.answer_form("A01_DEP"))
        self.assertNotIn("specifiers", session.mood_assessment()["pdd_assessment"])
        session.assessment_config = make_config(CURRENT_MOOD_ROUTE, {"anxious_distress": False})
        self.assertIsNone(session.answer_form("A01_DEP"))
        self.assertNotIn("A01_DEP", session.required_ids())

    def test_unknown_frequency_or_worry_attribution_cannot_establish_chronic_item(self):
        session = pdd_anxiety_session()
        for qid, quote in (("A01_DEP", "During the longer-term pattern I felt tense"),
                           ("A05_DEP", "During the longer-term pattern on most days I could not concentrate")):
            spec = get_question_spec(qid).model_copy(update={"metadata": {"period_form": session.answer_form(qid)}})
            result = parse_normalize_payload(spec, {"anxious_findings": {"chronic": {"value": "PRESENT", "evidence": quote}}}, quote)
            self.assertEqual(result["anxious_chronic"]["value"], "UNCERTAIN")

    def test_changed_chronic_anchor_invalidates_chronic_evidence_only(self):
        session = pdd_anxiety_session()
        answer_anxiety(session, "A01_DEP", "PRESENT")
        before = deepcopy(session.answers["A01_DEP"])
        session.store_normalized_answer("PDD02", normalized="4 years", raw="4 years", evidence="4 years")
        self.assertFalse(chronic_answered(session.answers, "A01_DEP"))
        self.assertEqual(session.answers["A01_DEP"], before)


class PddAnxiousDistressApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_form_normalization_uses_existing_question_without_model_for_buttons(self):
        session = pdd_anxiety_session(True)
        session.answers.pop("A01_DEP", None)
        session.current_qid = "A01_DEP"
        text = serialize_form(session.answer_form("A01_DEP"), {"episode": "ABSENT", "chronic": "PRESENT"})
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Buttons normalize locally"))
        await _normalize_current_only(client, session, text)
        client.chat_json.assert_not_called()
        self.assertEqual(session.answers["A01_DEP"]["value"], "ABSENT")
        self.assertEqual(session.answers["A01_DEP"]["anxious_chronic"]["value"], "PRESENT")

    async def test_pdd_only_anxiety_through_live_path_and_resume(self):
        from tests import test_live_pathway_api as live
        values = live.interview_values(B01="NO", B26="NO", D01="ABSENT", D02="ABSENT", PDD01="YES", PDD02="3 years",
            PDD03="UP_TO_TWO_MONTHS", PDD04="PURE_DYSTHYMIC", F07="NONE_OR_MINIMAL", F08="NO", AGE01=30)
        values["__chronic"] = {"energy": "PRESENT", "sleep": "PRESENT"}
        values["__chronic_impact"] = {"functioning": "MAJOR_DISRUPTION", "distress": "NO"}
        values["__chronic_anxiety"] = {"A01_DEP": "PRESENT", "A02_DEP": "PRESENT"}
        result = await live.LivePathwayApiTests().run_interview(values, "Criteria not established", patient_age=30, resume_on_question="A01_DEP")
        self.assertTrue(result["resumed"])
        finding = result["report"]["pdd_assessment"]["specifiers"]["anxious_distress"]
        self.assertEqual(finding["status"], "supported")
        self.assertEqual(finding["confirmed_count"], 2)
        self.assertFalse(result["report"]["pdd_assessment"]["diagnosis_confirmed"])


if __name__ == "__main__":
    unittest.main()
