"""Regression cases from the supplied intake trail and clinician overview."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from karma.causality import evidence_hash, effective_reviews
from karma.clinical import build_clinical_record
from karma.interviewer import _fixed_assistant_reply, _normalize_current_only, _record_safety_from_normalized
from karma.mood_mvp_questions import (
    ACTIVATION_ASSOCIATED_DOMAINS, MDE_DOMAINS, MVP_QUESTIONS, AnswerKind,
    chip_options_for, patient_facing_text, psychosis_route,
)
from karma.mood_rules import build_clinician_cds, build_diagnosis_report, features_from_answers, _decisions_for_qid
from karma.notes import (
    _record, build_cds_ai_rationale_fallback, progress_payload,
    refresh_and_save, session_from_record, write_cds_ai_rationale,
)
from karma.packet import build_doctor_packet
from karma.normalizer import normalize_answer, parse_normalize_payload
from karma.session import Session, Turn
from tests.test_assessed_periods import period_answers
from tests.test_exclusion_causality import reviewed


def supplied_intake(*, prior_psychosis_answers=True):
    changes = dict.fromkeys(("D01", "D02", "D03", "D04", "D10", "D11", "D12", "D14", "D16", "D17", "B05", "B16", "B06", "B02", "B07", "B12", "B08", "B09", "B11", "B13", "B20", "B22"), "PRESENT")
    changes.update(M03=14, B03=14, B21="ABSENT", B23="PAST", B25="NO", D21="CURRENT", P03="NO")
    if not prior_psychosis_answers:
        changes.update(P01=None, P02=None)
    answers = period_answers(**changes)
    for qid, payload in answers.items():
        payload["asked"] = patient_facing_text(qid)
        payload["raw"] = payload.get("evidence") or str(payload["value"])
    for qid, reply in {"D16": "Yes, slowed down", "D17": "Yes, restless inside", "B08": "Yes, talking more/faster", "B09": "Yes, thoughts racing", "B12": "Yes, many more plans", "B13": "Yes, riskier than usual"}.items():
        answers[qid]["raw"] = answers[qid]["evidence"] = reply
    return answers


class IntakeEvidenceAlignmentTests(unittest.TestCase):
    def test_supplied_intake_has_eight_depressive_and_seven_activation_domains(self):
        cds = build_clinician_cds(supplied_intake())
        self.assertEqual(cds["primary"], "Bipolar I")
        self.assertEqual(cds["mde"]["domain_count"], 8)
        self.assertEqual(cds["activation"]["associated_count"], 7)
        labels = ("Decreased need for sleep", "Grandiosity", "Increased / pressured speech", "Racing thoughts / flight of ideas", "Distractibility", "Increased goal-directed activity", "Risky / high-consequence activity")
        for label in labels:
            item = next(item for item in cds["activation"]["items"] if item["text"] == label)
            self.assertTrue(item["ok"], label)
            self.assertEqual(item["state"], "present")
        self.assertEqual(cds["statuses"]["hypomania"], "not_met")
        self.assertFalse(cds["criteria"]["hypomanic_episode"]["candidate"])
        self.assertIn("excludes hypomania", cds["rule_result"]["hypomanic_episode"])
        self.assertIn("contributors unresolved", cds["mde"]["result_label"])
        self.assertEqual(cds["episode_context"]["current_activation_psychosis"], "not_assessed")

    def test_every_associated_symptom_affects_the_count_and_matching_checklist(self):
        for qids in ACTIVATION_ASSOCIATED_DOMAINS.values():
            qid = qids[0]
            answers = supplied_intake()
            answers[qid]["value"] = "ABSENT"
            cds = build_clinician_cds(answers)
            self.assertEqual(cds["criteria"]["manic_episode"]["associated_count"], 6, qid)
            self.assertEqual(cds["activation"]["associated_count"], 6)

    def test_slowing_and_restlessness_are_canonical_even_for_legacy_saved_features(self):
        answers = supplied_intake()
        answers["D16"]["feature"] = "psychomotor_agitation"
        answers["D17"]["feature"] = "psychomotor_retardation"
        answers["D17"]["value"] = "ABSENT"
        original = deepcopy(answers)
        snapshot = evidence_hash(answers)
        reviews = reviewed(answers, decision="UNLIKELY")
        features = features_from_answers(answers)
        self.assertEqual(features["psychomotor_retardation"], "PRESENT")
        self.assertEqual(features["psychomotor_agitation"], "ABSENT")
        cds = build_clinician_cds(answers, causality_reviews=reviews)
        rows = {row["question_id"]: row for row in cds["findings"]}
        self.assertEqual(rows["D16"]["feature"], "psychomotor_retardation")
        self.assertEqual(rows["D17"]["feature"], "psychomotor_agitation")
        self.assertEqual(rows["D16"]["original_feature"], "psychomotor_agitation")
        self.assertEqual(answers, original)
        self.assertEqual(evidence_hash(answers), snapshot)
        self.assertTrue(effective_reviews(answers, reviews)["substance"]["valid"])

    def test_trail_explains_core_gates_and_does_not_use_generic_duration_for_mde(self):
        cds = build_clinician_cds(supplied_intake())
        rows = {row["question_id"]: row for row in cds["interview_trail"]}
        self.assertNotIn("supports ≥2-week MDE", " ".join(rows["M03"]["decisions"]))
        self.assertIn("D20", " ".join(rows["M03"]["decisions"]))
        for qid in ("B04", "B05", "B16", "B07"):
            self.assertTrue(rows[qid]["decisions"], qid)
        for qid in ("D19", "D20", "F07"):
            self.assertFalse(any("Feeds provisional direction" in item for item in rows[qid]["decisions"]))

    def test_each_live_field_has_an_explicit_engine_safety_or_review_use(self):
        answers = supplied_intake()
        report = build_diagnosis_report(answers)
        features = features_from_answers(answers)
        for qid, spec in MVP_QUESTIONS.items():
            value = {AnswerKind.SYMPTOM: "UNCERTAIN", AnswerKind.TRI_STATE: "UNSURE", AnswerKind.EPISODE_TIMING: "UNSURE", AnswerKind.DURATION_DAYS: 14, AnswerKind.FUNCTION: "CLEAR_BUT_MANAGEABLE", AnswerKind.CAUSAL_SEQUENCE: "AFTER", AnswerKind.EXPOSURE_RESPONSE: "UNCHANGED", AnswerKind.FREE_TEXT: "Patient details", AnswerKind.EPISODE_COUNT: "UNSURE", AnswerKind.CYCLE_COUNT: "UNSURE", AnswerKind.RECOVERY_INTERVAL: "UNSURE", AnswerKind.PDD_COURSE:"UNSURE"}[spec.answer_kind]
            self.assertTrue(_decisions_for_qid(qid, value, features=features, report=report), qid)


class PsychosisRedundancyTests(unittest.TestCase):
    def test_positive_b22_reuses_presence_and_overlap_without_inventing_answers(self):
        answers = supplied_intake(prior_psychosis_answers=False)
        self.assertEqual(psychosis_route(answers), ("P03",))
        report = build_diagnosis_report(answers)
        psych = report["psychosis_timing"]
        self.assertEqual(psych["presence"], "present")
        self.assertEqual(psych["during_mood_changes"], "YES")
        self.assertEqual(psych["during_mood_evidence_question_ids"], ["B22"])
        self.assertEqual(psych["outside_mood_state"], "absent")
        self.assertFalse(psych["missing_information"])
        self.assertNotIn("P01", answers)
        self.assertNotIn("P02", answers)
        progress = progress_payload(Session(answers=answers))
        self.assertEqual(progress["route_count"], 39)
        gate = next(gate for gate in progress["open_gates"] if gate["id"] == "psychosis_timing")
        self.assertEqual(gate["question_ids"], ["P03"])

    def test_absent_or_uncertain_activation_does_not_skip_lifetime_and_overlap(self):
        for value in ("ABSENT", "UNCERTAIN"):
            answers = period_answers(B22=value, P01="PRESENT", P02=None, P03=None)
            self.assertEqual(psychosis_route(answers), ("P01", "P02", "P03"))

    def test_during_and_outside_can_both_be_positive_and_outside_duration_stays_required(self):
        answers = supplied_intake(prior_psychosis_answers=False)
        answers["P03"]["value"] = "YES"
        self.assertEqual(psychosis_route(answers), ("P03", "P05"))
        psych = build_diagnosis_report(answers)["psychosis_timing"]
        self.assertEqual(psych["during_mood_changes"], "YES")
        self.assertEqual(psych["outside_mood_state"], "present")
        self.assertIsNone(psych["outside_duration_days"])
        self.assertTrue(psych["differential"])

    def test_legacy_answers_remain_visible_and_conflicting_overlap_is_flagged(self):
        answers = supplied_intake()
        self.assertEqual(psychosis_route(answers), ("P01", "P02", "P03"))
        answers["P02"]["value"] = "NO"
        psych = build_diagnosis_report(answers)["psychosis_timing"]
        self.assertTrue(any("B22" in item and "P02" in item for item in psych["contradictory_evidence"]))


class CountAndGateUncertaintyTests(unittest.TestCase):
    def test_unknown_activation_features_cannot_clear_a_possible_manic_or_hypomanic_period(self):
        for severity, duration in (("PRESENT", 14), ("ABSENT", 5)):
            answers = supplied_intake()
            for qids in ACTIVATION_ASSOCIATED_DOMAINS.values():
                answers[qids[0]]["value"] = "ABSENT"
            for qid in ("B02", "B06"):
                answers[qid]["value"] = "PRESENT"
            answers["B08"]["value"] = "UNCERTAIN"
            answers["B20"]["value"] = severity
            answers["B21"]["value"] = answers["B22"]["value"] = "ABSENT"
            answers["B03"]["value"] = duration
            report = build_diagnosis_report(answers)
            self.assertTrue(report["route_complete"])
            self.assertEqual(report["primary"], "Complete bipolar assessment")
            episode = report["criteria"]["manic_episode" if severity == "PRESENT" else "hypomanic_episode"]
            self.assertEqual(episode["associated_count"], 2)
            self.assertEqual(episode["possible_associated_count"], 3)
            self.assertEqual(episode["status"], "unknown_incomplete")

    def test_unknown_depressive_domains_are_not_forced_into_a_completed_negative(self):
        answers = period_answers(B01="NO")
        for qids in MDE_DOMAINS.values():
            for qid in qids:
                answers[qid]["value"] = "ABSENT"
        for qid in ("D01", "D02", "D03"):
            answers[qid]["value"] = "PRESENT"
        for qid in ("D04", "D10"):
            answers[qid]["value"] = "UNCERTAIN"
        report = build_diagnosis_report(answers)
        self.assertTrue(report["route_complete"])
        self.assertEqual(report["primary"], "Incomplete assessment")
        mde = report["criteria"]["major_depressive_episode"]
        self.assertEqual(mde["domain_count"], 3)
        self.assertEqual(mde["possible_domain_count"], 5)
        self.assertEqual(mde["status"], "unknown_incomplete")

    def test_unknown_clustering_and_impairment_remain_unknown(self):
        for qid, value in (("D19", "UNSURE"), ("F07", "UNCERTAIN"), ("F07", "UNKNOWN"), ("F07", "unexpected_value")):
            answers = period_answers(B01="NO", **{qid: value})
            report = build_diagnosis_report(answers)
            self.assertTrue(report["route_complete"])
            self.assertEqual(report["primary"], "Incomplete assessment")
            self.assertEqual(report["criteria"]["major_depressive_episode"]["status"], "unknown_incomplete")
            self.assertFalse(report["criteria"]["major_depressive_episode"]["symptom_met"])
            self.assertTrue(any(qid in item for item in report["missing_information"]))

    def test_unknown_depressed_mood_is_not_treated_as_denial_when_other_domains_qualify(self):
        report = build_diagnosis_report(period_answers(B01="NO", D01="UNCERTAIN", D02="ABSENT"))
        self.assertEqual(report["primary"], "Incomplete assessment")
        self.assertEqual(report["criteria"]["major_depressive_episode"]["status"], "unknown_incomplete")
        self.assertTrue(any("D01/D02" in item for item in report["missing_information"]))

    def test_known_positive_count_still_meets_criteria_with_irrelevant_unknowns(self):
        answers = supplied_intake()
        answers["B11"]["value"] = "UNCERTAIN"
        answers["D11"]["value"] = "UNCERTAIN"
        report = build_diagnosis_report(answers)
        self.assertEqual(report["primary"], "Bipolar I")
        self.assertTrue(report["criteria"]["manic_episode"]["met"])
        self.assertTrue(report["criteria"]["major_depressive_episode"]["symptom_met"])


class LiveIntakeRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def test_supplied_pattern_replay_is_shorter_and_survives_reload(self):
        expected = supplied_intake(prior_psychosis_answers=False)
        session = Session()
        client = MagicMock()
        asked = []
        for _ in range(80):
            qid = session.next_question_id()
            if qid is None:
                break
            self.assertIn(qid, expected)
            session.current_qid = qid
            question = _fixed_assistant_reply(session)
            session.turns.append(Turn(role="assistant", text=question, qid=qid))
            value = expected[qid]["value"]
            reply = next((label for label, normalized in chip_options_for(qid) if normalized == value), str(value))
            client.chat_json = AsyncMock(return_value={"normalized": value, "evidence": reply})
            await _normalize_current_only(client, session, reply)
            self.assertEqual(session.answers[qid]["asked"], question)
            asked.append(qid)
        self.assertEqual(len(asked), 39)
        self.assertNotIn("P01", asked)
        self.assertNotIn("P02", asked)
        self.assertTrue(session.mvp_complete())
        self.assertNotIn("psychosis", session.safety_flags)
        self.assertIn("activation_psychosis_review", session.safety_flags)
        session.complete = True
        session.finalize_diagnosis()
        with TemporaryDirectory() as directory:
            store = Path(directory) / "notes.json"
            with patch("karma.notes.STORE", store), patch("karma.db.db_available", return_value=False), patch("karma.notes._use_file_store", return_value=True):
                refresh_and_save(session, require_persistence=True)
                row = json.loads(store.read_text())["by_session"][session.id]
        restored = session_from_record(row)
        self.assertEqual(restored.finalize_diagnosis()["primary"], "Bipolar I")
        self.assertEqual(build_clinician_cds(restored.answers)["activation"]["associated_count"], 7)
        self.assertFalse(build_doctor_packet(restored)["safety"]["immediate_action_needed"])

    def test_current_experiences_and_command_experiences_still_raise_existing_flags(self):
        for qid in ("B22", "SR10"):
            session = Session(answers=period_answers(B23="CURRENT"))
            _record_safety_from_normalized(session, qid, "PRESENT")
            self.assertIn("psychosis", session.safety_flags)

    def test_actual_safety_question_asks_about_the_evidence_we_extract(self):
        ask = patient_facing_text("D18")
        self.assertIn("wishing you wouldn't wake up", ask)
        self.assertIn("hurting yourself", ask)
        self.assertNotIn("No, I feel safe", [label for label, _ in chip_options_for("D18")])

    def test_safety_questions_name_the_field_and_its_time_window(self):
        expected = {
            "SR02": "ending your life", "SR07": "harm or kill yourself recently",
            "SR08": "end your life before", "SR11": "using anything today",
            "SR12": "right now", "SR13": "right now",
        }
        for qid, phrase in expected.items():
            self.assertIn(phrase, patient_facing_text(qid), qid)
            self.assertEqual(patient_facing_text(qid), MVP_QUESTIONS[qid].text)
        self.assertNotIn("No, just passing", [label for label, _ in chip_options_for("SR02")])

    async def test_safety_chips_bind_to_explicit_questions_without_model_inference(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Chips must not call model"))
        for qid in ("D18", "SR02", "SR03", "SR04", "SR05", "SR06", "SR07", "SR08", "SR10", "SR11", "SR12", "SR13"):
            for label, expected in chip_options_for(qid):
                result = await normalize_answer(MVP_QUESTIONS[qid], label, client)
                self.assertEqual(result["normalized"], expected, (qid, label))
                self.assertEqual(result["evidence"], label)

    def test_reassurance_alone_does_not_deny_thoughts_or_establish_a_positive(self):
        spec = MVP_QUESTIONS["D18"]
        for reply in ("I feel safe", "I can keep myself safe."):
            result = parse_normalize_payload(spec, {"normalized": "ABSENT", "evidence": reply}, reply)
            self.assertEqual(result["normalized"], "UNCERTAIN")
            self.assertEqual(result["evidence"], reply)
        reply = "No, none of those thoughts"
        self.assertEqual(parse_normalize_payload(spec, {"normalized": "ABSENT", "evidence": reply}, reply)["normalized"], "ABSENT")

    async def test_inconsistent_model_counts_or_hypomania_claims_use_rule_explanation(self):
        for body in ("Seven of nine depressive domains are present.", "7/9 depressive domains are present.", "Hypomania was only a candidate.", "Current psychosis is present."):
            session = Session(answers=supplied_intake(), complete=True)
            session.finalize_diagnosis()
            client = MagicMock()
            client.chat_json = AsyncMock(return_value={"lead": "A model explanation", "sections": [{"title": "Episode", "body": body}]})
            rationale = await write_cds_ai_rationale(client, session)
            self.assertEqual(rationale["source"], "fallback", body)
            self.assertEqual(rationale["fallback_reason"], "model_claims_conflict_with_rules")
            self.assertIn("eight of nine", rationale["summary"].lower())
            self.assertIn("manic screening criteria", rationale["lead"])

    async def test_consistent_paraphrase_keeps_the_rule_owned_diagnostic_lead(self):
        session = Session(answers=supplied_intake(), complete=True)
        session.finalize_diagnosis()
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"headline": "A model heading", "lead": "Bipolar I because depression is present", "sections": [{"title": "Depressive episode", "body": "Eight of nine depressive symptom domains are reported."}]})
        rationale = await write_cds_ai_rationale(client, session)
        self.assertEqual(rationale["source"], "ai")
        self.assertEqual(rationale["headline"], "Why Bipolar I Disorder")
        self.assertNotIn("because depression", rationale["lead"])
        self.assertIn("manic screening criteria", rationale["lead"])

    async def test_valid_threshold_explanation_is_distinct_from_a_wrong_confirmed_count(self):
        for body, expected_source in (("At least five of nine depressive domains are required; eight of nine are reported.", "ai"), ("Seven of nine depressive domains are present; the duration criterion is required.", "fallback")):
            session = Session(answers=supplied_intake(), complete=True)
            session.finalize_diagnosis()
            client = MagicMock()
            client.chat_json = AsyncMock(return_value={"sections": [{"title": "Depressive episode", "body": body}]})
            self.assertEqual((await write_cds_ai_rationale(client, session))["source"], expected_source)


if __name__ == "__main__":
    unittest.main()
