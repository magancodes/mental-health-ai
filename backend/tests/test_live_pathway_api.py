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
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, MIXED_SYMPTOMS, MVP_QUESTIONS, AnswerKind, chip_options_for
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
            for key, value in expected[feature].items():
                if key != "items":  # Raw/evidence wording differs from the offline replay.
                    self.assertEqual(actual[feature].get(key), value, f"{feature}.{key}")
        for key, criterion in expected["criteria"].items():
            for finding, value in criterion.items():
                if finding == "evidence_hash":
                    # Hashes intentionally include raw/source audit details, which
                    # differ between direct normalized replay and an HTTP answer.
                    continue
                if isinstance(value, (str, bool, int, float)) or value is None:
                    self.assertEqual(actual["criteria"][key].get(finding), value, f"{key}.{finding}")
        for key in ("presence", "during_activation_state", "during_depression_state", "outside_mood_state",
                    "competing_explanation_status", "blocks_bipolar_ii", "missing_information",
                    "contradictory_evidence"):
            self.assertEqual(actual["psychosis_timing"].get(key), expected["psychosis_timing"].get(key), key)

    async def run_interview(self, values, expected_primary, expected_suffix="", review=None, expected_demo=None):
        patient = SimpleNamespace(id="synthetic-patient", role="patient", name="Synthetic Patient")
        doctor = SimpleNamespace(id="synthetic-doctor", role="clinician", name="Synthetic Doctor")
        language = OfflineLanguageClient()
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
                    response = await client.post("/api/session/start", json={"force_new": True, "assigned_to": doctor.id})
                    self.assertEqual(response.status_code, 200, response.text)
                    body = response.json()
                    sid = body["session"]["id"]
                    self.assertEqual(SESSIONS[sid].mood_route_version, CURRENT_MOOD_ROUTE)
                    self.assertEqual(SESSIONS[sid].current_qid, "M00")
                    seen = []
                    resumed = False
                    while not body["done"]:
                        session = SESSIONS[sid]
                        qid = session.current_qid
                        if expected_demo:
                            demo_step = expected_demo["steps"][len(seen)]
                            self.assertEqual(qid, demo_step["id"], "Demo question order")
                            self.assertIn(demo_step["text"], body["assistant"], qid)
                            self.assertEqual(body["chips"], [label for label, _ in demo_step["options"]], qid)
                            self.assertEqual(body["module"]["title"], demo_step["category"], qid)
                        module = module_spec_for_qid(qid)
                        active_count = sum(item in session.required_ids() for item in (module or {}).get("qids", []))
                        self.assertEqual(body["module"]["question_count"], active_count, f"Module count at {qid}")
                        self.assertNotIn(qid, seen, f"Question repeated in HTTP flow: {qid}")
                        seen.append(qid)
                        self.assertLess(len(seen), 120, "Interview did not terminate")
                        self.assertIn(qid, values, f"Unexpected question {qid}")
                        desired = values[qid]
                        if MVP_QUESTIONS[qid].answer_kind == AnswerKind.FREE_TEXT:
                            reply = desired
                        else:
                            options = [label for label, value in chip_options_for(qid) if value == desired]
                            self.assertTrue(options, f"No button mapping for {qid}={desired}")
                            reply = options[0]
                            self.assertIn(reply, body["chips"])
                        response = await client.post("/api/session/message", json={
                            "session_id": sid, "text": reply, "want_chips": True,
                        })
                        self.assertEqual(response.status_code, 200, f"{qid}: {response.text}")
                        body = response.json()
                        self.assertEqual(body["session"]["id"], sid)
                        session = SESSIONS[sid]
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
                    self.assertEqual(body["session"]["diagnosis"], expected_primary)
                    session = SESSIONS[sid]
                    self.assertEqual(session.diagnosis_report["primary"], expected_primary)
                    if expected_demo:
                        self.assertEqual(len(seen), len(expected_demo["steps"]))
                        self.assert_demo_report(session.diagnosis_report, expected_demo["report"])
                    if expected_suffix:
                        self.assertIn(expected_suffix, session.diagnosis_report["diagnosis_label"])
                        self.assertIn(expected_suffix, body["session"]["patient_summary"])
                    progress = await client.get("/api/patient/progress", params={"session_id": sid})
                    self.assertEqual(progress.status_code, 200, progress.text)
                    self.assertTrue(progress.json()["complete"])
                    self.assertEqual(progress.json()["coverage_pct"], 100)
                    record = await client.get(f"/api/clinician/session/{sid}/record")
                    self.assertEqual(record.status_code, 200, record.text)
                    self.assertEqual(record.json()["record"]["mvp_cds"]["primary"], expected_primary)
                    packet = await client.get(f"/api/clinician/session/{sid}/packet.json")
                    self.assertEqual(packet.status_code, 200, packet.text)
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
                    return {"questions": len(seen), "resumed": resumed}
            finally:
                if sid:
                    SESSIONS.pop(sid, None)
                    RECORD_CACHE.pop(sid, None)

    async def test_all_published_demo_scenarios_match_live_http_pathway(self):
        page = (Path(__file__).resolve().parents[2] / "public/bipolar-feature-demo.html").read_text()
        data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S).group(1))
        self.assertEqual(len(data["scenarios"]), 16)
        for scenario in data["scenarios"]:
            with self.subTest(scenario=scenario["title"]):
                values = {step["id"]: step["value"] for step in scenario["steps"]}
                async def review(client, session):
                    if not scenario["after"]:
                        return
                    demo_review = scenario["after"]["review"]
                    payload = {key: demo_review[key] for key in ("decision", "rationale")}
                    if demo_review.get("episode_scope"):
                        payload.update(episode_scope=demo_review["episode_scope"], source="substance",
                                       evidence_hash=session.mood_assessment()["episode_exclusions"]["assessed_depression"]["evidence_hash"])
                        endpoint = "causality-review"
                    else:
                        payload.update(timing_findings={}, evidence_hash=session.mood_assessment()["psychosis_timing"]["evidence_hash"])
                        endpoint = "psychosis-review"
                    response = await client.post(f"/api/clinician/session/{session.id}/{endpoint}", json=payload)
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assert_demo_report(session.diagnosis_report, scenario["after"]["report"])
                await self.run_interview(values, scenario["report"]["primary"], review=review, expected_demo=scenario)

    async def test_clear_bipolar_ii(self):
        await self.run_interview(interview_values(), "Bipolar II", "current episode depressed")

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
