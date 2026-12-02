import unittest
from unittest.mock import patch
from types import SimpleNamespace
from copy import deepcopy
from karma.chronic_features import period_answer_form,parse_form_reply,serialize_form
from karma.chronic_exclusions import review_hash
from karma.notes import _record,session_from_record
from karma.packet import build_doctor_packet,packet_markdown
from tests.test_chronic_course import course_session
from tests import test_live_pathway_api as live


def exposure(s,qid,episode="NO",chronic="NO",timeline="None"):
    form=period_answer_form(qid,s.answers,s.mood_route_version,s.patient_age)
    text=serialize_form(form,{"episode":episode,"exposure":chronic,"timeline":timeline})
    result=parse_form_reply(form,text)
    s.store_normalized_answer(qid,normalized=result["normalized"],evidence=result["evidence"],raw=text,asked=form["question"],chronic_exposure=result["chronic_exposure"])


def reviewed(s,source,decision):
    s.causality_reviews.setdefault("chronic_pattern",{})[source]={"source":"clinician","clinician_id":"doctor1",
        "episode_scope":"chronic_pattern","decision":decision,"rationale":"Reviewed the full chronic timeline and relevant mechanisms", "evidence_hash":review_hash(s.answers)}


class ChronicExclusionTests(unittest.TestCase):
    def test_episode_and_chronic_exposure_are_independent(self):
        for episode in ("YES","NO","UNSURE"):
            for chronic in ("YES","NO","UNSURE"):
                s=course_session()
                exposure(s,"MED01_DEP",episode,chronic,"Medication started after years of low mood")
                report=s.mood_assessment()
                self.assertEqual(report["features"]["assessed_depression__possible_medication_contribution"],episode)
                row=report["chronic_exclusions"]["details"]["medication"]
                self.assertEqual(row["exposure"],chronic)
                self.assertEqual(row["state"],"unresolved")

    def test_explicit_whole_period_reviews_clear_exclusions_without_confirming_pdd(self):
        s=course_session()
        for qid in ("SUB01_DEP","MED01_DEP","MEDC01_DEP"):
            exposure(s,qid)
        self.assertEqual(s.mood_assessment()["chronic_exclusions"]["causal_state"],"unresolved")
        for source in ("substance","medication","medical"):
            reviewed(s,source,"UNLIKELY")
        reviewed(s,"psychosis","NO_BETTER_EXPLANATION")
        report=s.mood_assessment()
        self.assertEqual(report["chronic_exclusions"]["causal_state"],"met")
        self.assertEqual(report["chronic_exclusions"]["psychosis_state"],"met")
        self.assertFalse(report["pdd_assessment"]["diagnosis_confirmed"])
        self.assertEqual(report["pdd_assessment"]["clinician_review_status"],"pending")

    def test_likely_chronic_cause_and_competing_psychosis_have_own_routes(self):
        for source,decision,pathway in (("medication","LIKELY","secondary"),("psychosis","BETTER_EXPLANATION","psychosis")):
            s=course_session()
            reviewed(s,source,decision)
            report=s.mood_assessment()
            self.assertEqual(report["pdd_assessment"]["status"],"alternative_pathway_review")
            self.assertTrue(any(row["pathway"]==pathway for row in report["pdd_assessment"]["alternative_routes"]))
            self.assertEqual(report["primary"],"MDD")

    def test_reviews_survive_reload_and_go_stale_when_evidence_changes(self):
        s=course_session()
        exposure(s,"MED01_DEP","NO","YES","Medication began two months ago; low mood started three years ago")
        reviewed(s,"medication","UNLIKELY")
        restored=session_from_record(_record(s))
        self.assertEqual(restored.mood_assessment()["chronic_exclusions"],s.mood_assessment()["chronic_exclusions"])
        self.assertIn("Medication began two months ago",packet_markdown(build_doctor_packet(restored)))
        exposure(restored,"MED01_DEP","NO","YES","Medication actually began before the long-term pattern")
        row=restored.mood_assessment()["chronic_exclusions"]["details"]["medication"]
        self.assertEqual(row["state"],"unresolved")
        self.assertTrue(row["review"]["stale"])

    def test_episode_reviews_cannot_clear_whole_chronic_period(self):
        from tests.test_episode_causality_psychosis import causal_review
        s=course_session()
        causal_review(s,"assessed_depression","medication","UNLIKELY")
        self.assertEqual(s.mood_assessment()["chronic_exclusions"]["details"]["medication"]["state"],"unresolved")


class ChronicExclusionApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_save_all_four_reviews_and_reject_stale_snapshot_through_existing_endpoint(self):
        async def review(client,s):
            for source in ("substance","medication","medical","psychosis"):
                snapshot=s.mood_assessment()["chronic_exclusions"]["evidence_hash"]
                body={"source":source,"episode_scope":"chronic_pattern","decision":"NO_BETTER_EXPLANATION" if source=="psychosis" else "UNLIKELY",
                    "rationale":"Reviewed full chronic timeline, existing exposure evidence and competing explanations","evidence_hash":snapshot}
                response=await client.post(f"/api/clinician/session/{s.id}/causality-review",json=body)
                self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(s.mood_assessment()["chronic_exclusions"]["causal_state"],"met")
            before=deepcopy(s.causality_reviews)
            with patch("karma.app.require_staff",return_value=SimpleNamespace(id="nurse1",name="Nurse",role="nurse")):
                response=await client.post(f"/api/clinician/session/{s.id}/causality-review",json=body)
                self.assertEqual(response.status_code,403)
            with patch("karma.notes.refresh_and_save",side_effect=RuntimeError("storage offline")):
                response=await client.post(f"/api/clinician/session/{s.id}/causality-review",json=body)
                self.assertEqual(response.status_code,503)
            self.assertEqual(s.causality_reviews,before)
            body["evidence_hash"]="old-snapshot"
            response=await client.post(f"/api/clinician/session/{s.id}/causality-review",json=body)
            self.assertEqual(response.status_code,409)
        values=live.interview_values(PDD01="YES",PDD02="3 years")
        values["__chronic_exposure"]={"MED01_DEP":{"exposure":"YES","timeline":"Medication began after the chronic low mood"}}
        result=await live.LivePathwayApiTests().run_interview(values,"Bipolar II",patient_age=30,review=review,resume_on_form="MED01_DEP")
        self.assertTrue(result["resumed"])
        self.assertEqual(result["reviewed_report"]["chronic_exclusions"]["psychosis_state"],"met")
