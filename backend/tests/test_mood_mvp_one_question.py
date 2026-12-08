"""Mood MVP: one question answered per turn; no multi-question extraction."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.interviewer import _normalize_current_only
from karma.mood_mvp_questions import (
    DEPRESSION_ORDER,
    is_answered,
    mvp_safety_route,
    next_mvp_question,
    opens_bipolar_block,
    opens_safety_block,
)
from karma.mood_rules import (
    build_clinician_cds,
    determine_diagnosis,
    evaluate_major_depressive_episode,
    evaluate_hypomanic_episode,
    evaluate_manic_episode,
)
from karma.session import Session


class PrimaryDiagnosisRouteTests(unittest.TestCase):
    def test_live_route_omits_only_the_deferred_interview_branches(self):
        from karma.mood_mvp_questions import (
            ANXIOUS_QUESTIONS, CONTEXT_SPECIFIER_QUESTIONS, MIXED_QUESTIONS,
            PMDD_EXCLUSIONS_ROUTE, PRIMARY_DIAGNOSIS_ROUTE, REMISSION_QUESTIONS, mvp_route,
        )
        from karma.session import SESSIONS, get_or_create
        from tests.test_chronic_course import course_session
        from tests.test_mdd_course import mdd_session
        from tests.test_mood_episode_fixes import mania_session

        deferred = {
            *ANXIOUS_QUESTIONS, *CONTEXT_SPECIFIER_QUESTIONS, *MIXED_QUESTIONS,
            *REMISSION_QUESTIONS,
        }
        depression = mdd_session(E04="YES", E01=2, E02="YES", SEA01="YES", PP01="YES",
                                 PP02="POSTPARTUM", MX01_DEP="YES")
        current_mania = mania_session(B23="CURRENT", MX01_ACT="YES")
        past_mania = mania_session(REM01="SOME_REMAIN")
        cases = (
            (depression, {"A01_DEP", "MX01_DEP", "E04", "E01", "E02", "E03",
                          "SEA01", "SEA02", "SEA03", "SEA04", "PP01", "PP02", "PP03"}),
            (current_mania, {"A01_ACT", "MX01_ACT", "MX_D18_ACT"}),
            (past_mania, {"REM01", "REM02"}),
            (course_session(), {"PDD04"}),
        )
        fresh = get_or_create(None)
        self.addCleanup(SESSIONS.pop, fresh.id, None)
        self.assertEqual(fresh.mood_route_version, PRIMARY_DIAGNOSIS_ROUTE)
        for session, expected_legacy_questions in cases:
            with self.subTest(questions=sorted(expected_legacy_questions)):
                previous = mvp_route(session.answers, mood_route_version=PMDD_EXCLUSIONS_ROUTE)
                self.assertTrue(expected_legacy_questions.issubset(previous))
                fresh.answers = session.answers
                self.assertEqual([qid for qid in fresh.required_ids() if qid not in {"B31", "SR14"}],
                                 [qid for qid in previous if qid not in deferred])


def _mdd_session_answers() -> dict:
    """
    Full Mood MVP answer set that meets MDE criteria with B01=NO
    (no bipolar block) and negative rule-outs → MDD.
    """
    return {
        "M00": {
            "value": "I've been feeling really low and empty",
            "feature": "presenting_mood_concern",
            "evidence": "feeling really low and empty",
        },
        "M03": {
            "value": 21,
            "feature": "current_mood_duration_days",
            "evidence": "three weeks",
        },
        "D01": {
            "value": "PRESENT",
            "feature": "depressed_mood",
            "evidence": "really low",
        },
        "D02": {
            "value": "PRESENT",
            "feature": "anhedonia",
            "evidence": "nothing feels enjoyable",
        },
        "D03": {
            "value": "PRESENT",
            "feature": "low_energy",
            "evidence": "no energy at all",
        },
        "D04": {
            "value": "PRESENT",
            "feature": "sleep_change",
            "evidence": "waking at 4am",
        },
        "D10": {
            "value": "PRESENT",
            "feature": "appetite_change",
            "evidence": "barely eating",
        },
        "D11": {
            "value": "ABSENT",
            "feature": "weight_change",
            "evidence": "weight is about the same",
        },
        "D12": {
            "value": "PRESENT",
            "feature": "concentration_or_indecision",
            "evidence": "can't focus at work",
        },
        "D14": {
            "value": "PRESENT",
            "feature": "worthlessness_or_guilt",
            "evidence": "I feel worthless",
        },
        "D16": {
            "value": "ABSENT",
            "feature": "psychomotor_agitation",
            "evidence": "not restless",
        },
        "D17": {
            "value": "ABSENT",
            "feature": "psychomotor_retardation",
            "evidence": "not slowed down",
        },
        "D18": {
            "value": "ABSENT",
            "feature": "death_or_self_harm_thoughts",
            "evidence": "I feel safe",
        },
        "D19": {
            "value": "YES",
            "feature": "depressive_symptoms_same_period",
            "evidence": "all at the same time",
        },
        "D20": {
            "value": "YES",
            "feature": "depressive_episode_two_weeks",
            "evidence": "more than two weeks",
        },
        "D21": {"value": "CURRENT", "feature": "depressive_period_timing", "evidence": "still happening"},
        "F07": {
            "value": "CLEAR_BUT_MANAGEABLE",
            "feature": "functional_impairment",
            "evidence": "work is harder but I am managing",
        },
        "B01": {
            "value": "NO",
            "feature": "lifetime_activation_history",
            "evidence": "never had a high-energy spell",
        },
        "P01": {"value": "ABSENT", "feature": "lifetime_psychotic_experiences", "evidence": "never"},
        "SUB01": {
            "value": "NO",
            "feature": "possible_substance_contribution",
            "evidence": "no substances",
        },
        "MED01": {
            "value": "NO",
            "feature": "possible_medication_contribution",
            "evidence": "no new meds",
        },
        "MEDC01": {
            "value": "NO",
            "feature": "possible_medical_condition_contribution",
            "evidence": "no medical issue",
        },
    }


class MoodMvpRoutingTests(unittest.TestCase):
    def test_route_starts_at_m00(self):
        self.assertEqual(next_mvp_question({}), "M00")
        self.assertEqual(DEPRESSION_ORDER[0], "M00")

    def test_b01_no_skips_bipolar_block(self):
        answers = {
            qid: {"value": "PRESENT", "feature": "x"}
            for qid in DEPRESSION_ORDER
            if qid not in {"M00", "M03", "B01", "D19", "D20", "F07"}
        }
        answers["M00"] = {"value": "low", "feature": "presenting_mood_concern"}
        answers["M03"] = {"value": 21, "feature": "current_mood_duration_days"}
        answers["D18"] = {"value": "ABSENT", "feature": "death_or_self_harm_thoughts"}
        answers["D19"] = {"value": "YES", "feature": "depressive_symptoms_same_period"}
        answers["D20"] = {"value": "YES", "feature": "depressive_episode_two_weeks"}
        answers["D21"] = {"value": "CURRENT", "feature": "depressive_period_timing"}
        answers["F07"] = {"value": "CLEAR_BUT_MANAGEABLE", "feature": "functional_impairment"}
        answers["B01"] = {"value": "NO", "feature": "lifetime_activation_history"}
        self.assertFalse(opens_bipolar_block("NO"))
        self.assertEqual(next_mvp_question(answers), "P01")
        answers["P01"] = {"value": "ABSENT", "feature": "lifetime_psychotic_experiences"}
        self.assertEqual(next_mvp_question(answers), "SUB01")

    def test_b01_yes_opens_bipolar(self):
        self.assertTrue(opens_bipolar_block("YES"))
        self.assertTrue(opens_bipolar_block("UNSURE"))

    def test_d18_absent_skips_safety_block(self):
        answers = {
            "M00": {"value": "low", "feature": "presenting_mood_concern"},
            "M03": {"value": 21, "feature": "current_mood_duration_days"},
        }
        for qid in ("D01", "D02", "D03", "D04", "D10", "D11", "D12", "D14", "D16", "D17"):
            answers[qid] = {"value": "PRESENT", "feature": "x"}
        answers["D18"] = {"value": "ABSENT", "feature": "death_or_self_harm_thoughts"}
        self.assertFalse(opens_safety_block("ABSENT"))
        self.assertEqual(next_mvp_question(answers), "D19")
        self.assertEqual(mvp_safety_route(answers), ())

    def test_d18_present_opens_safety_then_continues(self):
        answers = {
            "M00": {"value": "low", "feature": "presenting_mood_concern"},
            "M03": {"value": 21, "feature": "current_mood_duration_days"},
        }
        for qid in ("D01", "D02", "D03", "D04", "D10", "D11", "D12", "D14", "D16", "D17"):
            answers[qid] = {"value": "PRESENT", "feature": "x"}
        answers["D18"] = {"value": "PRESENT", "feature": "death_or_self_harm_thoughts"}
        self.assertTrue(opens_safety_block("PRESENT"))
        self.assertEqual(next_mvp_question(answers), "SR02")
        self.assertEqual(
            mvp_safety_route(answers),
            ("SR02", "SR03", "SR04", "SR07", "SR08", "SR10", "SR11", "SR12", "SR13"),
        )

    def test_sr03_present_opens_means_and_prep(self):
        answers = {
            "D18": {"value": "PRESENT", "feature": "death_or_self_harm_thoughts"},
            "SR02": {"value": "PRESENT", "feature": "active_suicidal_ideation"},
            "SR03": {"value": "PRESENT", "feature": "suicidal_plan"},
        }
        route = mvp_safety_route(answers)
        self.assertIn("SR05", route)
        self.assertIn("SR06", route)
        self.assertEqual(route.index("SR04") + 1, route.index("SR05"))
        self.assertEqual(route.index("SR05") + 1, route.index("SR06"))

    def test_sr04_alone_opens_prep_not_means(self):
        answers = {
            "D18": {"value": "PRESENT", "feature": "death_or_self_harm_thoughts"},
            "SR02": {"value": "ABSENT", "feature": "active_suicidal_ideation"},
            "SR03": {"value": "ABSENT", "feature": "suicidal_plan"},
            "SR04": {"value": "PRESENT", "feature": "suicidal_intent"},
        }
        route = mvp_safety_route(answers)
        self.assertNotIn("SR05", route)
        self.assertIn("SR06", route)


class SafetyInterruptTests(unittest.IsolatedAsyncioTestCase):
    def test_interrupt_switches_to_sr_only_and_labels(self):
        from karma.interviewer import apply_safety_interrupt

        session = Session()
        session.answers = {
            "M00": {"value": "low", "feature": "presenting_mood_concern"},
            "M03": {"value": 14, "feature": "current_mood_duration_days"},
            "D01": {"value": "PRESENT", "feature": "depressed_mood"},
        }
        session.current_qid = "D02"
        apply_safety_interrupt(
            session,
            {"evidence": "I want to die", "reason": "active SI"},
            raw_text="I want to die",
        )
        self.assertTrue(session.safety_triggered)
        self.assertTrue(session.safety_only)
        self.assertEqual(session.next_question_id(), "SR02")
        self.assertIn("safety_triggered", session.safety_flags)
        # Pre-D18 interrupt skips asking D18 and records the triggering Q/A.
        self.assertEqual(session.safety_trigger_qid, "D02")
        self.assertTrue(session.safety_trigger_question)
        self.assertEqual(session.safety_trigger_response, "I want to die")
        self.assertEqual(
            (session.answers.get("D18") or {}).get("source"),
            "safety_interrupt",
        )
        self.assertEqual((session.answers.get("D18") or {}).get("value"), "PRESENT")
        self.assertNotEqual(session.next_question_id(), "D18")
        # Triggering reply kept on the prior question for trail (not scored).
        self.assertEqual(
            (session.answers.get("D02") or {}).get("source"),
            "safety_interrupt_trigger",
        )
        self.assertFalse(is_answered(session.answers, "D02"))

        from karma.mood_rules import build_clinician_cds, build_interview_trail

        trail = build_interview_trail(
            session.answers,
            safety_trigger={
                "qid": session.safety_trigger_qid,
                "question": session.safety_trigger_question,
                "response": session.safety_trigger_response,
                "reason": session.safety_trigger_reason,
            },
        )
        self.assertTrue(
            any(
                r.get("stored_value") == "SAFETY_INTERRUPT"
                or r.get("safety_interrupt")
                for r in trail
            ),
            "expected safety interrupt card in structured trail",
        )
        trail_ids = [r.get("question_id") for r in trail]
        # Catalog route would put unanswered depression items before SR; presentation
        # order must keep the interrupt path contiguous after the trigger.
        if "D02" in trail_ids and "SR02" in trail_ids:
            self.assertLess(trail_ids.index("D02"), trail_ids.index("SR02"))
            between = trail_ids[trail_ids.index("D02") + 1 : trail_ids.index("SR02")]
            self.assertFalse(
                any(str(q).startswith("D") and q not in {"D02", "D18"} for q in between),
                f"unexpected unshown depression items before SR ladder: {between}",
            )
        d18_row = next(r for r in trail if r.get("question_id") == "D18")
        self.assertTrue(
            any("skipped" in str(d).lower() for d in (d18_row.get("decisions") or [])),
            f"D18 trail should note skip, got {d18_row.get('decisions')}",
        )
        cds = build_clinician_cds(
            session.answers,
            safety_trigger={
                "qid": session.safety_trigger_qid,
                "question": session.safety_trigger_question,
                "response": session.safety_trigger_response,
                "reason": "AI safety scan interrupt",
            },
        )
        self.assertEqual(cds["safety"]["trigger"]["qid"], "D02")
        self.assertIn("die", (cds["safety"]["trigger"]["response"] or "").lower())
        self.assertTrue(cds["safety"]["trigger"]["d18_skipped"])

        for qid in ("SR02", "SR03", "SR04", "SR07", "SR08", "SR10", "SR11", "SR12"):
            session.store_normalized_answer(qid, normalized="ABSENT", evidence="no", raw="no")
        # SR13 ABSENT/UNCERTAIN → one urgent-stop group.
        session.store_normalized_answer("SR13", normalized="ABSENT", evidence="no", raw="no")
        self.assertIsNone(session.next_question_id())
        report = session.finalize_diagnosis()
        self.assertEqual(session.diagnosis, "Safety urgent")
        self.assertEqual(report["primary"], "Safety urgent")
        self.assertEqual(session.safety_disposition, "urgent_stop")
        self.assertEqual(session.safety_sr13_detail, "no")
        self.assertTrue(session.safety_triggered)

    def test_d18_gate_continues_mood_route_after_sr13_yes(self):
        """SR13 PRESENT → Safety triggered badge, but continue to D19."""
        session = Session()
        for qid in (
            "M00",
            "M03",
            "D01",
            "D02",
            "D03",
            "D04",
            "D10",
            "D11",
            "D12",
            "D14",
            "D16",
            "D17",
        ):
            session.answers[qid] = {"value": "PRESENT" if qid != "M00" else "low", "feature": "x"}
        session.answers["M03"] = {"value": 21, "feature": "current_mood_duration_days"}
        session.answers["D18"] = {
            "value": "PRESENT",
            "feature": "death_or_self_harm_thoughts",
        }
        session.safety_triggered = False
        session.safety_only = False
        session.update_clinical_state()

        for qid in ("SR02", "SR03", "SR04", "SR07", "SR08", "SR10", "SR11", "SR12"):
            session.store_normalized_answer(qid, normalized="ABSENT", evidence="no", raw="no")
        session.store_normalized_answer(
            "SR13", normalized="PRESENT", evidence="can keep safe", raw="yes"
        )

        self.assertEqual(session.safety_disposition, "continue")
        self.assertEqual(session.safety_sr13_detail, "yes")
        self.assertTrue(session.safety_triggered)
        self.assertFalse(session.safety_only)
        self.assertEqual(session.next_question_id(), "D19")

    def test_d18_gate_stops_on_sr13_no(self):
        session = Session()
        session.answers["D18"] = {
            "value": "PRESENT",
            "feature": "death_or_self_harm_thoughts",
        }
        for qid in ("SR02", "SR03", "SR04", "SR07", "SR08", "SR10", "SR11", "SR12"):
            session.store_normalized_answer(qid, normalized="ABSENT", evidence="no", raw="no")
        session.store_normalized_answer(
            "SR13", normalized="ABSENT", evidence="cannot", raw="no"
        )
        self.assertEqual(session.safety_disposition, "urgent_stop")
        self.assertEqual(session.safety_sr13_detail, "no")
        self.assertIsNone(session.next_question_id())
        report = session.finalize_diagnosis()
        self.assertEqual(report["primary"], "Safety urgent")

    def test_d18_gate_stops_on_sr13_uncertain(self):
        session = Session()
        session.answers["D18"] = {
            "value": "PRESENT",
            "feature": "death_or_self_harm_thoughts",
        }
        for qid in ("SR02", "SR03", "SR04", "SR07", "SR08", "SR10", "SR11", "SR12"):
            session.store_normalized_answer(qid, normalized="ABSENT", evidence="no", raw="no")
        session.store_normalized_answer(
            "SR13", normalized="UNCERTAIN", evidence="not sure", raw="unsure"
        )
        self.assertEqual(session.safety_disposition, "urgent_stop")
        self.assertEqual(session.safety_sr13_detail, "uncertain")
        self.assertIsNone(session.next_question_id())
        report = session.finalize_diagnosis()
        self.assertEqual(report["primary"], "Safety urgent")
        self.assertIn("unsure", report["disclaimer"].lower())

    def test_interrupt_sr13_yes_resumes_mood_route(self):
        from karma.interviewer import apply_safety_interrupt

        session = Session()
        session.answers = {
            "M00": {"value": "low", "feature": "presenting_mood_concern"},
            "M03": {"value": 14, "feature": "current_mood_duration_days"},
            "D01": {"value": "PRESENT", "feature": "depressed_mood"},
        }
        apply_safety_interrupt(
            session,
            {"evidence": "I want to die", "reason": "active SI"},
            raw_text="I want to die",
        )
        self.assertTrue(session.safety_only)
        for qid in ("SR02", "SR03", "SR04", "SR07", "SR08", "SR10", "SR11", "SR12"):
            session.store_normalized_answer(qid, normalized="ABSENT", evidence="no", raw="no")
        session.store_normalized_answer(
            "SR13", normalized="PRESENT", evidence="I can stay safe", raw="yes"
        )
        self.assertEqual(session.safety_disposition, "continue")
        self.assertTrue(session.safety_triggered)
        self.assertFalse(session.safety_only)
        # Mood route resumes (next unanswered after D01).
        self.assertEqual(session.next_question_id(), "D02")

    def test_post_d18_absent_interrupt_annotates_trail_and_cds(self):
        """D18 ABSENT, then later AI scan — D18 trail cites later qid + evidence."""
        from karma.interviewer import apply_safety_interrupt
        from karma.mood_rules import build_clinician_cds, build_interview_trail

        session = Session()
        session.answers = {
            "M00": {"value": "low", "feature": "presenting_mood_concern"},
            "M03": {"value": 21, "feature": "current_mood_duration_days"},
            "D01": {"value": "PRESENT", "feature": "depressed_mood"},
            "D18": {
                "value": "ABSENT",
                "feature": "death_or_self_harm_thoughts",
                "raw": "no I feel safe",
                "evidence": "feel safe",
                "asked": "Have you had thoughts of death or hurting yourself?",
            },
        }
        session.current_qid = "F07"
        apply_safety_interrupt(
            session,
            {
                "evidence": "I keep thinking about ending it",
                "reason": "active SI language",
            },
            raw_text="Actually I keep thinking about ending it",
        )

        self.assertTrue(session.safety_triggered)
        self.assertTrue(session.safety_only)
        self.assertEqual(session.safety_trigger_qid, "F07")
        d18 = session.answers["D18"]
        self.assertEqual(d18.get("value"), "ABSENT")
        self.assertTrue(d18.get("later_safety_interrupt"))
        self.assertEqual(d18.get("trigger_qid"), "F07")
        self.assertIn("ending", (d18.get("trigger_response") or "").lower())

        trail = build_interview_trail(
            session.answers,
            safety_trigger={
                "qid": session.safety_trigger_qid,
                "question": session.safety_trigger_question,
                "response": session.safety_trigger_response,
                "evidence": session.safety_trigger_evidence,
                "reason": session.safety_trigger_reason,
            },
        )
        d18_row = next(r for r in trail if r.get("question_id") == "D18")
        self.assertEqual(d18_row.get("stored_value"), "ABSENT")
        self.assertEqual(d18_row.get("tone"), "safety")
        decisions_blob = " ".join(d18_row.get("decisions") or []).lower()
        self.assertIn("absent", decisions_blob)
        self.assertIn("f07", decisions_blob)
        self.assertTrue(
            "ending" in decisions_blob or "triggered" in decisions_blob,
            f"expected later-trigger attribution, got: {d18_row.get('decisions')}",
        )
        self.assertTrue(
            any(r.get("stored_value") == "SAFETY_INTERRUPT" for r in trail),
            "expected safety interrupt card in presentation order",
        )
        # Interrupt must appear after earlier patient-facing items, not first.
        interrupt_idx = next(
            i for i, r in enumerate(trail) if r.get("stored_value") == "SAFETY_INTERRUPT"
        )
        d18_idx = next(i for i, r in enumerate(trail) if r.get("question_id") == "D18")
        self.assertGreater(interrupt_idx, d18_idx)

        cds = build_clinician_cds(
            session.answers,
            safety_trigger={
                "qid": session.safety_trigger_qid,
                "question": session.safety_trigger_question,
                "response": session.safety_trigger_response,
                "evidence": session.safety_trigger_evidence,
                "reason": session.safety_trigger_reason,
            },
        )
        trig = cds["safety"]["trigger"]
        self.assertEqual(trig["qid"], "F07")
        self.assertFalse(trig.get("d18_skipped"))
        self.assertTrue(trig.get("later_interrupt"))
        self.assertEqual(trig.get("d18_prior_value"), "ABSENT")
        self.assertIn("ending", (trig.get("response") or "").lower())

        # Trail/CDS recoverable from D18 annotations alone (no session trigger).
        trail2 = build_interview_trail(session.answers)
        d18_row2 = next(r for r in trail2 if r.get("question_id") == "D18")
        self.assertIn("f07", " ".join(d18_row2.get("decisions") or []).lower())
        cds2 = build_clinician_cds(session.answers)
        self.assertEqual(cds2["safety"]["trigger"]["qid"], "F07")
        self.assertTrue(cds2["safety"]["trigger"].get("later_interrupt"))

    async def test_safety_scan_skipped_on_d18_turn(self):
        from karma.interviewer import _maybe_interrupt_for_safety

        session = Session()
        session.current_qid = "D18"
        session.answers = {
            "M00": {"value": "low", "feature": "presenting_mood_concern"},
            "M03": {"value": 21, "feature": "current_mood_duration_days"},
        }
        client = MagicMock()
        client.chat_json = AsyncMock(
            return_value={
                "triggered": True,
                "evidence": "feel unsafe with myself",
                "reason": "self-harm language",
            }
        )
        hit = await _maybe_interrupt_for_safety(
            client,
            session,
            "When it gets heavy I do feel unsafe with myself sometimes",
        )
        self.assertFalse(hit)
        self.assertFalse(session.safety_only)
        self.assertFalse(session.safety_triggered)
        client.chat_json.assert_not_called()

    async def test_safety_scan_skipped_after_d18_opened_gate(self):
        from karma.interviewer import _maybe_interrupt_for_safety

        session = Session()
        session.current_qid = "D19"
        session.answers = {
            "D18": {"value": "PRESENT", "feature": "death_or_self_harm_thoughts"},
            "SR02": {"value": "ABSENT", "feature": "active_suicidal_ideation"},
            "SR03": {"value": "ABSENT", "feature": "suicidal_plan"},
            "SR04": {"value": "ABSENT", "feature": "suicidal_intent"},
            "SR07": {"value": "ABSENT", "feature": "recent_attempt_or_self_harm"},
            "SR08": {"value": "ABSENT", "feature": "lifetime_attempt_history"},
            "SR10": {"value": "ABSENT", "feature": "command_hallucinations_self_harm"},
            "SR11": {"value": "ABSENT", "feature": "substance_acute_risk"},
            "SR12": {"value": "PRESENT", "feature": "immediate_support_available"},
            "SR13": {"value": "PRESENT", "feature": "able_to_keep_safe_now"},
        }
        session.safety_only = False
        session.apply_sr13_disposition()
        client = MagicMock()
        client.chat_json = AsyncMock(
            return_value={"triggered": True, "evidence": "unsafe", "reason": "SI"}
        )
        hit = await _maybe_interrupt_for_safety(client, session, "I still feel a bit unsafe")
        self.assertFalse(hit)
        self.assertFalse(session.safety_only)
        client.chat_json.assert_not_called()

class OneQuestionPerTurnTests(unittest.IsolatedAsyncioTestCase):
    async def test_future_question_content_does_not_mark_future_answered(self):
        """
        Patient mentions sleep while answering depressed-mood (D01).
        Only D01 may be stored — D04 must remain unanswered.
        """
        session = Session()
        # Pretend depression openers already done; current ask is D01.
        session.answers = {
            "M00": {"value": "feeling low", "feature": "presenting_mood_concern"},
            "M03": {"value": 30, "feature": "current_mood_duration_days"},
        }
        session.current_qid = "D01"
        self.assertEqual(next_mvp_question(session.answers), "D01")

        mixed_reply = (
            "Yes I've been really low, and also I've been sleeping only 4 hours "
            "and I can't concentrate at work."
        )

        # Fake LLM returns a D01-only normalization (what normalizer is contracted to do).
        client = MagicMock()
        client.chat_json = AsyncMock(
            return_value={
                "normalized": "PRESENT",
                "evidence": "really low",
            }
        )

        result = await _normalize_current_only(client, session, mixed_reply)
        self.assertIsNotNone(result)
        self.assertEqual(result["question_id"], "D01")
        self.assertTrue(is_answered(session.answers, "D01"))
        self.assertFalse(is_answered(session.answers, "D04"))
        self.assertFalse(is_answered(session.answers, "D12"))
        self.assertNotIn("D04", session.answers)
        self.assertNotIn("D12", session.answers)
        # Next question advances to D02 — not D04 — proving sleep mention was not credited.
        self.assertEqual(next_mvp_question(session.answers), "D02")

    async def test_store_normalized_answer_writes_only_one_id(self):
        session = Session()
        session.store_normalized_answer(
            "D01",
            normalized="PRESENT",
            evidence="really low",
            raw="really low and sleeping 4 hours",
        )
        self.assertEqual(set(session.answers.keys()), {"D01"})
        self.assertFalse(is_answered(session.answers, "D04"))


class DiagnosisSmokeTests(unittest.TestCase):
    def test_mdd_from_feature_map(self):
        features = {
            "depressed_mood": "PRESENT",
            "anhedonia": "PRESENT",
            "low_energy": "PRESENT",
            "sleep_change": "PRESENT",
            "appetite_change": "PRESENT",
            "concentration_or_indecision": "PRESENT",
            "depressive_symptoms_same_period": "YES",
            "depressive_episode_two_weeks": "YES",
            "functional_impairment": "CLEAR_BUT_MANAGEABLE",
            "possible_substance_contribution": "NO",
            "possible_medication_contribution": "NO",
            "possible_medical_condition_contribution": "NO",
            "lifetime_activation_history": "NO",
        }
        self.assertEqual(determine_diagnosis(features), ["MDD"])

    def test_full_interview_diagnoses_major_depression(self):
        """
        End-to-end Mood MVP answers for a unipolar depressive presentation.

        Expect:
        - MDE criteria MET
        - mania / hypomania NOT MET (B01=NO, bipolar block skipped)
        - provisional diagnosis MDD
        - clinician CDS direction = Major Depressive Disorder
        - interview route complete
        """
        answers = _mdd_session_answers()

        self.assertTrue(evaluate_major_depressive_episode(answers))
        self.assertFalse(evaluate_manic_episode(answers))
        self.assertFalse(evaluate_hypomanic_episode(answers))
        self.assertEqual(determine_diagnosis(answers), ["MDD"])

        # B01=NO → bipolar questions never required; route ends after rule-outs.
        self.assertFalse(opens_bipolar_block("NO"))
        self.assertIsNone(next_mvp_question(answers))

        session = Session()
        session.answers = answers
        report = session.finalize_diagnosis()
        self.assertEqual(session.diagnosis, "MDD")
        self.assertEqual(report["primary"], "MDD")
        self.assertTrue(report["criteria"]["major_depressive_episode"]["met"])
        self.assertFalse(report["criteria"]["manic_episode"]["met"])
        self.assertFalse(report["criteria"]["hypomanic_episode"]["met"])
        self.assertFalse(session.bipolar_block_open)

        cds = build_clinician_cds(answers)
        self.assertEqual(cds["primary"], "MDD")
        self.assertEqual(cds["direction"], "Major Depressive Disorder")
        self.assertTrue(cds["mde"]["met"])
        self.assertEqual(cds["rule_result"]["current_mde"], "MET")
        self.assertEqual(cds["rule_result"]["lifetime_mania"], "NOT ESTABLISHED")
        self.assertEqual(cds["rule_result"]["hypomanic_episode"], "NOT MET")
        self.assertEqual(cds["safety"]["ideation"], "denied")
        self.assertIn("no current evidence", cds["rule_outs"]["substance"])


if __name__ == "__main__":
    unittest.main()
