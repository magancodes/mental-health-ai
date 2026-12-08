"""Prospective records advance PMDD only after qualified, current evidence review."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch, AsyncMock, MagicMock

from karma.causality import evidence_hash
from karma.clinical import cds_from_session
from karma.menstrual_exclusions import review_hash
from karma.menstrual_tracking import REVIEW_KEY, assess_tracking, question_route, review_fields_valid
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PMDD_EXCLUSIONS_ROUTE, get_question_spec, is_answered
from karma.normalizer import normalize_answer, _coerce_normalized, build_normalize_json_schema
from karma.notes import _patient_provisional, _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from tests.test_pmdd_result import candidate
from tests.test_menstrual_timing import select
from tests.test_menstrual_differentiation import compare
from tests import test_live_pathway_api as live


def tracked(count=2, pattern="YES", **candidate_options):
    s = candidate(**candidate_options)
    s.mood_route_version = CURRENT_MOOD_ROUTE
    s.store_normalized_answer("PM08", normalized=count, evidence=str(count), raw=str(count))
    if type(count) is int and count >= 2:
        s.store_normalized_answer("PM09", normalized=pattern, evidence=pattern, raw=pattern)
    return s


def clear_causes(s, decision="UNLIKELY"):
    for source in ("substance", "medication", "medical"):
        s.causality_reviews.setdefault("menstrual_pattern", {})[source] = {
            "source":"clinician", "clinician_id":"doctor1", "episode_scope":"menstrual_pattern",
            "decision":decision, "rationale":"Reviewed menstrual-specific timing and causal explanations", "evidence_hash":review_hash(s.answers)}


def review_payload(**changes):
    return {"decision":"SUPPORTED", "confirmed_symptomatic_cycles":2, "daily_ratings_reviewed":True,
            "daily_ratings_show_cyclical_pattern":True, "ratings_record_reference":"Daily symptom diary covering July and August symptomatic cycles",
            "rationale":"Reviewed daily records throughout two symptomatic cycles and their cyclical pattern", **changes}


def review(s, **changes):
    s.causality_reviews[REVIEW_KEY] = {**review_payload(**changes), "source":"clinician", "clinician_id":"doctor1", "evidence_hash":evidence_hash(s.answers)}


def api_values(**changes):
    values = live.interview_values(PM00="YES", PM01="YES", PM02="YES", PM03="YES", PM04="YES",
        B01="NO", B31="NO", D19="NO", D20="NO", F07="NONE_OR_MINIMAL", F08="NO", PM08=2, PM09="YES")
    values.update({qid:"ABSENT" for qid in ("D01","D02","D03","D04","D10","D11","D12","D14","D16","D17")})
    values["__menstrual"] = {domain:"CYCLICAL" for domain in ("anxiety","energy","sleep","appetite","physical")}
    values["__menstrual_impact"] = {"distress":"YES"}
    values.update(changes)
    return values


class ProspectivePmddTests(unittest.TestCase):
    def test_at_most_two_questions_and_no_tracking_questions_on_legacy_route(self):
        for count, expected in ((0,["PM08"]), (1,["PM08"]), ("UNSURE",["PM08"]), (2,["PM08","PM09"]), (3,["PM08","PM09"])):
            s = tracked(count)
            self.assertEqual(question_route(s.answers, s.mood_route_version), expected)
            self.assertTrue(is_answered(s.answers, "PM08", mood_route_version=s.mood_route_version))
            self.assertEqual(question_route(s.answers, PMDD_EXCLUSIONS_ROUTE), [])

    def test_patient_counts_and_positive_self_report_never_confirm_prospective_pattern(self):
        for count, pattern in ((0,"YES"), (1,"YES"), ("UNSURE","UNSURE"), (2,"YES"), (2,"NO"), (2,"UNSURE")):
            p = tracked(count, pattern).mood_assessment()["pmdd_assessment"]
            self.assertFalse(p["prospective_support"]["prospectively_confirmed"])
            self.assertIsNone(p["prospective_support"]["confirmed_symptomatic_cycles"])
            self.assertFalse(p["diagnosis_established"])

    def test_review_and_all_other_criteria_and_exclusions_are_required(self):
        s = tracked()
        review(s)
        self.assertEqual(s.mood_assessment()["pmdd_assessment"]["status"], "prospective_pattern_pending_exclusion_review")
        clear_causes(s)
        r = s.finalize_diagnosis()
        self.assertEqual(r["primary"], "PMDD")
        self.assertEqual(r["pmdd_assessment"]["status"], "provisional_diagnosis")
        self.assertTrue(r["pmdd_assessment"]["diagnosis_established"])
        self.assertTrue(r["diagnostic_completion"]["PMDD_diagnostically_complete"])
        self.assertFalse(r["pmdd_assessment"]["diagnosis_confirmed"])
        self.assertIn("clinician-reviewed daily ratings", _patient_provisional(s)["impression_sentence"])
        self.assertIn("Provisional", cds_from_session(s)["assessment_status_label"])
        self.assertEqual(build_doctor_packet(s)["pmdd_assessment"], r["pmdd_assessment"])
        self.assertIn("reviewed symptomatic cycles: 2", packet_markdown(build_doctor_packet(s)))

    def test_insufficient_negative_conflicting_and_stale_records_cannot_confirm(self):
        for changes in (dict(decision="INSUFFICIENT_EVIDENCE"),
                        dict(decision="NOT_SUPPORTED", daily_ratings_show_cyclical_pattern=False),
                        dict(confirmed_symptomatic_cycles=1), dict(daily_ratings_reviewed=False),
                        dict(ratings_record_reference="Not sure")):
            s = tracked(); clear_causes(s); review(s, **changes)
            self.assertFalse(s.mood_assessment()["pmdd_assessment"]["diagnosis_established"])
        for count, pattern in ((0,"YES"),(1,"YES"),(2,"NO")):
            s = tracked(count,pattern); clear_causes(s); review(s)
            self.assertFalse(s.mood_assessment()["pmdd_assessment"]["diagnosis_established"])
        s = tracked(); clear_causes(s); review(s)
        s.store_normalized_answer("PM09", normalized="UNSURE", raw="Not sure")
        p = s.mood_assessment()["pmdd_assessment"]
        self.assertFalse(p["diagnosis_established"])
        self.assertTrue(p["prospective_support"]["review"]["stale"])

    def test_clinician_records_can_resolve_uncertainty_without_rewriting_patient_answers(self):
        s = tracked("UNSURE"); clear_causes(s); review(s)
        before = deepcopy(s.answers)
        self.assertTrue(s.mood_assessment()["pmdd_assessment"]["diagnosis_established"])
        self.assertEqual(s.answers, before)
        self.assertIsNone(s.mood_assessment()["pmdd_assessment"]["prospective_support"]["patient_reported_cycle_count"])

    def test_reviewed_tracking_cannot_override_failed_core_pme_or_known_causation(self):
        for case in ("short_symptom_count", "pme", "cause", "onset_worsening"):
            s = tracked(positive={"energy","sleep"}) if case=="short_symptom_count" else tracked()
            if case=="pme": compare(s, energy="PERSISTENT_WORSENING")
            if case=="onset_worsening": select(s,"PM01","WORSEN_FINAL_WEEK")
            clear_causes(s, "LIKELY" if case=="cause" else "UNLIKELY")
            review(s)
            self.assertFalse(s.mood_assessment()["pmdd_assessment"]["diagnosis_established"], case)
        s=tracked(episode="PRESENT"); clear_causes(s); review(s)
        r=s.mood_assessment()
        self.assertEqual(r["primary"], "MDD")
        self.assertIn("PMDD", r["labels"])
        self.assertIn("prospectively supported provisional diagnosis", r["consolidated_formulation"]["summary"])

    def test_saved_reviews_and_original_answers_survive_reload(self):
        s=tracked();clear_causes(s);review(s);s.finalize_diagnosis();s.complete=True
        restored=session_from_record(_record(s))
        self.assertEqual(restored.mood_assessment()["pmdd_assessment"]["prospective_support"], s.mood_assessment()["pmdd_assessment"]["prospective_support"])
        self.assertEqual(restored.diagnosis,"PMDD")
        restored.mood_route_version=PMDD_EXCLUSIONS_ROUTE
        self.assertFalse(restored.mood_assessment()["pmdd_assessment"]["diagnosis_established"])

    def test_records_completed_after_intake_do_not_require_rewriting_patient_history(self):
        s=tracked(0); clear_causes(s)
        review(s,tracking_history_reconciled=True,rationale="Two symptomatic cycles were recorded after the original intake and reviewed today")
        self.assertEqual(s.answers["PM08"]["value"],0)
        self.assertTrue(s.mood_assessment()["pmdd_assessment"]["diagnosis_established"])


class ProspectivePmddNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_zero_one_two_and_unknown_count_are_deterministic_and_invalid_counts_stay_unknown(self):
        client=MagicMock();client.chat_json=AsyncMock(side_effect=RuntimeError("offline"))
        spec=get_question_spec("PM08")
        for reply, expected in (("None",0),("One cycle",1),("Two or more cycles",2),("Not sure","UNSURE"),("0",0),("3",3)):
            result=await normalize_answer(spec,reply,client)
            self.assertEqual(result["normalized"],expected)
        for value in (True,-1,1.5,"1.5"):
            self.assertEqual(_coerce_normalized(spec,value),"UNSURE")
        self.assertEqual(build_normalize_json_schema(spec)["schema"]["properties"]["normalized"]["anyOf"][0]["minimum"],0)
        client.chat_json.assert_not_called()


class ProspectivePmddApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_later_daily_records_can_advance_a_completed_intake_without_restarting(self):
        async def actions(client,s):
            endpoint=f"/api/clinician/session/{s.id}/pmdd-prospective-review"
            payload={**review_payload(),"evidence_hash":evidence_hash(s.answers)}
            self.assertEqual((await client.post(endpoint,json=payload)).status_code,409)
            payload.update(tracking_history_reconciled=True,rationale="Daily records from two symptomatic cycles were completed after this intake and reviewed today")
            response=await client.post(endpoint,json=payload)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()["assessment"]["primary"],"PMDD")
            self.assertEqual(s.answers["PM08"]["value"],0)
            self.assertNotIn("PM09",s.answers)
            self.assertTrue(s.complete)
        await live.LivePathwayApiTests().run_interview(api_values(PM08=0),"Criteria not established",review=actions)

    async def test_skip_second_question_for_none_one_or_unknown_and_resume_on_second(self):
        for count in (0,1,"UNSURE",2):
            result=await live.LivePathwayApiTests().run_interview(api_values(PM08=count),"Criteria not established",resume_on_question="PM09" if count==2 else None)
            ids=[step["id"] for step in result["steps"]]
            self.assertEqual(ids.count("PM08"),1)
            self.assertEqual(ids.count("PM09"),1 if count==2 else 0)
            self.assertFalse(result["report"]["pmdd_assessment"]["diagnosis_established"])

    async def test_clinician_review_is_atomic_authorized_audited_and_visible_in_all_outputs(self):
        async def actions(client,s):
            body={**review_payload(),"evidence_hash":evidence_hash(s.answers)}
            endpoint=f"/api/clinician/session/{s.id}/pmdd-prospective-review"
            before=deepcopy(s.causality_reviews)
            with patch("karma.app.require_staff",return_value=SimpleNamespace(id="nurse1",name="Nurse",role="nurse")):
                self.assertEqual((await client.post(endpoint,json=body)).status_code,403)
            for changes in (dict(confirmed_symptomatic_cycles=1),dict(confirmed_symptomatic_cycles=True),dict(daily_ratings_reviewed=False),dict(daily_ratings_show_cyclical_pattern=False),dict(ratings_record_reference="")):
                self.assertEqual((await client.post(endpoint,json={**body,**changes})).status_code,400)
            self.assertEqual((await client.post(endpoint,json={**body,"evidence_hash":"old"})).status_code,409)
            with patch("karma.notes.refresh_and_save",side_effect=RuntimeError("storage unavailable")):
                self.assertEqual((await client.post(endpoint,json=body)).status_code,503)
            self.assertEqual(s.causality_reviews,before)
            response=await client.post(endpoint,json=body)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()["assessment"]["pmdd_assessment"]["status"],"provisional_diagnosis")
            for source in ("substance","medication","medical"):
                response=await client.post(f"/api/clinician/session/{s.id}/causality-review",json={"source":source,"episode_scope":"menstrual_pattern","decision":"UNLIKELY",
                    "rationale":"Reviewed menstrual pattern and causal alternatives","evidence_hash":s.mood_assessment()["menstrual_exclusions"]["evidence_hash"]})
                self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(s.diagnosis,"PMDD")
            self.assertIn("_pmdd_prospective_history",s.causality_reviews)
            for suffix in ("record","packet.json"):
                result=await client.get(f"/api/clinician/session/{s.id}/{suffix}")
                self.assertEqual(result.status_code,200,result.text)
                output=result.json()["record"]["mvp_cds"] if suffix=="record" else result.json()
                self.assertEqual(output["pmdd_assessment"]["status"],"provisional_diagnosis")
                self.assertEqual(output["pmdd_assessment"]["prospective_support"]["confirmed_symptomatic_cycles"],2)
            progress=await client.get("/api/patient/progress",params={"session_id":s.id})
            self.assertEqual(progress.status_code,200,progress.text)
            self.assertIn("provisional diagnosis of premenstrual dysphoric",_patient_provisional(s)["impression_sentence"])
            response=await client.post(endpoint,json={**body,"decision":"NOT_SUPPORTED","daily_ratings_show_cyclical_pattern":False})
            self.assertEqual(response.status_code,200,response.text)
            self.assertFalse(response.json()["assessment"]["pmdd_assessment"]["diagnosis_established"])
            self.assertNotEqual(s.diagnosis,"PMDD")
        await live.LivePathwayApiTests().run_interview(api_values(),"Criteria not established",review=actions,resume_on_question="PM09")
