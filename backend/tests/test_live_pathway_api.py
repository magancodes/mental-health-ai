"""Synthetic interviews through the same HTTP endpoints used by the patient app."""

import json
import re
from copy import deepcopy
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from karma.app import app, RECORD_CACHE
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, DEFERRED_MOOD_QUESTIONS, MIXED_SYMPTOMS, MVP_QUESTIONS, PMDD_EXCLUSIONS_ROUTE, AnswerKind, chip_options_for, patient_facing_text
from karma.normalizer import SYSTEM_PROMPT as NORMALIZER_SYSTEM
from karma.safety_scan import SYSTEM as SAFETY_SYSTEM
from karma.session import SESSIONS, Turn
from karma.notes import module_spec_for_qid, refresh_and_save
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
                return {"normalized": item["value"], "evidence": item["raw"], "details": item.get("details", {}), "menstrual_timing": item.get("menstrual_timing", {}), "menstrual_symptoms": item.get("menstrual_symptoms", {}), "menstrual_impact": item.get("menstrual_impact", {}), "menstrual_comparison": item.get("menstrual_comparison", {})}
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
        "B31": "YES", "SR14": "ABSENT", "B32": "UNSURE", "B33": "UNSURE",
        "D22": "2025-03", "B30": "2025-09",
        "MX01_DEP": "NO", "MX01_ACT": "NO",
        "MX02_DEP": "YES", "MX03_DEP": "YES", "MX03_ACT": "YES",
        "E04": "NO",
        "F08": "NO",
        "PM00": "NO",
        "PM01": "NO", "PM02": "UNSURE", "PM03": "UNSURE", "PM04": "UNSURE",
        "PM05": "ABSENT", "PM06": "ABSENT", "PM07": "ABSENT", "PM_REVIEW": "ABSENT", "PM08":0,"PM09":"UNSURE",
        "PM_COMPARE":"RECORDED", "PM_DEP_REL":"RECORDED", "PM_ACT_REL":"RECORDED", "PM_CHRONIC_REL":"RECORDED",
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
    from karma.mood_mvp_questions import SCOPED_RULE_OUT_QUESTIONS
    for qid in SCOPED_RULE_OUT_QUESTIONS:
        if qid.endswith("_PM"):
            values[qid]="NO" if qid[:-3] in {"SUB01","MED01","MEDC01"} else "UNSURE"
    values.update(overrides)
    return values


