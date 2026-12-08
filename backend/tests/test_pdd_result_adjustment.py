import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.adjustment import question_route, current
from karma.chronic_features import period_answer_form, serialize_form, parse_form_reply
from karma.clinical import cds_from_session
from karma.interviewer import resume_session
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PDD_COURSE_ROUTE, get_question_spec, is_answered
from karma.normalizer import normalize_answer, parse_normalize_payload, build_normalize_json_schema
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from tests.test_chronic_course import course_session, answer_course
from tests.test_chronic_features import answer_shared
from tests.test_chronic_impact import answer_impact


def onset_values(**changes):
    return {"stressor":"Job loss", "stressor_start":"2024-01-01", "symptom_start":"2024-02-01",
        "onset":"WITHIN_THREE_MONTHS","scope":"EPISODE",**changes}


def answer_stressor(s,qid,**selections):
    form = period_answer_form(qid,s.answers,s.mood_route_version,s.patient_age)
    text = serialize_form(form,selections)
    result = parse_form_reply(form,text)
    s.store_normalized_answer(qid,normalized=result["normalized"],evidence=result["evidence"],raw=text,
        asked=form["question"],adjustment_details=result["adjustment_details"])
    return text


def stressor_session(full=False):
    s = course_session(full)
    s.store_normalized_answer("ST01",normalized="YES",evidence="Yes",raw="Yes")
    return s


