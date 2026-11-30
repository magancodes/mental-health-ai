"""Synthetic interviews through the same HTTP endpoints used by the patient app."""

import json
import re
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from karma.app import app, RECORD_CACHE
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, MIXED_SYMPTOMS, MVP_QUESTIONS, AnswerKind, chip_options_for, patient_facing_text
from karma.normalizer import SYSTEM_PROMPT as NORMALIZER_SYSTEM
from karma.safety_scan import SYSTEM as SAFETY_SYSTEM
from karma.session import SESSIONS
from karma.notes import module_spec_for_qid
from tests.test_episode_causality_psychosis import assessed_session


class OfflineLanguageClient:
    """Keep clinical routing real while isolating external model services."""

    def __init__(self):
        self.safety_calls = 0
        self.unexpected_normalizations = []
        self.free_text_normalizations = 0

    async def chat_json(self, messages, **kwargs):
        system = messages[0]["content"]
        if system == SAFETY_SYSTEM:
            self.safety_calls += 1
            return {"triggered": False, "evidence": "", "reason": "synthetic test"}
        if system == NORMALIZER_SYSTEM:
            prompt = messages[-1]["content"]
            qid = re.search(r"question_id: (\S+)", prompt)[1]
            if qid in getattr(self, "scripted", {}):
                item = self.scripted[qid]
                return {"normalized": item["value"], "evidence": item["raw"], "details": item.get("details", {})}
            if "answer_kind: free_text\n" in messages[-1]["content"]:
                reply = messages[-1]["content"].split("patient_reply:\n", 1)[1]
                self.free_text_normalizations += 1
                return {"normalized": reply, "evidence": reply[:320]}
            self.unexpected_normalizations.append(messages)
            raise AssertionError("Synthetic button replies should normalize deterministically")
        # Exercise the production deterministic fallback for narrative generation.
        return {}


def interview_values(**overrides):
    values = {qid: item["value"] for qid, item in assessed_session().answers.items()}
    values.update({
        "M00": "I've been feeling low", "M03": 14, "B03": 4,
        "B28": "I know the period but not when",
        "D22": "2025-03", "B30": "2025-09",
        "MX01_DEP": "NO", "MX01_ACT": "NO",
        "MX02_DEP": "YES", "MX03_DEP": "YES", "MX03_ACT": "YES",
        "E04": "NO",
        "F08": "NO",
        "PDD01": "NO",
        "PDD02": "UNSURE",
        "PDD03": "UNSURE",
        "PDD04": "UNSURE",
        "AGE01":"UNSURE",
        "ST01":"NO", "ST02":"UNSURE", "ST03":"UNSURE", "ST04":"UNSURE",
        "SEA01": "NO", "PP01": "NO", "REM01": "UNSURE", "REM02": "UNSURE",
    })
    for suffix in ("DEP", "ACT"):
        for base in ("A01", "A02", "A03", "A04", "A05"):
            values[f"{base}_{suffix}"] = "ABSENT"
        for base in MIXED_SYMPTOMS[suffix]:
            values[f"MX_{base}_{suffix}"] = "ABSENT"
    for qid in ("SR02", "SR03", "SR04", "SR05", "SR06", "SR07", "SR08", "SR10", "SR11", "SR12"):
        values[qid] = "ABSENT"
    values["SR13"] = "PRESENT"
    values.update(overrides)
    return values


