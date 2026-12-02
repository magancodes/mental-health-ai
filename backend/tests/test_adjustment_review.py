import unittest
from unittest.mock import patch
from types import SimpleNamespace
from copy import deepcopy
from karma.adjustment import adjustment_review_hash
from karma.notes import _record,session_from_record
from karma.packet import build_doctor_packet,packet_markdown
from tests.test_pdd_result_adjustment import stressor_session,answer_stressor,onset_values
from tests import test_live_pathway_api as live


def determination(snapshot,**changes):
    return {"decision":"SUPPORTED","rationale":"Clinically reviewed the stressor timeline, impairment, grief/trauma and competing explanations",
        "evidence_hash":snapshot,"stressor_description":"Ongoing work difficulties","reaction_duration":"8 months",
        "chronic_reaction":True,"onset":"met","continuation":"met","no_better_explanation":True,
        "not_exacerbation":True,"grief_trauma_reviewed":True,"clinically_significant_reaction":True,**changes}


class AdjustmentReviewTests(unittest.TestCase):
    def test_review_survives_reload_and_changes_in_competing_review_invalidate_it(self):
        s=stressor_session()
        answer_stressor(s,"ST02",**onset_values())
        s.store_normalized_answer("ST03",normalized="YES",raw="Yes")
        review=determination(adjustment_review_hash(s.answers,s.causality_reviews))
        s.causality_reviews["adjustment"]={**review,"source":"clinician","clinician_id":"doctor1"}
        assessment=s.mood_assessment()["adjustment_assessment"]
        self.assertEqual(assessment["status"],"clinician_supported")
        restored=session_from_record(_record(s))
        self.assertEqual(restored.mood_assessment()["adjustment_assessment"],assessment)
        self.assertIn("8 months",packet_markdown(build_doctor_packet(restored)))
        restored.causality_reviews["chronic_pattern"]={"medical":{"decision":"LIKELY"}}
        result=restored.mood_assessment()["adjustment_assessment"]
        self.assertTrue(result["review"]["stale"])
        self.assertFalse(result["route_ready"])


class AdjustmentReviewApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_supported_deferred_and_negative_review_with_stale_and_incomplete_rejection(self):
        async def review(client,s):
            path=f"/api/clinician/session/{s.id}/adjustment-review"
            snapshot=s.mood_assessment()["adjustment_assessment"]["evidence_hash"]
            body=determination(snapshot,no_better_explanation=False)
            response=await client.post(path,json=body)
            self.assertEqual(response.status_code,400,response.text)
            body=determination(snapshot)
            with patch("karma.app.require_staff",return_value=SimpleNamespace(id="nurse1",name="Nurse",role="nurse")):
                self.assertEqual((await client.post(path,json=body)).status_code,403)
            before=deepcopy(s.causality_reviews)
            with patch("karma.notes.refresh_and_save",side_effect=RuntimeError("storage offline")):
                self.assertEqual((await client.post(path,json=body)).status_code,503)
            self.assertEqual(s.causality_reviews,before)
            body=determination("stale")
            self.assertEqual((await client.post(path,json=body)).status_code,409)
            for decision,expected in (("DEFER","deferred_by_clinician"),("NOT_SUPPORTED","not_supported_after_clinician_review"),("SUPPORTED","clinician_supported")):
                body=determination(snapshot,decision=decision)
                response=await client.post(path,json=body)
                self.assertEqual(response.status_code,200,response.text)
                adjustment=s.mood_assessment()["adjustment_assessment"]
                self.assertEqual(adjustment["status"],expected)
                self.assertEqual(adjustment["route_ready"],decision=="SUPPORTED")
            report=s.mood_assessment()
            self.assertTrue(any(r["pathway"]=="adjustment" for r in report["pdd_assessment"]["alternative_routes"]))
            self.assertEqual(report["adjustment_assessment"]["reaction_duration"],"8 months")
            self.assertEqual(report["primary"],"Criteria not established")
            self.assertFalse(report["pdd_assessment"]["diagnosis_confirmed"])
        values=live.interview_values(B01="NO",ST01="YES",ST03="YES")
        values.update({qid:"ABSENT" for qid in ("D02","D10","D11","D12","D14","D16","D17")})
        values["__stressor"]={"ST02":onset_values()}
        await live.LivePathwayApiTests().run_interview(values,"Criteria not established",patient_age=30,review=review)

    async def test_same_reaction_full_mde_cannot_be_overridden_with_checkboxes(self):
        async def review(client,s):
            body=determination(s.mood_assessment()["adjustment_assessment"]["evidence_hash"])
            response=await client.post(f"/api/clinician/session/{s.id}/adjustment-review",json=body)
            self.assertEqual(response.status_code,409,response.text)
            self.assertNotIn("adjustment",s.causality_reviews)
        values=live.interview_values(B01="NO",ST01="YES",ST03="YES")
        values["__stressor"]={"ST02":onset_values()}
        await live.LivePathwayApiTests().run_interview(values,"MDD",patient_age=30,review=review)