class PddResultTests(unittest.TestCase):
    def test_existing_bipolar_psychosis_and_secondary_routes_remain_visible(self):
        from tests.test_episode_causality_psychosis import assessed_session, causal_review
        bipolar = assessed_session()
        bipolar.mood_route_version = CURRENT_MOOD_ROUTE
        psychosis = course_session()
        for qid,value in (("P01","PRESENT"),("P02","NO"),("P03","YES"),("P05",14)):
            psychosis.store_normalized_answer(qid,normalized=value)
        secondary = course_session()
        secondary.store_normalized_answer("MED01_DEP",normalized="YES")
        causal_review(secondary,"assessed_depression","medication","LIKELY")
        for session,pathway in ((bipolar,"bipolar"),(psychosis,"psychosis"),(secondary,"secondary")):
            with self.subTest(pathway=pathway):
                pdd = session.mood_assessment()["pdd_assessment"]
                self.assertTrue(any(r["pathway"] == pathway for r in pdd["alternative_routes"]))
                self.assertEqual(pdd["status"],"insufficient_information" if pathway=="secondary" else "alternative_pathway_review")
                self.assertFalse(pdd["diagnosis_confirmed"])

    def test_candidate_has_criterion_timeline_course_and_pending_exclusions(self):
        s = course_session(False)
        for qid,values in (("D03",{"energy":"PRESENT"}),("D04",{"sleep":"PRESENT"}),
                            ("D10",{}),("D12",{}),("D14",{})):
            answer_shared(s,qid,"PRESENT" if qid in {"D03","D04"} else "ABSENT",**values)
        s.store_normalized_answer("PDD03",normalized="UP_TO_TWO_MONTHS",raw="Two months or less",evidence="Two months or less")
        answer_impact(s,"F07","CLEAR_BUT_MANAGEABLE","MAJOR_DISRUPTION")
        answer_impact(s,"F08","NO","NO")
        answer_course(s,"PURE_DYSTHYMIC")
        report = s.mood_assessment()
        pdd = report["pdd_assessment"]
        self.assertEqual(pdd["status"],"candidate_requires_clinician_review")
        self.assertTrue(pdd["core_criteria_met"])
        self.assertFalse(pdd["diagnosis_confirmed"])
        self.assertIsNone(pdd["code"])
        states = {row["id"]:row["state"] for row in pdd["criteria"]}
        self.assertEqual(states["causal_exclusions"],"unresolved")
        self.assertEqual(states["psychosis_exclusion"],"unresolved")
        self.assertEqual(pdd["timeline"]["duration"]["reported_timeline"],"3 years")
        self.assertEqual(pdd["clinician_review_status"],"pending")
        self.assertEqual({r["state"] for r in pdd["deferred_assessments"]},{"not_assessed"})
        self.assertNotIn("PDD",report["diagnosis_label"])

    def test_primary_route_can_reach_candidate_without_course_subtype(self):
        s = course_session(False)
        s.mood_route_version = CURRENT_MOOD_ROUTE
        for qid, values in (("D03", {"energy": "PRESENT"}), ("D04", {"sleep": "PRESENT"}),
                            ("D10", {}), ("D12", {}), ("D14", {})):
            answer_shared(s, qid, "PRESENT" if values else "ABSENT", **values)
        s.store_normalized_answer("PDD03", normalized="UP_TO_TWO_MONTHS", raw="Two months or less")
        answer_impact(s, "F07", "CLEAR_BUT_MANAGEABLE", "MAJOR_DISRUPTION")
        answer_impact(s, "F08", "NO", "NO")
        pdd = s.mood_assessment()["pdd_assessment"]
        self.assertTrue(pdd["core_criteria_met"])
        self.assertEqual(pdd["status"], "candidate_requires_clinician_review")
        self.assertEqual(pdd["course_pattern"]["status"], "unresolved")
        self.assertFalse(pdd["diagnosis_confirmed"])
        self.assertIn("PDD04", s.required_ids())
        self.assertTrue(any("PDD04" in text for text in pdd["missing_information"]))
        states = {row["id"]: row["state"] for row in pdd["criteria"]}
        self.assertEqual(states["causal_exclusions"], "unresolved")
        self.assertEqual(states["psychosis_exclusion"], "unresolved")
        for qid, value in (("P01", "PRESENT"), ("P02", "NO"), ("P03", "YES"), ("P05", 14)):
            s.store_normalized_answer(qid, normalized=value)
        self.assertEqual(s.mood_assessment()["pdd_assessment"]["status"], "alternative_pathway_review")

    def test_complete_interview_does_not_clear_unknown_pdd_findings(self):
        s = course_session(False)
        s.store_normalized_answer("PDD03",normalized="UNSURE",raw="Not sure")
        answer_course(s,"UNSURE")
        self.assertIsNone(s.next_question_id())
        self.assertEqual(s.coverage_pct(),100)
        pdd = s.mood_assessment()["pdd_assessment"]
        self.assertTrue(pdd["interview_complete"])
        self.assertEqual(pdd["status"],"insufficient_information")
        self.assertFalse(pdd["diagnostically_complete"])
        self.assertTrue(pdd["missing_information"])

    def test_negative_core_is_distinct_from_not_assessed_or_unknown(self):
        s = course_session()
        s.store_normalized_answer("PDD01",normalized="NO",raw="No")
        pdd = s.mood_assessment()["pdd_assessment"]
        self.assertEqual(pdd["status"],"criteria_not_supported_for_assessed_period")
        self.assertEqual(pdd["criteria"][0]["state"],"not_met")
        self.assertFalse(pdd["missing_information"])
        self.assertTrue(any(r["pathway"] == "MDD" for r in pdd["alternative_routes"]))
        s.mood_route_version = PDD_COURSE_ROUTE
        self.assertEqual(s.mood_assessment()["pdd_assessment"]["status"],"not_assessed")

    def test_exclusion_evidence_does_not_silently_clear_chronic_scope(self):
        s = course_session()
        pdd = s.mood_assessment()["pdd_assessment"]
        exclusion = next(r for r in pdd["criteria"] if r["id"] == "causal_exclusions")
        self.assertEqual(exclusion["state"],"unresolved")
        self.assertTrue(exclusion["supporting_episode_evidence"])


