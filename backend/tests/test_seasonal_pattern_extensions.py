from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import httpx

from karma.app import app
from karma.causality import evidence_hash
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from karma.seasonal_pattern import CRITERIA, RULESET, confirmation_errors
from karma.specifier_config import make_config
from tests.test_episode_causality_psychosis import assessed_session
from tests.test_mdd_course import mdd_session
from tests.test_mood_episode_fixes import mania_session


def session(disorder="MDD"):
    s = (mdd_session(E04="YES", E01=3, E02="YES", E03="AT_LEAST_TWO_MONTHS") if disorder == "MDD"
        else mania_session(B23="CURRENT") if disorder == "Bipolar I" else assessed_session(D21="CURRENT", B23="PAST", MX02_DEP="YES"))
    s.mood_route_version = CURRENT_MOOD_ROUTE
    s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
    s.assigned_to = "doctor"
    for qid, value in (("SEA01", "YES"), ("SEA02", "YES"), ("SEA03", "YES"), ("SEA04", "Winter onset and spring recovery over multiple years")):
        with patch("karma.chronic_duration.reference_date", return_value="2026-12-01"):
            s.store_normalized_answer(qid, normalized=value, raw=str(value), evidence=str(value))
    return s


def findings(kind="depressed"):
    return {**dict.fromkeys(CRITERIA, True), "episode_type": kind, "seasonal_episodes_two_years": 2,
        "onset_season": "Winter", "recovery_season": "Spring", "recovery_pattern": "FULL_REMISSION"}


def context(s):
    return s.mood_assessment()["context_specifiers"]["seasonal_pattern"]


def reviewed(s, kind="depressed"):
    c = context(s)
    s.causality_reviews.setdefault("mdd_context_specifiers", {})["seasonal_pattern"] = {"source": "clinician", "clinician_id": "doctor",
        "specifier": "seasonal_pattern", "decision": "CONFIRM", "rationale": "Qualified seasonal episodes, two-year pattern, recovery and lifetime predominance reviewed",
        "episode_scope": "longitudinal", "target_disorder": c["target_disorder"], "ruleset": RULESET,
        "evidence_hash": c["evidence_hash"], "window_end": c["window_end"], "findings": findings(kind)}


