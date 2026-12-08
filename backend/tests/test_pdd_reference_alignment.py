"""Provisional PDD and its separate course in the live integrated pathway."""
import unittest

from karma.clinical import cds_from_session
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PMDD_EXCLUSIONS_ROUTE
from karma.notes import _patient_provisional, _record, session_from_record
from karma.packet import build_doctor_packet
from tests.test_chronic_course import course_session, answer_course
from tests.test_chronic_features import answer_shared
from tests.test_chronic_impact import answer_impact
from tests.test_chronic_exclusions import reviewed
from tests import test_live_pathway_api as live


def supported_session(full=False, pattern="PURE_DYSTHYMIC"):
    s = course_session(full)
    s.mood_route_version = CURRENT_MOOD_ROUTE
    for qid, values in (("D03", {"energy":"PRESENT"}), ("D04", {"sleep":"PRESENT"}),
                        ("D10", {}), ("D12", {}), ("D14", {})):
        # Keep full MDE evidence when requested, independently of chronic items.
        primary = (s.answers.get(qid) or {}).get("value", "ABSENT") if full else "PRESENT" if values else "ABSENT"
        answer_shared(s, qid, primary, **values)
    s.store_normalized_answer("PDD03", normalized="UP_TO_TWO_MONTHS", raw="Two months or less")
    answer_impact(s, "F07", "CLEAR_BUT_MANAGEABLE", "MAJOR_DISRUPTION")
    answer_impact(s, "F08", "NO", "NO")
    s.store_normalized_answer("E04", normalized="NO")
    answer_course(s, pattern)
    return s


def clear_exclusions(s):
    for source in ("substance", "medication", "medical", "psychosis"):
        reviewed(s, source, "NO_BETTER_EXPLANATION" if source == "psychosis" else "UNLIKELY")


class PddReferenceTests(unittest.TestCase):
    def test_candidate_becomes_provisional_only_after_all_chronic_exclusions_clear(self):
        s = supported_session()
        for source in ("substance", "medication", "medical"):
            reviewed(s, source, "UNLIKELY")
            self.assertEqual(s.mood_assessment()["pdd_assessment"]["status"], "candidate_requires_clinician_review")
            self.assertNotEqual(s.mood_assessment()["primary"], "PDD")
        reviewed(s, "psychosis", "NO_BETTER_EXPLANATION")
        report = s.finalize_diagnosis()
        self.assertEqual((s.diagnosis, report["primary"], report["engine_key"]), ("PDD", "PDD", "PDD"))
        self.assertEqual(report["pdd_assessment"]["status"], "provisional_diagnosis")
        self.assertEqual(report["assessment_status"], "PROVISIONAL_DIAGNOSIS")
        self.assertTrue(report["pdd_assessment"]["provisional_diagnosis_supported"])
        self.assertFalse(report["pdd_assessment"]["diagnosis_confirmed"])
        self.assertTrue(report["pdd_assessment"]["requires_clinician_validation"])
        self.assertIn("provisional diagnosis of persistent depressive disorder", _patient_provisional(s)["impression_sentence"])

    def test_all_four_course_patterns_preserve_independent_episode_evidence_and_outputs(self):
        for full, pattern in ((False, "PURE_DYSTHYMIC"), (False, "INTERMITTENT_NO_CURRENT"),
                              (True, "PERSISTENT_MDE"), (True, "INTERMITTENT_CURRENT")):
            with self.subTest(pattern=pattern):
                s = supported_session(full, pattern)
                clear_exclusions(s)
                s.finalize_diagnosis()
                s.complete = True
                restored = session_from_record(_record(s))
                for current in (s, restored):
                    report = current.mood_assessment()
                    self.assertEqual(report["primary"], "PDD")
                    self.assertEqual(report["pdd_assessment"]["course_pattern"]["reported_choice"], pattern)
                    self.assertEqual(report["pdd_assessment"]["course_pattern"]["status"], "supported")
                    self.assertEqual(report["criteria"]["major_depressive_episode"]["symptom_met"], full)
                    self.assertEqual(report["episode_diagnosis"]["primary"], "MDD" if full else "Criteria not established")
                    for output in (cds_from_session(current), build_doctor_packet(current)):
                        self.assertEqual(output.get("primary") or output["provisional_diagnosis"]["primary"], "PDD")
                        self.assertEqual(output["episode_diagnosis"], report["episode_diagnosis"])

    def test_unknown_course_does_not_block_supported_pdd_or_invent_a_pattern(self):
        s = supported_session(pattern="UNSURE")
        clear_exclusions(s)
        report = s.mood_assessment()
        self.assertEqual(report["primary"], "PDD")
        self.assertEqual(report["pdd_assessment"]["course_pattern"]["pattern"], "not_yet_determined")
        self.assertTrue(any("PDD04" in item for item in report["missing_information"]))

    def test_failed_core_and_supported_bipolar_or_outside_mood_psychosis_prevent_pdd(self):
        for scenario in ("gap", "bipolar", "psychosis"):
            with self.subTest(scenario=scenario):
                s = supported_session()
                if scenario == "gap":
                    s.store_normalized_answer("PDD03", normalized="3 months", raw="3 months")
                elif scenario == "bipolar":
                    for qid, value in live.interview_values(B31="YES").items():
                        if qid.startswith("B"):
                            s.store_normalized_answer(qid, normalized=value)
                else:
                    for qid, value in (("P01","PRESENT"),("P02","NO"),("P03","YES"),("P05",14)):
                        s.store_normalized_answer(qid, normalized=value)
                clear_exclusions(s)
                self.assertNotEqual(s.mood_assessment()["primary"], "PDD")
                self.assertFalse(s.mood_assessment()["pdd_assessment"]["provisional_diagnosis_supported"])

    def test_stale_and_negative_reviews_remove_provisional_pdd(self):
        s = supported_session()
        clear_exclusions(s)
        self.assertEqual(s.mood_assessment()["primary"], "PDD")
        reviewed(s, "medical", "LIKELY")
        self.assertEqual(s.mood_assessment()["pdd_assessment"]["status"], "alternative_pathway_review")
        self.assertNotEqual(s.mood_assessment()["primary"], "PDD")
        clear_exclusions(s)
        s.store_normalized_answer("PDD04", normalized="UNSURE", raw="Not sure")
        report = s.mood_assessment()
        self.assertEqual(report["pdd_assessment"]["status"], "candidate_requires_clinician_review")
        self.assertNotEqual(report["primary"], "PDD")

    def test_unresolved_bipolar_history_and_legacy_routes_do_not_gain_a_pdd_label(self):
        s = supported_session()
        s.store_normalized_answer("B31", normalized="YES")
        clear_exclusions(s)
        self.assertNotEqual(s.mood_assessment()["primary"], "PDD")
        s = supported_session()
        s.mood_route_version = PMDD_EXCLUSIONS_ROUTE
        clear_exclusions(s)
        self.assertEqual(s.mood_assessment()["pdd_assessment"]["status"], "candidate_requires_clinician_review")
        self.assertNotEqual(s.mood_assessment()["primary"], "PDD")


class PddReferenceApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_live_course_resume_and_review_transition_across_patient_record_packet(self):
        for full, pattern in ((False, "PURE_DYSTHYMIC"), (True, "PERSISTENT_MDE")):
            values = live.interview_values(B01="NO", B31="NO", PDD01="YES", PDD02="3 years", PDD03="UP_TO_TWO_MONTHS", PDD04=pattern,
                __chronic={"energy":"PRESENT", "sleep":"PRESENT"}, __chronic_impact={"functioning":"MAJOR_DISRUPTION"})
            if not full:
                values.update({qid:"ABSENT" for qid in ("D02", "D10", "D11", "D12", "D14", "D16", "D17")})
            async def review(client, s):
                for source in ("substance", "medication", "medical", "psychosis"):
                    response = await client.post(f"/api/clinician/session/{s.id}/causality-review", json={
                        "source":source,"episode_scope":"chronic_pattern", "decision":"NO_BETTER_EXPLANATION" if source=="psychosis" else "UNLIKELY",
                        "rationale":"Reviewed the complete chronic timeline and competing explanations", "evidence_hash":s.mood_assessment()["chronic_exclusions"]["evidence_hash"]})
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertEqual(response.json()["assessment"]["primary"], "PDD" if source=="psychosis" else "MDD" if full else "Criteria not established")
                patient = await client.get("/api/patient/progress", params={"session_id":s.id})
                self.assertEqual(patient.status_code, 200, patient.text)
                self.assertTrue(patient.json()["complete"])
                self.assertEqual(_patient_provisional(s)["key"], "PDD")
                for endpoint in ("record", "packet.json"):
                    response = await client.get(f"/api/clinician/session/{s.id}/{endpoint}")
                    self.assertEqual(response.status_code, 200, response.text)
                    output = response.json()["record"]["mvp_cds"] if endpoint=="record" else response.json()
                    self.assertEqual(output.get("primary") or output["provisional_diagnosis"]["primary"], "PDD")
                    self.assertEqual(output["episode_diagnosis"]["primary"], "MDD" if full else "Criteria not established")
            result = await live.LivePathwayApiTests().run_interview(values, "MDD" if full else "Criteria not established", patient_age=30, resume_on_form="PDD04", review=review)
            self.assertTrue(result["resumed"])
            self.assertEqual(sum(step["id"]=="PDD04" for step in result["steps"]), 1)