class AdjustmentTests(unittest.TestCase):
    def test_one_gate_then_two_or_three_followups_and_old_route_unchanged(self):
        s = course_session(False)
        for gate in ("NO","UNSURE"):
            s.store_normalized_answer("ST01",normalized=gate,raw=gate)
            self.assertEqual(question_route(s.answers),["ST01"])
        s.store_normalized_answer("ST01",normalized="YES",raw="Yes")
        self.assertEqual(question_route(s.answers),["ST01","ST02","ST03"])
        answer_stressor(s,"ST02",**onset_values())
        s.store_normalized_answer("ST03",normalized="YES",raw="Yes")
        self.assertNotIn("ST04",question_route(s.answers))
        s.store_normalized_answer("ST03",normalized="NO",raw="No")
        self.assertEqual(question_route(s.answers),["ST01","ST02","ST03","ST04"])
        s.mood_route_version = PDD_COURSE_ROUTE
        self.assertFalse(set(question_route(s.answers)) & set(s.required_ids()))

    def test_scope_options_match_the_previously_established_pattern(self):
        s = stressor_session()
        form = period_answer_form("ST02",s.answers,CURRENT_MOOD_ROUTE,30)
        self.assertIn("CHRONIC",{o["value"] for o in form["fields"][-1]["options"]})
        s.store_normalized_answer("PDD01",normalized="NO",raw="No")
        form = period_answer_form("ST02",s.answers,CURRENT_MOOD_ROUTE,30)
        self.assertEqual({o["value"] for o in form["fields"][-1]["options"]},{"EPISODE","UNSURE"})

    def test_stressor_alone_does_not_create_adjustment_alternative(self):
        s = stressor_session()
        report = s.mood_assessment()
        self.assertEqual(report["adjustment_assessment"]["status"],"unresolved")
        self.assertFalse(any(r["diagnosis"] == "Adjustment disorder" for r in report["differential"]))
        self.assertEqual(report["pdd_assessment"]["alternative_reviews"][0]["route_ready"],False)

    def test_timing_impact_and_ongoing_reaction_support_review_only(self):
        s = stressor_session()
        answer_stressor(s,"ST02",**onset_values())
        s.store_normalized_answer("ST03",normalized="YES",raw="Yes")
        report = s.mood_assessment()
        adjustment = report["adjustment_assessment"]
        self.assertEqual(adjustment["status"],"possible_adjustment_requires_clinician_review")
        self.assertTrue(adjustment["attributed_impairment"])
        self.assertEqual(adjustment["no_better_explanation"],"requires_clinician_review")
        self.assertFalse(adjustment["criteria_established"])
        self.assertIsNone(adjustment["code"])
        self.assertEqual(report["primary"],"Criteria not established")

    def test_preexisting_late_or_conflicting_onset_cannot_support_adjustment(self):
        for onset,start,status in (("PREDATED","2023-01-01","not_supported"),
                                  ("AFTER_THREE_MONTHS","2025-01-01","not_supported"),
                                  ("WITHIN_THREE_MONTHS","2023-01-01","unresolved")):
            s = stressor_session()
            answer_stressor(s,"ST02",**onset_values(onset=onset,symptom_start=start))
            s.store_normalized_answer("ST03",normalized="YES",raw="Yes")
            self.assertEqual(s.mood_assessment()["adjustment_assessment"]["status"],status)

    def test_three_month_calendar_boundary_and_future_dates(self):
        for symptom,status in (("2024-04-01","possible_adjustment_requires_clinician_review"),
                               ("2024-04-02","unresolved"),("2099-01-01","unresolved")):
            s = stressor_session()
            answer_stressor(s,"ST02",**onset_values(symptom_start=symptom))
            s.store_normalized_answer("ST03",normalized="YES",raw="Yes")
            self.assertEqual(s.mood_assessment()["adjustment_assessment"]["status"],status)
        s = stressor_session()
        answer_stressor(s,"ST02",**onset_values(stressor_start="9999-12-01",symptom_start="9999-12-31"))
        self.assertEqual(s.mood_assessment()["adjustment_assessment"]["status"],"unresolved")

    def test_ended_stressor_requires_persistence_and_retains_exact_dates(self):
        for persistence,status in (("WITHIN_SIX_MONTHS","possible_adjustment_requires_clinician_review"),
                                   ("OVER_SIX_MONTHS","not_supported"),("UNSURE","unresolved")):
            s = stressor_session()
            answer_stressor(s,"ST02",**onset_values())
            s.store_normalized_answer("ST03",normalized="NO",raw="No")
            self.assertEqual(s.mood_assessment()["adjustment_assessment"]["status"],"unresolved")
            text = answer_stressor(s,"ST04",ended="2025-01-01",persistence=persistence)
            adjustment = s.mood_assessment()["adjustment_assessment"]
            self.assertEqual(adjustment["status"],status)
            self.assertEqual(adjustment["evidence"][-1]["quote"],text)
        s = stressor_session()
        answer_stressor(s,"ST02",**onset_values())
        s.store_normalized_answer("ST03",normalized="NO",raw="No")
        answer_stressor(s,"ST04",ended="2099-01-01",persistence="OVER_SIX_MONTHS")
        self.assertEqual(s.mood_assessment()["adjustment_assessment"]["status"],"unresolved")

    def test_distress_is_not_automatically_disproportionate_or_attributed(self):
        for scope,function in (("UNSURE","MAJOR_DISRUPTION"),("EPISODE","NONE_OR_MINIMAL")):
            s = stressor_session()
            s.store_normalized_answer("F07",normalized=function)
            s.store_normalized_answer("F08",normalized="YES")
            answer_stressor(s,"ST02",**onset_values(scope=scope))
            s.store_normalized_answer("ST03",normalized="YES",raw="Yes")
            self.assertEqual(s.mood_assessment()["adjustment_assessment"]["status"],"unresolved")

    def test_full_mde_stays_in_mdd_pathway_despite_stressor(self):
        s = stressor_session(True)
        answer_stressor(s,"ST02",**onset_values())
        s.store_normalized_answer("ST03",normalized="YES",raw="Yes")
        report = s.mood_assessment()
        self.assertEqual(report["primary"],"MDD")
        self.assertEqual(report["adjustment_assessment"]["status"],"competing_explanation_requires_review")
        self.assertFalse(any(r["diagnosis"] == "Adjustment disorder" for r in report["differential"]))

    def test_unknown_stressor_is_distinct_from_negative(self):
        s = course_session(False)
        for gate,status in (("NO","not_supported"),("UNSURE","unresolved")):
            s.store_normalized_answer("ST01",normalized=gate,raw=gate)
            self.assertEqual(s.mood_assessment()["adjustment_assessment"]["status"],status)
            self.assertTrue(is_answered(s.answers,"ST01"))

    def test_stale_onset_or_continuation_reopens_dependent_turns(self):
        s = stressor_session()
        answer_stressor(s,"ST02",**onset_values())
        s.store_normalized_answer("ST03",normalized="NO",raw="No")
        answer_stressor(s,"ST04",ended="2025-01-01",persistence="WITHIN_SIX_MONTHS")
        answer_stressor(s,"ST02",**onset_values(stressor="A different job loss"))
        self.assertFalse(current(s.answers,"ST03"))
        self.assertFalse(is_answered(s.answers,"ST04"))
        self.assertNotIn("ST04",question_route(s.answers))
        self.assertEqual(s.mood_assessment()["adjustment_assessment"]["continuation"],"unresolved")

    def test_reload_pending_form_and_long_evidence_survive_packet_and_cds(self):
        s = stressor_session()
        s.mood_route_version = CURRENT_MOOD_ROUTE
        text = answer_stressor(s,"ST02",**onset_values(stressor="Job loss and ongoing financial consequences "*20))
        s.store_normalized_answer("ST03",normalized="NO",raw="No")
        s.current_qid = "ST04"
        form = s.to_patient()["answer_form"]
        restored = session_from_record(_record(s))
        self.assertTrue(current(restored.answers,"ST02"))
        self.assertTrue(current(restored.answers,"ST03"))
        self.assertEqual(resume_session(restored)["session"]["answer_form"],form)
        adjustment = restored.mood_assessment()["adjustment_assessment"]
        self.assertEqual(adjustment,s.mood_assessment()["adjustment_assessment"])
        self.assertEqual(cds_from_session(restored)["adjustment_assessment"],adjustment)
        packet = build_doctor_packet(restored)
        self.assertIn(text,packet_markdown(packet))
        self.assertEqual(packet["pdd_assessment"],restored.mood_assessment()["pdd_assessment"])


class AdjustmentNormalizerTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_controls_are_deterministic_without_symptom_sidecars(self):
        s = stressor_session()
        form = period_answer_form("ST02",s.answers,CURRENT_MOOD_ROUTE,30)
        spec = get_question_spec("ST02").model_copy(update={"metadata":{"period_form":form},"text":form["question"]})
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
        text = serialize_form(form,onset_values())
        result = await normalize_answer(spec,text,client)
        self.assertEqual(result["normalized"],text)
        self.assertEqual(result["adjustment_details"]["onset"]["value"],"WITHIN_THREE_MONTHS")
        schema = build_normalize_json_schema(spec)["schema"]
        self.assertIn("adjustment_details",schema["properties"])
        self.assertNotIn("chronic_features",result)
        client.chat_json.assert_not_called()

    async def test_stressor_mention_or_unquoted_fields_cannot_supply_timing(self):
        result = parse_normalize_payload(get_question_spec("ST01"),{"normalized":"YES","evidence":"I lost my job"},"I lost my job")
        self.assertEqual(result["normalized"],"UNSURE")
        s = stressor_session()
        form = period_answer_form("ST02",s.answers,CURRENT_MOOD_ROUTE,30)
        spec = get_question_spec("ST02").model_copy(update={"metadata":{"period_form":form}})
        result = parse_normalize_payload(spec,{"normalized":"Job loss","evidence":"Job loss", "adjustment_details":{
            "onset":{"value":"WITHIN_THREE_MONTHS","evidence":"Job loss"},
            "stressor":{"value":"invented event","evidence":"Job loss"},"scope":"BOTH"}},"Job loss")
        self.assertEqual(result["adjustment_details"],{})