class SeasonalExtensionTests(unittest.TestCase):
    def test_all_pattern_criteria_are_required_and_a_single_episode_is_insufficient(self):
        c = context(session())
        for bits in product((True, False), repeat=len(CRITERIA)):
            data = {**findings(), **dict(zip(CRITERIA, bits))}
            self.assertEqual(not confirmation_errors(data, c), all(bits))
        self.assertTrue(confirmation_errors({**findings(), "seasonal_episodes_two_years": 1}, c))
        self.assertTrue(confirmation_errors({**findings(), "recovery_pattern": "POLARITY_SWITCH"}, c))
        self.assertTrue(confirmation_errors({**findings(), "onset_season": "UNSURE"}, c))

    def test_all_requested_disorders_reuse_seasonal_questions_and_preserve_primary(self):
        for disorder, kind in (("MDD", "depressed"), ("Bipolar I", "manic"), ("Bipolar II", "hypomanic")):
            s = session(disorder); before = s.mood_assessment()
            self.assertTrue(set(("SEA01", "SEA02", "SEA03", "SEA04")).issubset(s.required_ids()))
            self.assertIsNone(context(s)["established"])
            reviewed(s, kind)
            after = s.mood_assessment()
            self.assertEqual(after["primary"], before["primary"])
            self.assertEqual(after["criteria"], before["criteria"])
            self.assertTrue(context(s)["established"])
            self.assertEqual(context(s)["target_disorder"], disorder)
            self.assertIn("with seasonal pattern", after["diagnosis_label"])

    def test_polarity_specific_rules_allow_nonseasonal_other_pole_but_not_mania_in_bipolar_ii(self):
        c = context(session("Bipolar II"))
        self.assertFalse(confirmation_errors({**findings("hypomanic"), "recovery_pattern": "POLARITY_SWITCH", "nonseasonal_other_pole_present": True}, c))
        self.assertTrue(confirmation_errors(findings("manic"), c))
        self.assertTrue(confirmation_errors({**findings("hypomanic"), "no_nonseasonal_same_polarity_two_years": False}, c))

    def test_mdd_requires_existing_recurrent_qualified_history(self):
        s = session(); s.store_normalized_answer("E04", normalized="NO")
        c = context(s)
        self.assertFalse(c["recurrent_mdd_established"])
        self.assertTrue(confirmation_errors(findings(), c))

    def test_persistence_common_mdd_projection_disabled_and_changed_evidence(self):
        s = session(); reviewed(s)
        restored = session_from_record(_record(s))
        for view in (restored.mood_assessment(), cds_from_session(restored), build_doctor_packet(restored)):
            self.assertTrue(view["context_specifiers"]["seasonal_pattern"]["established"])
            row = next(a for a in view["specifiers"]["assessments"] if a["id"] == "seasonal_pattern")
            self.assertEqual(row["status"], "supported")
        self.assertIn("Characteristic onset season", packet_markdown(build_doctor_packet(restored)))
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE, {"seasonal_pattern": False})
        self.assertNotIn("SEA01", s.required_ids())
        self.assertEqual(context(s)["status"], "deferred")
        self.assertEqual(s.mood_assessment()["primary"], "MDD")
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
        s.store_normalized_answer("SEA04", normalized="Corrected longitudinal history")
        self.assertFalse(context(s)["review"]["valid"])

    def test_longitudinal_pattern_is_retained_during_bipolar_remission(self):
        s = mania_session(REM01="MOSTLY_USUAL", REM02="3 months")
        s.assessment_config = make_config(CURRENT_MOOD_ROUTE)
        s.store_normalized_answer("SEA01", normalized="YES")
        reviewed(s, "manic")
        from tests.test_remission_extensions import review as review_remission
        review_remission(s, "Bipolar I")
        r = s.mood_assessment()
        self.assertIn("full remission", r["diagnosis_label"])
        self.assertIn("with seasonal pattern", r["diagnosis_label"])


class SeasonalExtensionApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_review_action_and_alias_validate_bipolar_pattern_and_persist(self):
        s = session("Bipolar I")
        c = context(s)
        payload = {"specifier": "seasonal_pattern", "decision": "CONFIRM", "rationale": "Reviewed bipolar seasonal episode pattern",
            "target_disorder": c["target_disorder"], "evidence_hash": c["evidence_hash"], "findings": findings("manic")}
        doctor = SimpleNamespace(id="doctor", role="clinician", name="Doctor")
        with TemporaryDirectory() as directory, patch("karma.app.require_staff", return_value=doctor), patch("karma.app._load_session", return_value=s), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True), patch("karma.notes.STORE", Path(directory) / "notes.json"):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                url = f"/api/clinician/session/{s.id}/context-specifier-review"
                invalid = await client.post(url, json={**payload, "findings": {**findings("manic"), "seasonal_episodes_two_years": 1}})
                self.assertEqual(invalid.status_code, 400)
                response = await client.post(url, json=payload)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["assessment"]["primary"], "Bipolar I")
                self.assertTrue(context(session_from_record(_record(s)))["established"])

    async def test_bipolar_patient_questions_resume_and_remain_screening_evidence(self):
        from tests import test_live_pathway_api as live
        result = await live.LivePathwayApiTests().run_interview(live.interview_values(SEA01="YES", SEA02="YES", SEA03="YES", SEA04="Winter lows and spring recovery across three years"),
            "Bipolar II", resume_on_question="SEA01")
        self.assertTrue(result["resumed"])
        self.assertIsNone(result["report"]["context_specifiers"]["seasonal_pattern"]["established"])