class LivePathwayApiTests(unittest.IsolatedAsyncioTestCase):
    def assert_demo_report(self, actual, expected):
        for key in ("primary", "diagnosis_label", "episode_classification", "assessment_status",
                    "route_complete", "statuses", "missing_information", "differential"):
            self.assertEqual(actual.get(key), expected.get(key), key)
        for feature in ("anxious_distress", "mixed_features"):
            for key, value in expected.get(feature, {}).items():
                if key != "items":  # Item evidence is also checked in consolidated specifiers.
                    self.assertEqual(actual[feature].get(key), value, f"{feature}.{key}")
        for key, criterion in expected["criteria"].items():
            for finding, value in criterion.items():
                if finding == "evidence_hash":
                    # Audit hashes are request-specific; compare the clinical findings.
                    continue
                if isinstance(value, (str, bool, int, float)) or value is None:
                    self.assertEqual(actual["criteria"][key].get(finding), value, f"{key}.{finding}")
        for key in ("presence", "during_activation_state", "during_depression_state", "outside_mood_state",
                    "competing_explanation_status", "blocks_bipolar_ii", "missing_information",
                    "contradictory_evidence"):
            self.assertEqual(actual.get("psychosis_timing", {}).get(key), expected.get("psychosis_timing", {}).get(key), key)

        # Published traces now come from HTTP, so also compare the complete
        # feature projections, excluding request-specific audit hashes/times.
        def stable(value):
            if isinstance(value, dict):
                return {k: stable(v) for k,v in value.items() if k not in {"evidence_hash", "context_hash", "reviewed_at", "causality_evidence_hash"}}
            if isinstance(value, list):
                return [stable(v) for v in value]
            return value
        for key in ("course_assessment", "depressive_details", "specifiers", "context_specifiers", "psychotic_features", "module_routes", "assessed_activation_episode", "remission_assessment", "depressive_period_explanation","chronic_mood","pdd_assessment","chronic_exclusions","adjustment_assessment","diagnostic_completion"):
            self.assertEqual(stable(actual.get(key)), stable(expected.get(key)), key)

    async def run_interview(self, values, expected_primary, expected_suffix="", review=None, expected_demo=None, expected_patient_suffix=None, mood_route_version=None, patient_age=None, resume_on_form=False):
        patient = SimpleNamespace(id="synthetic-patient", role="patient", name="Synthetic Patient")
        doctor = SimpleNamespace(id="synthetic-doctor", role="clinician", name="Synthetic Doctor")
        language = OfflineLanguageClient()
        language.scripted = values.get("__responses", {})
        sid = None
        with (
            TemporaryDirectory() as directory,
            patch("karma.notes.STORE", Path(directory) / "notes.json"),
            patch("karma.notes._use_file_store", return_value=True),
            patch("karma.db.db_available", return_value=False),
            patch("karma.app._optional_user", return_value=patient),
            patch("karma.app.require_user", return_value=patient),
            patch("karma.app.require_staff", return_value=doctor),
            patch("karma.app._clinician_row", return_value={"id": doctor.id, "name": doctor.name}),
            patch.object(app.state, "azure", language, create=True),
        ):
            try:
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                    response = await client.post("/api/session/start", json={"force_new": True, "assigned_to": doctor.id, "age": patient_age})
                    self.assertEqual(response.status_code, 200, response.text)
                    body = response.json()
                    sid = body["session"]["id"]
                    self.assertEqual(SESSIONS[sid].mood_route_version, CURRENT_MOOD_ROUTE)
                    if mood_route_version:
                        # Published traces retain their versioned interview route.
                        SESSIONS[sid].mood_route_version = mood_route_version
                    self.assertEqual(SESSIONS[sid].current_qid, "M00")
                    seen = []
                    trace = []
                    resumed = False
                    while not body["done"]:
                        session = SESSIONS[sid]
                        qid = session.current_qid
                        if expected_demo:
                            demo_step = expected_demo["steps"][len(seen)]
                            self.assertEqual(qid, demo_step["id"], "Demo question order")
                            self.assertIn(demo_step["text"], body["assistant"], qid)
                            if demo_step.get("prompt"):
                                self.assertEqual(demo_step["prompt"], body["assistant"], qid)
                            self.assertEqual(body["chips"], [label for label, _ in demo_step["options"]], qid)
                            self.assertEqual(body["module"]["title"], demo_step["category"], qid)
                        form = body["session"].get("answer_form")
                        if form and resume_on_form and not resumed and (resume_on_form is True or form["question_id"] == resume_on_form):
                            pending, prompt = qid, body["assistant"]
                            SESSIONS.pop(sid)
                            response = await client.post("/api/session/start",json={"session_id":sid})
                            self.assertEqual(response.status_code,200,response.text)
                            body = response.json()
                            session = SESSIONS[sid]
                            self.assertTrue(body["resumed"])
                            self.assertEqual(session.current_qid,pending)
                            self.assertEqual(body["assistant"],prompt)
                            self.assertEqual(body["session"]["answer_form"],form)
                            resumed = True
                        self.assertEqual(body["chips"], [] if form else [label for label, _ in chip_options_for(qid)], qid)
                        module = module_spec_for_qid(qid)
                        active_count = sum(item in session.required_ids() for item in (module or {}).get("qids", []))
                        self.assertEqual(body["module"]["question_count"], active_count, f"Module count at {qid}")
                        self.assertNotIn(qid, seen, f"Question repeated in HTTP flow: {qid}")
                        seen.append(qid)
                        self.assertLess(len(seen), 200, "Interview did not terminate")
                        self.assertIn(qid, values, f"Unexpected question {qid}")
                        desired = values[qid]
                        if qid in values.get("__responses", {}):
                            reply = values["__responses"][qid]["raw"]
                        elif form:
                            from karma.chronic_features import serialize_form
                            selections = {}
                            for field in form["fields"]:
                                if form.get("kind")=="exposure":
                                    selections[field["id"]]=desired if field["id"]=="episode" else values.get("__chronic_exposure",{}).get(qid,{}).get(field["id"],"None" if field["id"]=="timeline" else "NO")
                                    continue
                                if form.get("kind") == "adjustment":
                                    selections[field["id"]] = values["__stressor"][qid][field["id"]]
                                    continue
                                if form.get("kind") == "course":
                                    chronic_value = desired
                                elif form.get("kind") == "impact":
                                    chronic_value = values.get("__chronic_impact", {}).get(field["id"], "NONE_OR_MINIMAL" if field["id"] == "functioning" else "NO")
                                else:
                                    chronic_value = values.get("__chronic", {}).get(field["id"], "ABSENT")
                                selections[field["id"]] = next(option["value"] for option in field["options"] if
                                    (option.get("episode_value") == desired if field["id"] == "episode" else option["value"] == chronic_value))
                            reply = serialize_form(form, selections)
                            if form.get("kind") == "adjustment":
                                desired = reply
                        elif MVP_QUESTIONS[qid].answer_kind == AnswerKind.FREE_TEXT:
                            reply = desired
                        else:
                            options = [label for label, value in chip_options_for(qid) if value == desired]
                            self.assertTrue(options, f"No button mapping for {qid}={desired}")
                            reply = options[0]
                            self.assertIn(reply, body["chips"])
                        trace.append(dict(id=qid, text=patient_facing_text(qid, lifetime_mania_period=session.answers.get("B27", {}).get("value") == "YES", patient_age=session.patient_age, answers=session.answers, mood_route_version=session.mood_route_version),
                                          prompt=body["assistant"], category=module["title"],
                                          options=[] if form else list(chip_options_for(qid)), selected=reply, value=desired,
                                          feature=MVP_QUESTIONS[qid].feature,
                                          answer_form=deepcopy(form),
                                          scope=MVP_QUESTIONS[qid].metadata.get("episode_scope", "")))
                        response = await client.post("/api/session/message", json={
                            "session_id": sid, "text": reply, "want_chips": True,
                        })
                        self.assertEqual(response.status_code, 200, f"{qid}: {response.text}")
                        body = response.json()
                        self.assertEqual(body["session"]["id"], sid)
                        session = SESSIONS[sid]
                        trace[-1]["stored"] = deepcopy(session.answers[qid])
                        trace[-1]["next_question_id"]=session.current_qid
                        if qid not in {"D22", "B30"}:
                            self.assertEqual(session.answers[qid]["value"], desired, qid)
                        if qid == "MEDC01_ACT" and not resumed and not body["done"]:
                            pending = session.current_qid
                            turn_count = len(session.turns)
                            SESSIONS.pop(sid)
                            response = await client.post("/api/session/start", json={"session_id": sid})
                            self.assertEqual(response.status_code, 200, response.text)
                            body = response.json()
                            self.assertTrue(body["resumed"])
                            self.assertEqual(SESSIONS[sid].current_qid, pending)
                            self.assertEqual(len(SESSIONS[sid].turns), turn_count)
                            resumed = True
                    self.assertTrue(body["session"]["complete"])
                    if expected_primary is None:
                        expected_primary = body["session"]["diagnosis"]
                    self.assertEqual(body["session"]["diagnosis"], expected_primary)
                    session = SESSIONS[sid]
                    self.assertEqual(session.diagnosis_report["primary"], expected_primary)
                    if expected_demo:
                        self.assertEqual(len(seen), len(expected_demo["steps"]))
                        self.assert_demo_report(session.diagnosis_report, expected_demo["report"])
                    if expected_suffix:
                        self.assertIn(expected_suffix, session.diagnosis_report["diagnosis_label"])
                        self.assertIn(expected_patient_suffix or expected_suffix, body["session"]["patient_summary"])
                    progress = await client.get("/api/patient/progress", params={"session_id": sid})
                    self.assertEqual(progress.status_code, 200, progress.text)
                    self.assertTrue(progress.json()["complete"])
                    self.assertEqual(progress.json()["coverage_pct"], 100)
                    record = await client.get(f"/api/clinician/session/{sid}/record")
                    self.assertEqual(record.status_code, 200, record.text)
                    self.assertEqual(record.json()["record"]["mvp_cds"]["primary"], expected_primary)
                    packet = await client.get(f"/api/clinician/session/{sid}/packet.json")
                    self.assertEqual(packet.status_code, 200, packet.text)
                    before_review = deepcopy(session.diagnosis_report)
                    from karma.notes import _patient_provisional
                    patient_view=_patient_provisional(session)
                    patient_summary = body["session"].get("patient_summary")
                    if review:
                        await review(client, session)
                        updated = await client.get(f"/api/clinician/session/{sid}/record")
                        self.assertEqual(updated.status_code, 200, updated.text)
                        self.assertEqual(
                            updated.json()["record"]["mvp_cds"]["primary"],
                            session.diagnosis_report["primary"],
                        )
                    if expected_primary not in {"Safety urgent", "Safety triggered"}:
                        original = deepcopy(session.diagnosis_report)
                        signed = await client.post(f"/api/clinician/session/{sid}/sign-off", json={
                            "decision": "modify", "comment": "Synthetic clinician correction",
                            "final_diagnosis": "Clinician-corrected synthetic formulation",
                        })
                        self.assertEqual(signed.status_code, 200, signed.text)
                        self.assertEqual(session.diagnosis_report, original)
                    self.assertFalse(language.unexpected_normalizations)
                    self.assertGreater(language.safety_calls, 0)
                    saved = json.loads((Path(directory) / "notes.json").read_text())
                    self.assertIn(sid, saved["by_session"])
                    self.assertEqual(len(saved["by_session"][sid]["transcript"]), len(session.turns))
                    return {"questions": len(seen), "resumed": resumed, "steps": trace, "report": before_review, "reviewed_report": deepcopy(session.diagnosis_report), "patient_summary": patient_summary,"patient_view":patient_view}
            finally:
                if sid:
                    SESSIONS.pop(sid, None)
                    RECORD_CACHE.pop(sid, None)

    async def test_all_published_demo_scenarios_match_live_http_pathway(self):
        page = (Path(__file__).resolve().parents[2] / "public/mood-module-testing.html").read_text()
        data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S).group(1))
        self.assertGreaterEqual(len(data["scenarios"]), 100)
        for scenario in data["scenarios"]:
            with self.subTest(scenario=scenario["title"]):
                values = {step["id"]: step["value"] for step in scenario["steps"]}
                values.update(scenario.get("inputs",{}))
                values["__responses"] = scenario.get("responses", {})
                async def review(client, session):
                    if not scenario["after"]:
                        return
                    from mood_demo_reviews import apply_actions
                    await apply_actions(client, session, scenario["actions"])
                    self.assert_demo_report(session.diagnosis_report, scenario["after"]["report"])
                await self.run_interview(values, scenario["report"]["primary"], review=review, expected_demo=scenario, mood_route_version=data["version"])

    async def test_chronic_mood_frequency_age_scope_through_http(self):
        reply = "I felt irritable all day every day."
        for age, value, status in ((16, "YES", "supported"), (30, "UNSURE", "uncertain"), (None, "UNSURE", "uncertain")):
            with self.subTest(age=age):
                values = interview_values(PDD01=value)
                values["__responses"] = {"PDD01": {"value": "YES", "raw": reply}}
                result = await self.run_interview(values, "Bipolar II", patient_age=age)
                finding = result["report"]["chronic_mood"]
                self.assertEqual(finding["status"], status)
                step = next(item for item in result["steps"] if item["id"] == "PDD01")
                self.assertEqual("persistently irritable" in step["prompt"], age == 16)
                self.assertEqual(step["stored"]["asked"], step["prompt"])
                self.assertEqual(finding["age_at_assessment"], age)

    async def test_chronic_duration_condition_and_age_threshold_through_http(self):
        for age, text, status in ((30,"2 years","met"),(30,"18 months","below_threshold"),
                                  (16,"1 year","met"),(None,"3 years","unresolved"),
                                  (30,"18 to 30 months","unresolved"),(30,"UNSURE","unresolved")):
            with self.subTest(age=age, text=text):
                result = await self.run_interview(interview_values(PDD01="YES", PDD02=text), "Bipolar II", patient_age=age)
                ids = [step["id"] for step in result["steps"]]
                self.assertEqual(ids[ids.index("PDD01") + 1], "PDD02")
                finding = result["report"]["chronic_mood"]["duration"]
                self.assertEqual(finding["status"], status)
                self.assertEqual(finding["reported_timeline"], text)
        values = interview_values(PDD01="YES")
        values["__responses"] = {"PDD01": {"value": "YES", "raw": "Low most of the day on most days for 3 years."}}
        result = await self.run_interview(values, "Bipolar II", patient_age=30)
        self.assertNotIn("PDD02", [step["id"] for step in result["steps"]])
        self.assertEqual(result["report"]["chronic_mood"]["duration"]["source_question_id"], "PDD01")

    async def test_shared_symptom_controls_capture_chronic_domains_in_existing_turns(self):
        for changes, expected_count in (({"energy":"PRESENT","sleep":"PRESENT"},2),
                                         ({"self_esteem":"PRESENT","hopelessness":"PRESENT"},2),({},0)):
            with self.subTest(changes=changes):
                values = interview_values(PDD01="YES", PDD02="3 years")
                values["__chronic"] = changes
                result = await self.run_interview(values,"Bipolar II",patient_age=30)
                associated = result["report"]["chronic_mood"]["associated_features"]
                self.assertEqual(associated["confirmed_count"],expected_count)
                self.assertEqual(associated["status"],"met" if expected_count >= 2 else "not_met")
                ids = [step["id"] for step in result["steps"]]
                self.assertLess(ids.index("PDD02"),ids.index("D14"))
                for qid in ("D03","D04","D10","D12","D14"):
                    self.assertEqual(ids.count(qid),1)
                    stored = next(step["stored"] for step in result["steps"] if step["id"] == qid)
                    self.assertIn("chronic_features",stored)

    async def test_resume_preserves_pending_shared_symptom_controls(self):
        values = interview_values(PDD01="YES",PDD02="3 years")
        values["__chronic"] = {"self_esteem":"PRESENT","hopelessness":"PRESENT"}
        result = await self.run_interview(values,"Bipolar II",patient_age=30,resume_on_form=True)
        self.assertTrue(result["resumed"])
        self.assertEqual(result["report"]["chronic_mood"]["associated_features"]["confirmed_count"],2)

    async def test_longest_chronic_gap_through_http(self):
        for value, reply, expected in (("NO_GAP","No symptom-free stretch","met"),
                                       ("UP_TO_TWO_MONTHS","Two months or less","met"),
                                       ("2 months","2 months","met"),
                                       ("OVER_TWO_MONTHS","Longer than two months","not_met"),
                                       ("1 to 3 months","1 to 3 months","unresolved"),
                                       ("3 months but some symptoms remained","3 months but some symptoms remained","unresolved"),
                                       ("UNSURE","Not sure","unresolved")):
            with self.subTest(reply=reply):
                values = interview_values(PDD01="YES",PDD02="3 years",PDD03=value)
                values["__responses"] = {"PDD03":{"value":value,"raw":reply}}
                result = await self.run_interview(values,"Bipolar II",patient_age=30)
                finding = result["report"]["chronic_mood"]["persistence"]
                self.assertEqual(finding["status"],expected)
                self.assertEqual(finding["reported_interval"],reply)
                self.assertEqual(finding["source_question_id"],"PDD03")
                ids = [step["id"] for step in result["steps"]]
                self.assertEqual(ids.count("PDD03"),1)
                self.assertLess(ids.index("D10"),ids.index("PDD03"))

    async def test_explicit_longest_gap_reuse_and_conditional_skip_through_http(self):
        text = "3 years; longest symptom-free interval was 2 months"
        result = await self.run_interview(interview_values(PDD01="YES",PDD02=text),"Bipolar II",patient_age=16)
        self.assertNotIn("PDD03",[step["id"] for step in result["steps"]])
        self.assertEqual(result["report"]["chronic_mood"]["persistence"]["source_question_id"],"PDD02")
        self.assertEqual(result["report"]["chronic_mood"]["duration"]["status"],"met")
        for finding, span in (("NO","3 years"),("UNSURE","3 years"),("YES","6 months")):
            result = await self.run_interview(interview_values(PDD01=finding,PDD02=span),"Bipolar II",patient_age=30)
            self.assertNotIn("PDD03",[step["id"] for step in result["steps"]])

    async def test_chronic_impact_is_independent_from_episode_impact_through_http(self):
        cases = (
            ("CLEAR_BUT_MANAGEABLE","NO","NONE_OR_MINIMAL","NO","Bipolar II","not_met",True),
            ("NONE_OR_MINIMAL","NO","MAJOR_DISRUPTION","YES","Criteria not established","met",False),
            ("NONE_OR_MINIMAL","YES","NONE_OR_MINIMAL","YES","Bipolar II","met",True),
            ("CLEAR_BUT_MANAGEABLE","NO","UNCERTAIN","UNSURE","Bipolar II","unresolved",True),
        )
        for episode_function,episode_distress,chronic_function,chronic_distress,primary,status,episode_met in cases:
            with self.subTest(episode=(episode_function,episode_distress),chronic=(chronic_function,chronic_distress)):
                values = interview_values(PDD01="YES",PDD02="3 years",F07=episode_function,F08=episode_distress)
                if primary == "Criteria not established":
                    values.update(B01="NO")
                values["__chronic_impact"] = {"functioning":chronic_function,"distress":chronic_distress}
                result = await self.run_interview(values,primary,patient_age=30)
                impact = result["report"]["chronic_mood"]["impact"]
                self.assertEqual(impact["status"],status)
                self.assertIs(result["report"]["criteria"]["major_depressive_episode"]["distress_or_impairment"],episode_met)
                ids = [step["id"] for step in result["steps"]]
                self.assertEqual(ids.count("F07"),1)
                self.assertEqual(ids.count("F08"),1)
                for qid in ("F07","F08"):
                    stored = next(step["stored"] for step in result["steps"] if step["id"] == qid)
                    self.assertIn("chronic_impact",stored)
                    self.assertNotIn("chronic_features",stored)

    async def test_pending_chronic_impact_form_survives_http_resume(self):
        values = interview_values(PDD01="YES",PDD02="3 years")
        values["__chronic_impact"] = {"functioning":"NONE_OR_MINIMAL","distress":"YES"}
        result = await self.run_interview(values,"Bipolar II",patient_age=30,resume_on_form="F08")
        self.assertTrue(result["resumed"])
        impact = result["report"]["chronic_mood"]["impact"]
        self.assertTrue(impact["distress_or_impairment"])
        self.assertFalse(impact["impairment"])
        self.assertTrue(impact["distress"])

    async def test_pdd_course_patterns_with_and_without_full_current_mde_through_http(self):
        for full,code in ((True,"PERSISTENT_MDE"),(True,"INTERMITTENT_CURRENT"),
                          (False,"PURE_DYSTHYMIC"),(False,"INTERMITTENT_NO_CURRENT")):
            with self.subTest(code=code):
                values = interview_values(B01="NO",PDD01="YES",PDD02="3 years",PDD04=code)
                if not full:
                    values.update({qid:"ABSENT" for qid in ("D02","D10","D11","D12","D14","D16","D17")})
                result = await self.run_interview(values,"MDD" if full else "Criteria not established",
                    patient_age=30,resume_on_form="PDD04")
                course = result["report"]["chronic_mood"]["course_assessment"]
                self.assertEqual(course["status"],"supported")
                self.assertEqual(course["reported_choice"],code)
                self.assertEqual(course["current_mde"]["state"],"present" if full else "absent")
                self.assertTrue(course["requires_clinician_validation"])
                self.assertTrue(result["resumed"])
                ids = [step["id"] for step in result["steps"]]
                self.assertEqual(ids.count("PDD04"),1)
                if not full:
                    self.assertNotIn("E04",ids)

    async def test_stressor_branch_skip_uncertain_ongoing_and_ended_through_http(self):
        for gate,ongoing,persistence,expected in (("NO",None,None,"not_supported"),
            ("UNSURE",None,None,"unresolved"),("YES","YES",None,"possible_adjustment_requires_clinician_review"),
            ("YES","NO","WITHIN_SIX_MONTHS","possible_adjustment_requires_clinician_review"),
            ("YES","NO","OVER_SIX_MONTHS","not_supported")):
            with self.subTest(gate=gate,ongoing=ongoing,persistence=persistence):
                values = interview_values(B01="NO",ST01=gate,ST03=ongoing)
                values.update({qid:"ABSENT" for qid in ("D02","D10","D11","D12","D14","D16","D17")})
                values["__stressor"] = {
                    "ST02":{"stressor":"Job loss","stressor_start":"2024-01-01","symptom_start":"2024-02-01","onset":"WITHIN_THREE_MONTHS","scope":"EPISODE"},
                    "ST04":{"ended":"2025-01-01","persistence":persistence}}
                result = await self.run_interview(values,"Criteria not established",patient_age=30,
                    resume_on_form="ST04" if ongoing == "NO" else "ST02")
                ids = [row["id"] for row in result["steps"] if row["id"].startswith("ST")]
                self.assertEqual(ids,["ST01"] if gate != "YES" else ["ST01","ST02","ST03"]+(["ST04"] if ongoing == "NO" else []))
                adjustment = result["report"]["adjustment_assessment"]
                self.assertEqual(adjustment["status"],expected)
                self.assertFalse(adjustment["criteria_established"])
                self.assertFalse(result["report"]["pdd_assessment"]["diagnosis_confirmed"])
                self.assertTrue(result["report"]["diagnostic_completion"]["interview_complete"])
                self.assertNotIn("F43",result["patient_summary"] or "")
                if gate == "YES":
                    self.assertTrue(result["resumed"])

    async def test_clear_bipolar_ii(self):
        await self.run_interview(interview_values(), "Bipolar II", "current episode depressed")

    async def test_recurrent_mdd_course_through_live_questions(self):
        await self.run_interview(interview_values(
            B01="NO", E04="YES", E01=2, E02="YES", E03="AT_LEAST_TWO_MONTHS",
        ), "MDD", "recurrent", expected_patient_suffix="separate qualifying depressive episodes")

    async def test_distress_without_functional_impairment_supports_mdd(self):
        await self.run_interview(interview_values(
            B01="NO", F07="NONE_OR_MINIMAL", F08="YES",
        ), "MDD", "single episode", expected_patient_suffix="significant emotional distress")

    async def test_seasonal_and_peripartum_positive_screens_complete_without_auto_confirmation(self):
        await self.run_interview(interview_values(
            B01="NO", SEA01="YES", SEA02="YES", SEA03="YES",
            SEA04="Low periods in winter, improving in spring across several years",
            PP01="YES", PP02="POSTPARTUM", PP03="Six weeks after delivery",
        ), "MDD", "single episode", expected_patient_suffix="one qualifying depressive episode")

    async def test_bipolar_ii_with_mixed_features_and_anxious_distress(self):
        values = interview_values(MX01_DEP="YES", MX_B05_DEP="PRESENT", MX_B06_DEP="PRESENT",
                                  MX_B08_DEP="PRESENT", A01_DEP="PRESENT", A02_DEP="PRESENT")
        result = await self.run_interview(values, "Bipolar II", "with mixed features, with anxious distress")
        self.assertTrue(result["resumed"])

    async def test_mdd_with_mixed_features(self):
        values = interview_values(B01="NO", MX01_DEP="YES", MX02_DEP="NO",
                                  MX_B05_DEP="PRESENT", MX_B06_DEP="PRESENT", MX_B08_DEP="PRESENT")
        await self.run_interview(values, "MDD", "with mixed features")

    async def test_most_recent_hypomanic_episode(self):
        await self.run_interview(interview_values(D21="PAST", B23="PAST"), "Bipolar II", "most recent episode hypomanic")

    async def test_lifetime_mania_routes_to_bipolar_i(self):
        await self.run_interview(interview_values(B26="YES", B27="YES", B03=14, B20="PRESENT"), "Bipolar I")

    async def test_short_activation_and_unknown_functional_change(self):
        await self.run_interview(interview_values(B03=3), "MDD")
        await self.run_interview(interview_values(B29="UNSURE"), "Complete bipolar assessment")

    async def test_irritable_only_threshold(self):
        values = interview_values(B05="ABSENT", B16="PRESENT", B06="PRESENT", B02="PRESENT",
                                  B08="PRESENT", B09="ABSENT", B11="ABSENT", B12="ABSENT", B13="ABSENT")
        await self.run_interview(values, "MDD")
        await self.run_interview({**values, "B09": "PRESENT"}, "Bipolar II")

    async def test_depressive_period_causal_hold_and_clinician_review(self):
        values = interview_values(SUB01_DEP="YES", SUB05_DEP="Not sure", SUB02_DEP="BEFORE",
                                  SUB03_DEP="YES", SUB04_DEP="UNCHANGED", SUB06_DEP="YES")
        async def review(client, session):
            evidence = session.mood_assessment()["episode_exclusions"]["assessed_depression"]["evidence_hash"]
            response = await client.post(f"/api/clinician/session/{session.id}/causality-review", json={
                "episode_scope": "assessed_depression", "source": "substance",
                "decision": "UNLIKELY", "rationale": "Synthetic clinician review of the episode evidence",
                "evidence_hash": evidence,
            })
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["assessment"]["primary"], "Bipolar II")
        await self.run_interview(values, "Causality hold", review=review)

    async def test_untreated_ongoing_illness_skips_inapplicable_questions(self):
        values = interview_values(MEDC01_DEP="YES", MEDC06_DEP="Not sure", MEDC02_DEP="YES",
                                  MEDC03_DEP="NO", MEDC07_DEP="AFTER", MEDC10_DEP="NO",
                                  MEDC11_DEP="NO", MEDC05_DEP="NO", MEDC09_DEP="YES")
        # No treatment-response or recovery-response values are supplied. If the
        # HTTP route asks either, run_interview fails at the unexpected question.
        await self.run_interview(values, "Causality hold")

    async def test_single_medication_onset_and_unknown_cessation(self):
        values = interview_values(MED01_ACT="YES", MED05_ACT="Not sure", MED07_ACT="BEFORE",
                                  MED03_ACT="UNSURE", MED04_ACT="YES")
        await self.run_interview(values, "Causality hold")

    async def test_psychosis_review(self):
        values = interview_values(P01="PRESENT", P02="NO", P03="YES", P05=14, P06="ABSENT")
        async def review(client, session):
            response = await client.post(f"/api/clinician/session/{session.id}/psychosis-review", json={
                "decision": "NO_BETTER_EXPLANATION", "rationale": "Synthetic clinician assessment of competing explanations",
                "evidence_hash": session.mood_assessment()["psychosis_timing"]["evidence_hash"],
            })
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["assessment"]["primary"], "Bipolar II")
        await self.run_interview(values, "Psychosis review", review=review)

    async def test_late_current_safety_risk_uses_urgent_stop(self):
        values = interview_values(D21="PAST", B23="CURRENT", MX01_ACT="YES",
                                  MX_D18_ACT="PRESENT", SR13="ABSENT")
        await self.run_interview(values, "Safety urgent")