class LivePathwayApiTests(unittest.IsolatedAsyncioTestCase):
    def assert_demo_report(self, actual, expected):
        for key in ("primary", "diagnosis_label", "episode_classification", "assessment_status",
                    "route_complete", "statuses", "missing_information", "differential"):
            self.assertEqual(actual.get(key), expected.get(key), key)
        for feature in ("anxious_distress", "mixed_features"):
            for key, value in (expected.get(feature) or {}).items():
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
        for key in ("course_assessment", "depressive_details", "specifiers", "context_specifiers", "psychotic_features", "module_routes", "assessed_activation_episode", "remission_assessment", "depressive_period_explanation","chronic_mood","pdd_assessment","chronic_exclusions","adjustment_assessment","diagnostic_completion","menstrual_timing","menstrual_symptoms","menstrual_impact","menstrual_differentiation","menstrual_exclusions","pmdd_assessment","consolidated_formulation"):
            self.assertEqual(stable(actual.get(key)), stable(expected.get(key)), key)
        self.assertEqual(stable(actual),stable(expected),"Complete published diagnosis report")

    async def run_interview(self, values, expected_primary, expected_suffix="", review=None, expected_demo=None, expected_patient_suffix=None, mood_route_version=None, patient_age=None, resume_on_form=False, resume_on_question=None):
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
            # Historical fixture replays exercise their saved rules and forms.
            patch("karma.interviewer._upgrade_resumed_mood_session")
            if mood_route_version == PMDD_EXCLUSIONS_ROUTE else nullcontext(),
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
                        if qid == resume_on_question and not resumed:
                            pending_prompt = body["assistant"]
                            stored_answers = deepcopy(session.answers)
                            SESSIONS.pop(sid)
                            response = await client.post("/api/session/start", json={"session_id": sid})
                            self.assertEqual(response.status_code, 200, response.text)
                            body = response.json()
                            session = SESSIONS[sid]
                            self.assertTrue(body["resumed"])
                            self.assertEqual(session.current_qid, qid)
                            self.assertEqual(session.answers, stored_answers)
                            self.assertEqual(body["assistant"], pending_prompt)
                            self.assertEqual(session.mood_route_version, mood_route_version or CURRENT_MOOD_ROUTE)
                            resumed = True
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
                        selections = None
                        if qid in values.get("__responses", {}):
                            reply = values["__responses"][qid]["raw"]
                        elif form:
                            from karma.chronic_features import serialize_form
                            selections = {}
                            for field in form["fields"]:
                                if field["id"] in values.get("__form_values",{}).get(qid,{}):
                                    selections[field["id"]]=values["__form_values"][qid][field["id"]]
                                    continue
                                if form.get("kind") == "brief_activation_history":
                                    selections[field["id"]] = "UNSURE"
                                    continue
                                if field.get("scope") == "menstrual_exposure":
                                    default="None" if field.get("type")=="text" else "UNSURE" if field["id"].startswith("known_") else "NO"
                                    selections[field["id"]]=values.get("__menstrual_exposure",{}).get(qid,{}).get(field["key"],default)
                                    if qid.endswith("_PM") and field["key"]=="exposure":
                                        selections[field["id"]]=desired
                                    continue
                                if field.get("scope") == "menstrual_comparison":
                                    selections[field["id"]] = (values.get("__outside_window", {}).get(field["id"], "CLEAR") if qid=="PM_COMPARE"
                                        else values.get("__cycle_relations", {}).get(qid,"UNSURE"))
                                    continue
                                if field.get("scope") == "menstrual_impact":
                                    selections[field["id"]] = values.get("__menstrual_impact", {}).get(field["impact_kind"], "NONE_OR_MINIMAL" if field["impact_kind"] == "functioning" else "NO")
                                    continue
                                if field.get("scope") == "premenstrual":
                                    selections[field["id"]] = values.get("__menstrual", {}).get(field["domain"], "ABSENT")
                                    continue
                                if form.get("kind") == "menstrual_timing":
                                    from karma.menstrual_timing import broad_value
                                    override = values.get("__menstrual_timing", {}).get(qid)
                                    selections[field["id"]] = override or next(option["value"] for option in field["options"]
                                        if broad_value(qid, {"value": option["value"]}) == desired)
                                    continue
                                if form.get("kind")=="exposure" or (form.get("base_form") or {}).get("kind")=="exposure":
                                    selections[field["id"]]=desired if field["id"]=="episode" else values.get("__chronic_exposure",{}).get(qid,{}).get(field["id"],"None" if field["id"]=="timeline" else "NO")
                                    continue
                                if form.get("kind") == "adjustment":
                                    selections[field["id"]] = values["__stressor"][qid][field["id"]]
                                    continue
                                if form.get("kind") == "course":
                                    chronic_value = desired
                                elif form.get("kind") == "impact" or (form.get("base_form") or {}).get("kind") == "impact":
                                    chronic_value = values.get("__chronic_impact", {}).get(field["id"], "NONE_OR_MINIMAL" if field["id"] == "functioning" else "NO")
                                else:
                                    chronic_value = values.get("__chronic", {}).get(field["id"], "ABSENT")
                                selections[field["id"]] = next(option["value"] for option in field["options"] if
                                    (option.get("episode_value") == desired if field["id"] == "episode" else option["value"] == chronic_value))
                            reply = serialize_form(form, selections)
                            if form.get("kind") in {"menstrual_timing", "brief_activation_history"} or qid in values.get("__form_values",{}):
                                from karma.chronic_features import parse_form_reply
                                desired = parse_form_reply(form,reply)["normalized"]
                            if form.get("kind") == "shared_symptoms" and not form.get("base_form"):
                                from karma.menstrual_symptoms import primary_value
                                desired = primary_value({f["domain"]:{"value":selections[f["id"]]} for f in form["fields"]})
                            if form.get("kind") == "adjustment":
                                desired = reply
                        elif MVP_QUESTIONS[qid].answer_kind == AnswerKind.FREE_TEXT:
                            reply = desired
                        else:
                            options = [label for label, value in chip_options_for(qid) if value == desired]
                            self.assertTrue(options, f"No button mapping for {qid}={desired}")
                            reply = options[0]
                            self.assertIn(reply, body["chips"])
                        if form and form.get("kind")=="menstrual_exposure_details":
                            desired=reply
                        input_mode = "form" if selections is not None else "chip" if reply in body["chips"] else "text"
                        trace.append(dict(id=qid, text=patient_facing_text(qid, lifetime_mania_period=session.answers.get("B27", {}).get("value") == "YES", patient_age=session.patient_age, answers=session.answers, mood_route_version=session.mood_route_version),
                                          prompt=body["assistant"], category=module["title"],
                                          options=[] if form else list(chip_options_for(qid)), selected=reply, value=desired,
                                          feature=MVP_QUESTIONS[qid].feature, input_mode=input_mode, selections=selections,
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
                        if qid == "MEDC01_ACT" and not resumed and not body["done"] and not resume_on_question and not resume_on_form:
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
                    final_response = {key: body["session"].get(key) for key in (
                        "complete", "diagnosis", "patient_summary", "patient_topic", "safety_disposition", "coverage_pct",
                    )}
                    final_response["assistant"] = body["assistant"]
                    if expected_demo and "final_response" in expected_demo:
                        self.assertEqual(final_response, expected_demo["final_response"])
                    if session.mood_route_version == CURRENT_MOOD_ROUTE:
                        self.assertFalse(set(seen) & DEFERRED_MOOD_QUESTIONS)
                    record = await client.get(f"/api/clinician/session/{sid}/record")
                    self.assertEqual(record.status_code, 200, record.text)
                    self.assertEqual(record.json()["record"]["mvp_cds"]["primary"], expected_primary)
                    packet = await client.get(f"/api/clinician/session/{sid}/packet.json")
                    self.assertEqual(packet.status_code, 200, packet.text)
                    before_review = deepcopy(session.diagnosis_report)
                    from karma.notes import _patient_provisional
                    patient_view=_patient_provisional(session)
                    patient_summary = body["session"].get("patient_summary")
                    if expected_demo:
                        self.assertEqual(patient_view,expected_demo["patient_view"],"Published patient outcome")
                        self.assertEqual(patient_summary,expected_demo["patient_summary"],"Published patient summary")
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
                    return {"record_cds":record.json()["record"]["mvp_cds"],"packet":packet.json(),"questions": len(seen), "resumed": resumed, "steps": trace, "report": before_review, "reviewed_report": deepcopy(session.diagnosis_report), "patient_summary": patient_summary,"patient_view":patient_view,"final_response":final_response}
            finally:
                if sid:
                    SESSIONS.pop(sid, None)
                    RECORD_CACHE.pop(sid, None)

    async def replay_published_scenario(self, scenario, version, reference_date=None):
        from datetime import date
        values = {step["id"]: step["value"] for step in scenario["steps"]}
        values.update(scenario.get("inputs",{}))
        values["__responses"] = scenario.get("responses", {})
        async def review(client, session):
            if not scenario["after"]:
                return
            from mood_demo_reviews import apply_actions
            trail=await apply_actions(client, session, scenario["actions"])
            self.assertEqual(len(trail),len(scenario["after"]["trail"]),"Review stage count")
            for actual,expected in zip(trail,scenario["after"]["trail"]):
                self.assert_demo_report(actual["report"],expected["report"])
                self.assertEqual(actual["patient_view"],expected["patient_view"],"Patient outcome at clinician review stage")
                if 'clinician_view' in expected:
                    from check_published_mood_demo import stable
                    self.assertEqual(stable(actual['clinician_view']),stable(expected['clinician_view']),"Clinician record and packet at review stage")
            self.assert_demo_report(session.diagnosis_report, scenario["after"]["report"])
        # These are historical snapshots. Replay relative windows at their own
        # assessment date, while preserving every date/criterion assertion.
        from karma.chronic_duration import reference_date as current_reference_date
        reference=(((scenario["report"].get("chronic_mood") or {}).get("course_assessment") or {}).get("review_window") or {}).get("end") or reference_date or current_reference_date()
        with (
            patch("karma.chronic_duration.reference_date",return_value=reference),
            patch("karma.chronic_course.reference_date",return_value=reference),
            patch("karma.adjustment.reference_date",return_value=reference),
            patch("karma.normalizer._end_date_reference",side_effect=lambda spec:date.fromisoformat(spec.metadata.get("end_date_reference") or reference)),
        ):
            return await self.run_interview(values, scenario["report"]["primary"], review=review, expected_demo=scenario,
                                            mood_route_version=version, patient_age=scenario.get("intake", {}).get("age"),
                                            resume_on_form=scenario.get("intake", {}).get("resume_on_form", False))

    async def test_all_published_demo_scenarios_match_live_http_pathway(self):
        from mood_demo_data import read_page
        data = read_page(Path(__file__).resolve().parents[2] / "public/mood-module-testing.html")
        self.assertTrue(50 <= len(data["client_scenarios"]) <= 100)
        from datetime import datetime
        from zoneinfo import ZoneInfo
        reference=datetime.fromisoformat(data["generated_at"]).astimezone(ZoneInfo("Asia/Kolkata")).date().isoformat()
        for scenario in data["scenarios"]:
            with self.subTest(scenario=scenario["title"]):
                await self.replay_published_scenario(scenario,data["version"],reference_date=reference)

    async def test_menstrual_applicability_and_pattern_gates_through_http(self):
        cases = (
            ("NO", "YES", ["PM00"]),
            ("YES", "NO", ["PM00", "PM01"]),
            ("YES", "YES", ["PM00", "PM01", "PM02", "PM03", "PM04"]),
            ("YES", "UNSURE", ["PM00", "PM01", "PM02", "PM03", "PM04"]),
            ("UNSURE", "YES", ["PM00", "PM01", "PM02", "PM03", "PM04"]),
        )
        for applicable, pattern, expected in cases:
            with self.subTest(applicable=applicable, pattern=pattern):
                result = await self.run_interview(
                    interview_values(PM00=applicable, PM01=pattern, PM02="YES", PM03="NO", PM04="UNSURE"),
                    "Bipolar II", resume_on_question="PM03" if len(expected) == 5 else None,
                )
                rows = [row for row in result["steps"] if row["id"] in {"PM00","PM01","PM02","PM03","PM04"}]
                self.assertEqual([row["id"] for row in rows], expected)
                for row in rows:
                    self.assertEqual(row["category"], "Menstrual pattern")
                    self.assertEqual(row["stored"]["value"], row["value"])
                    self.assertEqual(row["stored"]["evidence"], row["selected"])
                    self.assertEqual(row["stored"]["raw"], row["selected"])
                self.assertNotIn("PMDD", result["report"]["diagnosis_label"])
                if len(expected) == 5:
                    self.assertTrue(result["resumed"])

    async def test_exact_menstrual_timing_context_and_legacy_resume_through_http(self):
        from karma.mood_mvp_questions import PMDD_INTAKE_ROUTE
        cases = (
            ({}, "supported"),
            ({"PM01": "WORSEN_FINAL_WEEK"}, "supported"),
            ({"PM01": "OTHER_TIMING"}, "not_met"),
            ({"PM03": "MILDER_BUT_SIGNIFICANT"}, "not_met"),
            ({"PM04": "INSUFFICIENT_CYCLES"}, "unresolved"),
        )
        from karma.menstrual_timing import broad_value
        for changes, expected in cases:
            with self.subTest(changes=changes):
                selections = {"PM01": "ONSET_FINAL_WEEK", "PM02": "WITHIN_FEW_DAYS",
                              "PM03": "MINIMAL_OR_ABSENT", "PM04": "MAJORITY", **changes}
                values = interview_values(PM00="YES", **{qid: broad_value(qid, {"value": code}) for qid, code in selections.items()})
                values["__menstrual_timing"] = selections
                result = await self.run_interview(values, "Bipolar II", resume_on_question="PM03")
                context = result["report"]["menstrual_context"]
                self.assertEqual(context["status"], expected)
                self.assertFalse(context["establishes_pmdd"])
                self.assertEqual([row["value"] for row in context["findings"]], list(selections.values()))
                for step in result["steps"]:
                    if step["id"] in selections:
                        self.assertEqual(step["stored"]["menstrual_timing"]["value"], selections[step["id"]])
                        self.assertEqual(step["stored"]["asked"], step["text"])
        legacy = await self.run_interview(interview_values(PM00="YES", PM01="YES", PM02="YES", PM03="YES", PM04="YES"),
            "Bipolar II", mood_route_version=PMDD_INTAKE_ROUTE, resume_on_question="PM03")
        self.assertEqual(legacy["report"]["menstrual_context"]["status"], "legacy_screen_only")
        step = next(row for row in legacy["steps"] if row["id"] == "PM03")
        self.assertIn("much milder", step["text"])
        self.assertIsNone(step["answer_form"])
        self.assertNotIn("menstrual_timing", step["stored"])

    async def test_premenstrual_symptom_counts_reuse_shared_turns_through_http(self):
        positives = {"depressed_mood", "energy", "sleep", "appetite", "physical"}
        values = interview_values(PM00="YES", PM01="YES", PM02="YES", PM03="YES", PM04="YES")
        values["__menstrual"] = {domain: "CYCLICAL" for domain in positives}
        result = await self.run_interview(values, "Bipolar II", resume_on_form="D03")
        symptoms = result["report"]["menstrual_symptoms"]
        self.assertEqual((symptoms["confirmed_count"], symptoms["core_count"], symptoms["status"]), (5,1,"met"))
        self.assertFalse(symptoms["establishes_pmdd"])
        self.assertNotIn("A01_DEP", [step["id"] for step in result["steps"]])
        review = next(step for step in result["steps"] if step["id"] == "PM_REVIEW")
        self.assertIn("menstrual_anxiety", {field["id"] for field in review["answer_form"]["fields"]})
        for qid in ("D01", "D02", "D03", "D04", "D10", "D12", "B16"):
            rows = [step for step in result["steps"] if step["id"] == qid]
            self.assertEqual(len(rows), 1, qid)
            self.assertEqual(rows[0]["answer_form"]["kind"], "shared_symptoms")
            self.assertTrue(any(field.get("scope")=="premenstrual" for field in rows[0]["answer_form"]["fields"]))
        baseline = await self.run_interview(interview_values(), "Bipolar II")
        for criterion in ("major_depressive_episode", "manic_episode", "hypomanic_episode"):
            for key in ("met", "symptom_met", "associated_count", "domain_count"):
                self.assertEqual(result["report"]["criteria"][criterion].get(key), baseline["report"]["criteria"][criterion].get(key))

    async def test_pmdd_result_and_consolidated_formulation_through_live_pathway(self):
        scenarios=(("YES","CLEAR","provisional_pattern_pending_confirmation"),
                   ("MILD","CLEAR","criteria_not_supported_for_assessed_pattern"),
                   ("YES","PERSISTENT_WORSENING","alternative_pathway_review"))
        for distress,outside,status in scenarios:
            with self.subTest(status=status):
                values=interview_values(PM00="YES",PM01="YES",PM02="YES",PM03="YES",PM04="YES",
                    B01="NO",B26="NO",PDD01="NO",D19="NO",D20="NO",F07="NONE_OR_MINIMAL",F08="NO")
                for qid in ("D01","D02","D03","D04","D10","D11","D12","D14","D16","D17"):
                    values[qid]="ABSENT"
                values["__menstrual"]={domain:"CYCLICAL" for domain in ("anxiety","energy","sleep","appetite","physical")}
                values["__menstrual_impact"]={"distress":distress}
                values["__outside_window"]={"energy":outside}
                result=await self.run_interview(values,"Criteria not established",resume_on_form="PM_COMPARE")
                p=result["report"]["pmdd_assessment"]
                self.assertEqual(p["status"],status)
                self.assertTrue(p["interview_complete"])
                self.assertFalse(p["diagnostically_complete"])
                self.assertFalse(p["diagnosis_established"])
                self.assertIsNone(p["prospective_support"]["confirmed_symptomatic_cycles"])
                self.assertEqual(result["record_cds"]["pmdd_assessment"],p)
                self.assertEqual(result["packet"]["pmdd_assessment"],p)
                self.assertEqual(result["packet"]["consolidated_formulation"],result["report"]["consolidated_formulation"])
                self.assertEqual(result["reviewed_report"]["pmdd_assessment"],p)
                if status=="provisional_pattern_pending_confirmation":
                    self.assertEqual(result["report"]["consolidated_formulation"]["selected_focus"],"PMDD_pattern")
                    anxiety = next(row for row in result["report"]["menstrual_symptoms"]["domains"]
                                   if row["id"] == "anxiety")
                    self.assertEqual(anxiety["state"], "present")
                    self.assertEqual({item["question_id"] for item in anxiety["evidence"]}, {"PM_REVIEW"})
                    self.assertIn("provisional premenstrual",result["patient_summary"])
                    self.assertIn("not a confirmed diagnosis",result["patient_summary"])
                self.assertNotIn("F32.81",result["patient_summary"])

    async def test_menstrual_comparison_reuses_options_and_existing_bipolar_assessment_through_http(self):
        values=interview_values(PM00="YES",PM01="YES",PM02="YES",PM03="YES",PM04="YES")
        values["__menstrual"]={"energy":"CONFINED_TO_WINDOW","depressed_mood":"CYCLICAL"}
        values["__cycle_relations"]={"PM_ACT_REL":"INDEPENDENT","PM_DEP_REL":"NO_TIMING"}
        result=await self.run_interview(values,"Bipolar II",resume_on_form="PM_ACT_REL")
        r=result["report"]["menstrual_differentiation"]
        self.assertEqual(r["status"],"bipolar_pathway")
        self.assertTrue(result["resumed"])
        steps={step["id"]:step for step in result["steps"]}
        fields={f["id"] for f in steps["PM_COMPARE"]["answer_form"]["fields"]}
        self.assertNotIn("energy",fields)
        self.assertIn("depressed_mood",fields)
        self.assertIn("other_mood",fields)
        self.assertEqual(next(p for p in r["period_relations"] if p["id"]=="depression")["value"],"NO_TIMING")
        self.assertFalse(r["establishes_underlying_disorder"])
        self.assertFalse(r["establishes_pmdd"])
        self.assertEqual(len([s for s in result["steps"] if s["id"]=="B03"]),1)

    async def test_chronic_cycle_relation_uses_existing_duration_without_assigning_pdd_through_http(self):
        values=interview_values(PM00="YES",PM01="YES",PM02="YES",PM03="YES",PM04="YES",PDD01="YES",PDD02="3 years")
        values["__menstrual"]={"energy":"PERSISTENT_WORSENING"}
        values["__chronic"]={"energy":"PRESENT"}
        values["__cycle_relations"]={"PM_CHRONIC_REL":"INDEPENDENT"}
        result=await self.run_interview(values,"Bipolar II",patient_age=30,resume_on_form="PM_CHRONIC_REL")
        r=result["report"]["menstrual_differentiation"]
        self.assertTrue(next(p for p in r["period_relations"] if p["id"]=="chronic")["independent"])
        self.assertTrue(r["premenstrual_exacerbation_pattern"])
        self.assertFalse(r["establishes_underlying_disorder"])
        self.assertEqual(result["report"]["chronic_mood"]["duration"]["status"],"met")
        self.assertEqual(len([step for step in result["steps"] if step["id"]=="PDD02"]),1)
        compare_step=next(step for step in result["steps"] if step["id"]=="PM_COMPARE")
        self.assertNotIn("energy",{field["id"] for field in compare_step["answer_form"]["fields"]})

    async def test_persistent_menstrual_comparisons_do_not_invent_an_underlying_diagnosis_through_http(self):
        for outside,expected in (("PERSISTENT_WORSENING",True),("PERSISTENT_NO_WORSENING",False),("SEPARATE_EPISODES",False)):
            with self.subTest(outside=outside):
                values=interview_values(PM00="YES",PM01="YES",PM02="YES",PM03="YES",PM04="YES",
                    B01="NO",B26="NO",PDD01="NO",D19="NO",D20="NO",F07="NONE_OR_MINIMAL",F08="NO")
                for qid in ("D01","D02","D03","D04","D10","D11","D12","D14","D16","D17"):
                    values[qid]="ABSENT"
                values["__menstrual"]={"energy":"CYCLICAL","lability":"CYCLICAL"}
                values["__outside_window"]={"energy":outside}
                result=await self.run_interview(values,"Criteria not established",resume_on_question="PM_COMPARE")
                r=result["report"]["menstrual_differentiation"]
                self.assertIs(r["premenstrual_exacerbation_pattern"],expected)
                self.assertEqual(r["status"],"premenstrual_exacerbation_pattern" if expected else "underlying_disorder_review")
                self.assertFalse(r["establishes_underlying_disorder"])
                ids={step["id"] for step in result["steps"]}
                self.assertTrue(ids.isdisjoint({"PM_ACT_REL","PM_DEP_REL","PM_CHRONIC_REL"}))

    async def test_premenstrual_only_symptoms_do_not_create_an_mde_or_need_other_pathways(self):
        values = interview_values(PM00="YES", PM01="YES", PM02="YES", PM03="YES", PM04="YES",
            B01="NO", B26="NO", PDD01="NO", D19="NO", D20="NO", F07="NONE_OR_MINIMAL", F08="NO")
        for qid in ("D01","D02","D03","D04","D10","D11","D12","D14","D16","D17"):
            values[qid]="ABSENT"
        values["__menstrual"] = {domain:"CYCLICAL" for domain in ("lability","irritability","anxiety","energy","appetite")}
        result=await self.run_interview(values,"Criteria not established",resume_on_question="PM_REVIEW")
        self.assertEqual(result["report"]["menstrual_symptoms"]["confirmed_count"],5)
        self.assertEqual(result["report"]["menstrual_symptoms"]["core_count"],3)
        self.assertEqual(result["report"]["criteria"]["major_depressive_episode"]["domain_count"],0)
        ids=[step["id"] for step in result["steps"]]
        self.assertNotIn("B16",ids)
        self.assertFalse(any(qid.startswith("A01_") for qid in ids))
        review=next(step for step in result["steps"] if step["id"]=="PM_REVIEW")
        self.assertEqual({field["domain"] for field in review["answer_form"]["fields"]},{"irritability","anxiety"})

    async def test_three_context_controls_and_early_activation_scope_followup_through_http(self):
        values=interview_values(PM00="YES",PM01="YES",PM02="YES",PM03="YES",PM04="YES",PDD01="YES",PDD02="3 years")
        values["__chronic"]={"energy":"PRESENT"}
        values["__menstrual"]={"energy":"PERSISTS","lability":"CYCLICAL"}
        result=await self.run_interview(values,"Bipolar II",patient_age=30,resume_on_form="D03")
        step=next(step for step in result["steps"] if step["id"]=="D03")
        self.assertEqual([field["id"] for field in step["answer_form"]["fields"]],["episode","energy","menstrual_energy"])
        self.assertEqual(step["stored"]["chronic_features"]["energy"]["state"],"PRESENT")
        self.assertEqual(step["stored"]["menstrual_symptoms"]["energy"]["value"],"PERSISTS")
        self.assertIn("energy",result["report"]["menstrual_symptoms"]["conflicts"])
        early=interview_values(B26="YES",B27="YES",PM00="YES",PM01="YES",PM02="YES",PM03="YES",PM04="YES")
        early["__menstrual"]={"irritability":"CYCLICAL"}
        result=await self.run_interview(early,None)
        step=next(step for step in result["steps"] if step["id"]=="B16")
        self.assertIsNone(step["answer_form"])
        review=next(step for step in result["steps"] if step["id"]=="PM_REVIEW")
        self.assertIn("irritability",{field["domain"] for field in review["answer_form"]["fields"]})

    async def test_menstrual_impact_truth_states_through_live_f07_f08(self):
        cases = (("SIGNIFICANT_INTERFERENCE","NO","met"),
                 ("NONE_OR_MINIMAL","YES","met"),
                 ("NOTICEABLE_NOT_SIGNIFICANT","MILD","not_met"),
                 ("NONE_OR_MINIMAL","UNSURE","unresolved"),
                 ("UNCERTAIN","NO","unresolved"))
        for functioning, distress, expected in cases:
            with self.subTest(functioning=functioning,distress=distress):
                values=interview_values(PM00="YES",PM01="YES",PM02="YES",PM03="YES",PM04="YES")
                values["__menstrual_impact"]={"functioning":functioning,"distress":distress}
                result=await self.run_interview(values,"Bipolar II",resume_on_form="F08")
                impact=result["report"]["menstrual_impact"]
                self.assertEqual(impact["status"],expected)
                self.assertFalse(impact["establishes_pmdd"])
                for qid,kind,value in (("F07","functioning",functioning),("F08","distress",distress)):
                    rows=[step for step in result["steps"] if step["id"]==qid]
                    self.assertEqual(len(rows),1)
                    self.assertEqual(rows[0]["answer_form"]["kind"],"shared_impact")
                    self.assertEqual(rows[0]["stored"]["menstrual_impact"][kind]["value"],value)

    async def test_three_impact_contexts_are_independent_and_survive_resume(self):
        values=interview_values(PM00="YES",PM01="YES",PM02="YES",PM03="YES",PM04="YES",PDD01="YES",PDD02="3 years",
            F07="CLEAR_BUT_MANAGEABLE",F08="NO")
        values["__chronic_impact"]={"functioning":"MAJOR_DISRUPTION","distress":"YES"}
        values["__menstrual_impact"]={"functioning":"NOTICEABLE_NOT_SIGNIFICANT","distress":"MILD"}
        result=await self.run_interview(values,"Bipolar II",patient_age=30,resume_on_form="F07")
        self.assertEqual(result["report"]["menstrual_impact"]["status"],"not_met")
        self.assertTrue(result["report"]["chronic_mood"]["impact"]["distress_or_impairment"])
        step=next(step for step in result["steps"] if step["id"]=="F07")
        self.assertEqual([f["id"] for f in step["answer_form"]["fields"]],["episode","functioning","menstrual_functioning"])
        self.assertEqual(step["stored"]["value"],"CLEAR_BUT_MANAGEABLE")
        self.assertEqual(step["stored"]["chronic_impact"]["functioning"]["value"],"MAJOR_DISRUPTION")
        # The same menstrual positives cannot supply the episode's impact criterion.
        values=interview_values(PM00="YES",PM01="YES",PM02="YES",PM03="YES",PM04="YES",B01="NO",B26="NO",
            F07="NONE_OR_MINIMAL",F08="NO")
        values["__menstrual_impact"]={"functioning":"SIGNIFICANT_INTERFERENCE","distress":"YES"}
        result=await self.run_interview(values,None)
        self.assertFalse(result["report"]["criteria"]["major_depressive_episode"]["distress_or_impairment"])
        self.assertEqual(result["report"]["menstrual_impact"]["status"],"met")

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
                    patient_age=30,resume_on_form="PDD04",mood_route_version=PMDD_EXCLUSIONS_ROUTE)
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
        result = await self.run_interview(interview_values(), "Bipolar II", "current episode depressed")
        self.assertNotIn("B31", [step["id"] for step in result["steps"]])

    async def test_ambiguous_activation_timing_requires_distinct_period_clarification(self):
        for answer, expected in (("YES", "Bipolar II"), ("NO", "Complete bipolar assessment"),
                                 ("UNSURE", "Complete bipolar assessment")):
            with self.subTest(answer=answer):
                result = await self.run_interview(interview_values(B23="CURRENT", B31=answer),
                                                  expected, resume_on_question="B31")
                self.assertTrue(result["resumed"])
                ids = [step["id"] for step in result["steps"]]
                self.assertEqual(ids.count("B31"), 1)
                self.assertNotIn("MX02_DEP", ids)
                self.assertEqual(ids.count("SR14"), 1)

    async def test_activation_evidence_conflicting_with_negative_history_preserves_mdd_hold(self):
        for answer, expected in (("NO", "MDD"), ("YES", "MDD")):
            with self.subTest(answer=answer):
                values = interview_values(B01="NO", B31=answer, D03="ABSENT")
                values["__responses"] = {"D03": {"value": "ABSENT", "raw": "Unusually high"}}
                result = await self.run_interview(values, expected)
                self.assertIn("B31", [step["id"] for step in result["steps"]])

    async def test_recurrent_mdd_course_through_live_questions(self):
        await self.run_interview(interview_values(
            B01="NO", E04="YES", E01=2, E02="YES", E03="AT_LEAST_TWO_MONTHS",
        ), "MDD", "recurrent", expected_patient_suffix="separate qualifying depressive episodes",
            mood_route_version=PMDD_EXCLUSIONS_ROUTE)

    async def test_distress_without_functional_impairment_supports_mdd(self):
        await self.run_interview(interview_values(
            B01="NO", F07="NONE_OR_MINIMAL", F08="YES",
        ), "MDD", "Major depressive disorder", expected_patient_suffix="significant emotional distress")

    async def test_seasonal_and_peripartum_positive_screens_complete_without_auto_confirmation(self):
        await self.run_interview(interview_values(
            B01="NO", SEA01="YES", SEA02="YES", SEA03="YES",
            SEA04="Low periods in winter, improving in spring across several years",
            PP01="YES", PP02="POSTPARTUM", PP03="Six weeks after delivery",
        ), "MDD", "single episode", expected_patient_suffix="one qualifying depressive episode",
            mood_route_version=PMDD_EXCLUSIONS_ROUTE)

    async def test_bipolar_ii_with_mixed_features_and_anxious_distress(self):
        values = interview_values(MX01_DEP="YES", MX_B05_DEP="PRESENT", MX_B06_DEP="PRESENT",
                                  MX_B08_DEP="PRESENT", A01_DEP="PRESENT", A02_DEP="PRESENT")
        result = await self.run_interview(values, "Bipolar II", "with mixed features, with anxious distress",
            mood_route_version=PMDD_EXCLUSIONS_ROUTE)
        self.assertTrue(result["resumed"])

    async def test_mdd_with_mixed_features(self):
        values = interview_values(B01="NO", MX01_DEP="YES", MX02_DEP="NO",
                                  MX_B05_DEP="PRESENT", MX_B06_DEP="PRESENT", MX_B08_DEP="PRESENT")
        await self.run_interview(values, "MDD", "with mixed features", mood_route_version=PMDD_EXCLUSIONS_ROUTE)

    async def test_most_recent_hypomanic_episode(self):
        result = await self.run_interview(interview_values(D21="PAST", B23="PAST"),
                                          "Bipolar II", "most recent episode hypomanic")
        self.assertNotIn("B31", [step["id"] for step in result["steps"]])

    async def test_lifetime_mania_routes_to_bipolar_i(self):
        await self.run_interview(interview_values(B26="YES", B27="YES", B03=14, B20="PRESENT"), "Bipolar I")

    async def test_short_activation_and_unknown_functional_change(self):
        await self.run_interview(interview_values(B03=3), "MDD")
        await self.run_interview(interview_values(B29="UNSURE"), "MDD")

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
        result = await self.run_interview(values, "Bipolar II", review=review)
        for output in (result["report"], result["record_cds"], result["packet"]):
            self.assertTrue(output["psychosis_timing"]["requires_clinician_review"])
            self.assertFalse(output["psychosis_timing"]["blocks_bipolar_ii"])

    async def test_late_current_safety_risk_uses_urgent_stop(self):
        values = interview_values(D21="PAST", B23="CURRENT", MX01_ACT="YES",
                                  MX_D18_ACT="PRESENT", SR13="ABSENT")
        await self.run_interview(values, "Safety urgent", mood_route_version=PMDD_EXCLUSIONS_ROUTE)

    async def test_core_safety_question_uses_urgent_stop_on_primary_diagnosis_route(self):
        result = await self.run_interview(interview_values(D18="PRESENT", SR13="ABSENT"), "Safety urgent")
        ids = [step["id"] for step in result["steps"]]
        self.assertIn("SR13", ids)
        self.assertNotIn("B26", ids)

    async def test_current_activation_safety_uses_urgent_stop_after_historical_depression(self):
        values = interview_values(D21="PAST", B23="CURRENT", SR14="PRESENT", SR13="ABSENT")
        result = await self.run_interview(values, "Safety urgent", resume_on_question="SR14")
        self.assertTrue(result["resumed"])
        ids = [step["id"] for step in result["steps"]]
        self.assertEqual(ids[ids.index("SR14") + 1], "SR02")
        self.assertEqual(ids[-1], "SR13")
        self.assertNotIn("MX_D18_ACT", ids)
        self.assertEqual(result["report"]["assessment_status"], "SAFETY_URGENT")
        for output in (result["report"], result["record_cds"], result["packet"]):
            self.assertEqual(output["diagnosis_label"], "Safety urgent")
            self.assertTrue(output["consolidated_formulation"]["safety_priority"])


class MoodRouteResumeApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_resume_upgrades_open_intakes_and_preserves_completed_records(self):
        from tests.test_mdd_course import mdd_session

        patient = SimpleNamespace(id="resume-patient", role="patient", name="Patient")
        doctor = SimpleNamespace(id="resume-doctor", role="clinician", name="Doctor")
        pending = mdd_session(E04="NO", MX01_DEP="YES", MX02_DEP="YES", A01_DEP="PRESENT", A02_DEP="PRESENT")
        pending.answers.pop("SEA01")
        closing = mdd_session(E04="NO")
        closing.answers.pop("SEA01")
        safety = mdd_session(E04="NO", MX_D18_ACT="PRESENT", SR02="ABSENT")
        safety.safety_only = True
        safety.safety_triggered = True
        safety.safety_flags = ["safety_triggered", "suicidality"]
        safety.safety_trigger_qid = "MX_D18_ACT"
        safety.safety_trigger_evidence = "Earlier answer opened the safety ladder."
        completed = mdd_session(E04="NO", A01_DEP="PRESENT", A02_DEP="PRESENT")
        completed.complete = True
        completed.finalize_diagnosis()

        with (TemporaryDirectory() as directory,
              patch("karma.notes.STORE", Path(directory) / "notes.json"),
              patch("karma.notes._use_file_store", return_value=True),
              patch("karma.db.db_available", return_value=False),
              patch("karma.app._optional_user", return_value=patient),
              patch("karma.app.require_staff", return_value=doctor),
              patch.object(app.state, "azure", OfflineLanguageClient(), create=True)):
            saved = {}
            for session, qid in ((pending, "SEA01"), (closing, "SEA01"), (safety, "SR03"), (completed, None)):
                session.patient_user_id = patient.id
                session.assigned_to = doctor.id
                session.current_qid = qid
                session.turns = [Turn(role="user", text="Earlier synthetic answer.", qid="M00"),
                                 Turn(role="assistant", text=patient_facing_text(qid) if qid else "Interview complete.", qid=qid)]
                session.record_question_shown(qid)
                self.addCleanup(SESSIONS.pop, session.id, None)
                self.addCleanup(RECORD_CACHE.pop, session.id, None)
                saved[session.id] = deepcopy(refresh_and_save(session, require_persistence=True))

            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                with patch("karma.notes.refresh_and_save", side_effect=RuntimeError("storage unavailable")):
                    failed = await client.post("/api/session/start", json={"session_id": pending.id})
                self.assertEqual(failed.status_code, 503)
                self.assertEqual(SESSIONS[pending.id].mood_route_version, PMDD_EXCLUSIONS_ROUTE)
                self.assertEqual(SESSIONS[pending.id].current_qid, "SEA01")

                resumed = await client.post("/api/session/start", json={"session_id": pending.id})
                self.assertEqual(resumed.status_code, 200, resumed.text)
                migrated = SESSIONS.pop(pending.id)
                self.assertEqual(migrated.mood_route_version, CURRENT_MOOD_ROUTE)
                self.assertEqual(migrated.current_qid, "B31")
                self.assertEqual(resumed.json()["assistant"], patient_facing_text("B31"))
                self.assertEqual(migrated.answers, saved[pending.id]["answers"])
                self.assertEqual(resumed.json()["turns"][:2], [{"role": t.role, "text": t.text} for t in pending.turns])
                repeated = await client.post("/api/session/start", json={"session_id": pending.id})
                self.assertEqual(repeated.json()["turns"], resumed.json()["turns"])

                reviewed = await client.post("/api/session/message", json={"session_id": pending.id, "text": "No"})
                self.assertEqual(reviewed.status_code, 200, reviewed.text)
                self.assertEqual(reviewed.json()["session"]["diagnosis"], "MDD")
                self.assertNotIn("anxious distress", reviewed.json()["session"]["patient_summary"].lower())
                record = await client.get(f"/api/clinician/session/{pending.id}/record")
                packet = await client.get(f"/api/clinician/session/{pending.id}/packet.json")
                self.assertEqual(record.status_code, 200, record.text)
                self.assertEqual(packet.status_code, 200, packet.text)
                cds = record.json()["record"]["mvp_cds"]
                for output in (cds, packet.json()):
                    self.assertEqual(output["diagnosis_label"], "Major depressive disorder, single episode")
                    self.assertEqual(output["course_assessment"]["course"], "single_episode")
                    self.assertTrue(output["episode_exclusions"]["assessed_depression"]["cleared"])
                    for key in ("context_specifiers", "specifiers", "mixed_features", "anxious_distress"):
                        self.assertIsNone(output[key])
                    self.assertFalse(any("specifier" in text.lower() for text in output["missing_information"]))
                archived = next(row for row in cds["interview_trail"] if row["question_id"] == "SEA01")
                self.assertFalse(archived["pending"])
                self.assertNotIn("MX02_DEP", {row["id"] for row in packet.json()["full_answer_table"]})
                self.assertTrue(any(turn["text"] == patient_facing_text("SEA01") for turn in packet.json()["transcript"]))
                markdown = await client.get(f"/api/clinician/session/{pending.id}/packet.md")
                self.assertEqual(markdown.status_code, 200, markdown.text)
                self.assertIn("Major depressive disorder", markdown.text)
                self.assertNotIn("## Anxious distress", markdown.text)
                self.assertNotIn("PDD_specific_specifiers", markdown.text)
                for endpoint in ("mdd-context-specifier-review", "bipolar-remission-review", "psychosis-congruence"):
                    response = await client.post(f"/api/clinician/session/{pending.id}/{endpoint}", json={})
                    self.assertEqual(response.status_code, 409, response.text)

                closed = await client.post("/api/session/start", json={"session_id": closing.id})
                self.assertEqual(closed.status_code, 200, closed.text)
                self.assertTrue(closed.json()["done"])
                self.assertEqual(closed.json()["session"]["diagnosis"], "MDD")
                self.assertEqual(closed.json()["chips"], [])
                self.assertTrue(closed.json()["session"]["patient_summary"])
                self.assertEqual(SESSIONS[closing.id].mood_route_version, CURRENT_MOOD_ROUTE)

                resumed_safety = await client.post("/api/session/start", json={"session_id": safety.id})
                self.assertEqual(resumed_safety.status_code, 200, resumed_safety.text)
                active = SESSIONS[safety.id]
                self.assertEqual(active.mood_route_version, CURRENT_MOOD_ROUTE)
                self.assertEqual(active.current_qid, "SR03")
                self.assertTrue(active.safety_only)
                self.assertEqual(active.safety_flags, safety.safety_flags)
                self.assertEqual(active.safety_trigger_evidence, safety.safety_trigger_evidence)
                self.assertEqual(active.answers, saved[safety.id]["answers"])
                self.assertEqual(len(resumed_safety.json()["turns"]), 2)

                finished = await client.post("/api/session/start", json={"session_id": completed.id})
                self.assertEqual(finished.status_code, 200, finished.text)
                self.assertTrue(finished.json()["already_complete"])
                self.assertEqual(SESSIONS[completed.id].mood_route_version, PMDD_EXCLUSIONS_ROUTE)
                old_packet = await client.get(f"/api/clinician/session/{completed.id}/packet.json")
                self.assertEqual(old_packet.status_code, 200, old_packet.text)
                self.assertIn("anxious distress", old_packet.json()["diagnosis_label"])
