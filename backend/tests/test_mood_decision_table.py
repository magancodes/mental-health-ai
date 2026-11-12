"""Mood MVP diagnostic decision-table rows (Tier 1 rule extensions)."""

from __future__ import annotations

import unittest

from karma.causality import evidence_hash, effective_reviews


def _causal_review(answers, source):
    return {source: {"decision": "LIKELY", "source": "clinician", "clinician_id": "test-clinician",
                     "rationale": "Synthetic clinician-adjudicated cause", "evidence_hash": evidence_hash(answers)}}


from karma.mood_rules import (
    build_clinician_cds,
    build_diagnosis_report,
    determine_diagnosis,
    exclusion_gate_criteria,
    hypomanic_gate_criteria,
    manic_gate_criteria,
    mde_gate_criteria,
)


def _mde_symptom_features(**overrides) -> dict:
    """Complete MDE symptom set (exclusions / bipolar left to caller)."""
    base = {
        "depressed_mood": "PRESENT",
        "anhedonia": "PRESENT",
        "low_energy": "PRESENT",
        "sleep_change": "PRESENT",
        "appetite_change": "PRESENT",
        "concentration_or_indecision": "PRESENT",
        "depressive_symptoms_same_period": "YES",
        "depressive_period_timing": "CURRENT",
        "depressive_episode_two_weeks": "YES",
        "functional_impairment": "CLEAR_BUT_MANAGEABLE",
    }
    base.update(overrides)
    return base


def _cleared_exclusions() -> dict:
    return {
        "possible_substance_contribution": "NO",
        "possible_medication_contribution": "NO",
        "possible_medical_condition_contribution": "NO",
    }


def _activation_core_features(**overrides) -> dict:
    """Core + associated activation features (duration/severity left to caller)."""
    base = {
        "lifetime_activation_history": "YES",
        "elevated_or_expansive_mood": "PRESENT",
        "irritable_mood": "ABSENT",
        "increased_energy_or_activity": "PRESENT",
        "decreased_need_for_sleep": "PRESENT",
        "grandiosity": "PRESENT",
        "pressured_or_increased_speech": "PRESENT",
        "racing_thoughts_or_flight_of_ideas": "PRESENT",
        "distractibility": "ABSENT",
        "increased_goal_directed_activity": "ABSENT",
        "risky_or_high_consequence_activity": "ABSENT",
        "activation_baseline_change": "YES",
        "activation_period_timing": "PAST",
        "other_activation_periods": "NO",
        "activation_marked_impairment": "ABSENT",
        "activation_hospitalization": "ABSENT",
        "activation_psychosis": "ABSENT",
    }
    base.update(overrides)
    return base


class DecisionTableTests(unittest.TestCase):
    def test_mania_requires_explicit_baseline_change(self):
        for baseline, expected_status in (
            ("YES", "met"),
            ("NO", "not_met"),
            ("UNSURE", "unknown_incomplete"),
            (None, "unknown_incomplete"),
        ):
            with self.subTest(baseline=baseline):
                features = {
                    **_activation_core_features(
                        activation_duration_days=10,
                        activation_marked_impairment="PRESENT",
                    ),
                    **_cleared_exclusions(),
                }
                if baseline is None:
                    features.pop("activation_baseline_change")
                else:
                    features["activation_baseline_change"] = baseline

                mania = manic_gate_criteria(features)
                self.assertEqual(mania["met"], baseline == "YES")
                self.assertEqual(mania["status"], expected_status)
                self.assertEqual(mania["observable_change"], baseline == "YES")
                self.assertEqual(mania["baseline_change"], baseline)
                self.assertEqual(
                    "Bipolar I" in determine_diagnosis(features), baseline == "YES"
                )

    def test_mania_severity_does_not_bypass_baseline_change(self):
        for severity in (
            {"activation_duration_days": 2, "activation_hospitalization": "PRESENT"},
            {"activation_duration_days": 2, "activation_psychosis": "PRESENT"},
        ):
            for baseline in ("YES", "NO", "UNSURE", None):
                with self.subTest(severity=severity, baseline=baseline):
                    features = {
                        **_activation_core_features(**severity),
                        **_cleared_exclusions(),
                    }
                    if baseline is None:
                        features.pop("activation_baseline_change")
                    else:
                        features["activation_baseline_change"] = baseline
                    self.assertEqual(manic_gate_criteria(features)["met"], baseline == "YES")
                    self.assertEqual(
                        "Bipolar I" in determine_diagnosis(features), baseline == "YES"
                    )

    def test_denied_baseline_change_does_not_become_mania_candidate(self):
        features = _activation_core_features(
            activation_duration_days=5,
            activation_marked_impairment="PRESENT",
            activation_baseline_change="NO",
        )
        self.assertEqual(manic_gate_criteria(features)["status"], "not_met")

    def test_row1_mdd_direction(self):
        features = {
            **_mde_symptom_features(),
            **_cleared_exclusions(),
            "lifetime_activation_history": "NO",
        }
        self.assertEqual(mde_gate_criteria(features)["status"], "met")
        self.assertEqual(manic_gate_criteria(features)["status"], "not_met")
        self.assertEqual(hypomanic_gate_criteria(features)["status"], "not_met")
        self.assertEqual(exclusion_gate_criteria(features)["status"], "cleared")
        self.assertEqual(determine_diagnosis(features), ["MDD"])
        report = build_diagnosis_report(features)
        self.assertEqual(report["primary"], "MDD")
        self.assertEqual(report["engine_result"], "MDD direction")

    def test_row2_bipolar_i_direction(self):
        features = {
            **_activation_core_features(
                activation_duration_days=10,
                activation_marked_impairment="PRESENT",
            ),
            **_cleared_exclusions(),
        }
        self.assertEqual(manic_gate_criteria(features)["status"], "met")
        self.assertEqual(determine_diagnosis(features), ["Bipolar I"])
        report = build_diagnosis_report(features)
        self.assertEqual(report["primary"], "Bipolar I")
        self.assertEqual(report["engine_result"], "Bipolar I direction")

    def test_row3_bipolar_ii_direction(self):
        features = {
            **_mde_symptom_features(),
            **_activation_core_features(activation_duration_days=5),
            **_cleared_exclusions(),
        }
        self.assertEqual(hypomanic_gate_criteria(features)["status"], "met")
        self.assertFalse(manic_gate_criteria(features)["met"])
        self.assertEqual(determine_diagnosis(features), ["Bipolar II"])
        report = build_diagnosis_report(features)
        self.assertEqual(report["engine_result"], "Bipolar II direction")

    def test_row4_hypomania_without_mde_longitudinal_review(self):
        features = {
            "depressed_mood": "ABSENT",
            "anhedonia": "ABSENT",
            "low_energy": "ABSENT",
            "sleep_change": "ABSENT",
            "appetite_change": "ABSENT",
            "concentration_or_indecision": "ABSENT",
            "worthlessness_or_guilt": "ABSENT",
            "psychomotor_agitation": "ABSENT",
            "psychomotor_retardation": "ABSENT",
            "death_or_self_harm_thoughts": "ABSENT",
            "depressive_symptoms_same_period": "NO",
            "depressive_episode_two_weeks": "NO",
            "current_mood_duration_days": 3,
            "functional_impairment": "NONE_OR_MINIMAL",
            **_activation_core_features(activation_duration_days=5),
            **_cleared_exclusions(),
        }
        self.assertEqual(hypomanic_gate_criteria(features)["status"], "met")
        self.assertNotEqual(mde_gate_criteria(features)["status"], "met")
        self.assertEqual(determine_diagnosis(features), ["Longitudinal review"])
        report = build_diagnosis_report(features)
        self.assertIn("longitudinal review", report["engine_result"].lower())

    def test_row5_mde_met_bipolar_unknown_do_not_finalize_mdd(self):
        features = {
            **_mde_symptom_features(),
            **_cleared_exclusions(),
            "lifetime_activation_history": "YES",
            # Bipolar block open but activation items unanswered.
        }
        mania = manic_gate_criteria(features)
        hypo = hypomanic_gate_criteria(features)
        self.assertEqual(mania["status"], "unknown_incomplete")
        self.assertEqual(hypo["status"], "unknown_incomplete")
        self.assertEqual(
            determine_diagnosis(features),
            ["Complete bipolar assessment"],
        )
        report = build_diagnosis_report(features)
        self.assertEqual(report["primary"], "Complete bipolar assessment")
        self.assertNotEqual(report["primary"], "MDD")

    def test_row6_causality_hold(self):
        features = {
            **_mde_symptom_features(),
            "lifetime_activation_history": "NO",
            "possible_substance_contribution": "YES",
            "possible_medication_contribution": "NO",
            "possible_medical_condition_contribution": "NO",
        }
        self.assertEqual(
            exclusion_gate_criteria(features, effective_reviews(features, _causal_review(features, "substance")))["status"],
            "likely_causal",
        )
        self.assertEqual(determine_diagnosis(features, _causal_review(features, "substance")), ["Causality hold"])
        # Causality also holds when mania would otherwise fire.
        mania_features = {
            **_activation_core_features(
                activation_duration_days=10,
                activation_marked_impairment="PRESENT",
            ),
            "possible_substance_contribution": "YES",
            "possible_medication_contribution": "NO",
            "possible_medical_condition_contribution": "NO",
        }
        self.assertTrue(manic_gate_criteria(mania_features)["met"])
        self.assertEqual(determine_diagnosis(mania_features, _causal_review(mania_features, "substance")), ["Causality hold"])

    def test_row7_subthreshold_criteria_not_established(self):
        features = {
            "depressed_mood": "PRESENT",
            "anhedonia": "ABSENT",
            "low_energy": "PRESENT",
            "sleep_change": "PRESENT",
            "appetite_change": "ABSENT",
            "concentration_or_indecision": "ABSENT",
            "worthlessness_or_guilt": "ABSENT",
            "psychomotor_agitation": "ABSENT",
            "psychomotor_retardation": "ABSENT",
            "death_or_self_harm_thoughts": "ABSENT",
            "depressive_symptoms_same_period": "YES",
            "depressive_episode_two_weeks": "YES",
            "functional_impairment": "CLEAR_BUT_MANAGEABLE",
            "lifetime_activation_history": "NO",
            **_cleared_exclusions(),
        }
        self.assertEqual(mde_gate_criteria(features)["status"], "subthreshold")
        self.assertEqual(
            determine_diagnosis(features),
            ["Criteria not established"],
        )

    def test_short_psychotic_activation_meets_reference_mania_duration_gate(self):
        for duration in (1, 3, 5, 6, "UNSURE", None):
            with self.subTest(duration=duration):
                features = {
                    **_activation_core_features(
                        activation_duration_days=duration,
                        activation_psychosis="PRESENT",
                    ),
                    **_cleared_exclusions(),
                }
                if duration is None:
                    features.pop("activation_duration_days")
                mania = manic_gate_criteria(features)
                self.assertTrue(mania["met"])
                self.assertTrue(mania["duration_gate"])
                self.assertEqual(mania["duration_exceptions"], ["psychosis"])
                self.assertEqual(determine_diagnosis(features), ["Bipolar I"])
                self.assertFalse(hypomanic_gate_criteria(features)["met"])

    def test_mania_duration_boundary_and_hospitalization_exception(self):
        for duration, hospitalization, psychosis, expected, exceptions in (
            (6, "ABSENT", "ABSENT", False, []),
            (7, "ABSENT", "ABSENT", True, []),
            (3, "PRESENT", "ABSENT", True, ["hospitalization"]),
            (3, "PRESENT", "PRESENT", True, ["hospitalization", "psychosis"]),
            (7, "ABSENT", "PRESENT", True, []),
            (5, "ABSENT", "UNCERTAIN", False, []),
            (5, "ABSENT", None, False, []),
        ):
            with self.subTest(duration=duration, hospital=hospitalization, psychosis=psychosis):
                features = _activation_core_features(
                    activation_duration_days=duration,
                    activation_hospitalization=hospitalization,
                    activation_psychosis=psychosis,
                    activation_marked_impairment="PRESENT",
                )
                mania = manic_gate_criteria(features)
                self.assertEqual(mania["duration_gate"], expected)
                self.assertEqual(mania["met"], expected)
                self.assertEqual(mania["duration_exceptions"], exceptions)

    def test_psychosis_exception_does_not_replace_other_mania_gates(self):
        for missing_gate in (
            {"increased_energy_or_activity": "ABSENT"},
            {"elevated_or_expansive_mood": "ABSENT"},
            {"grandiosity": "ABSENT", "pressured_or_increased_speech": "ABSENT"},
            {"elevated_or_expansive_mood": "ABSENT", "irritable_mood": "PRESENT",
             "racing_thoughts_or_flight_of_ideas": "ABSENT"},
        ):
            with self.subTest(missing_gate=missing_gate):
                features = {
                    **_activation_core_features(
                        activation_duration_days=3,
                        activation_psychosis="PRESENT",
                        **missing_gate,
                    ),
                    **_cleared_exclusions(),
                }
                mania = manic_gate_criteria(features)
                self.assertTrue(mania["duration_gate"])
                self.assertFalse(mania["met"])
                self.assertNotIn("Bipolar I", determine_diagnosis(features))

    def test_short_psychotic_activation_still_respects_causality_hold(self):
        for exclusion in _cleared_exclusions():
            with self.subTest(exclusion=exclusion):
                features = {
                    **_activation_core_features(
                        activation_duration_days=3,
                        activation_psychosis="PRESENT",
                    ),
                    **_cleared_exclusions(),
                    exclusion: "YES",
                }
                self.assertTrue(manic_gate_criteria(features)["met"])
                self.assertEqual(determine_diagnosis(features, _causal_review(features, {"possible_substance_contribution": "substance", "possible_medication_contribution": "medication", "possible_medical_condition_contribution": "medical"}[exclusion])), ["Causality hold"])

    def test_row8_psychosis_rejects_hypomania_and_establishes_mania(self):
        features = {
            **_activation_core_features(
                activation_duration_days=5,
                activation_psychosis="PRESENT",
            ),
            **_cleared_exclusions(),
        }
        hypo = hypomanic_gate_criteria(features)
        mania = manic_gate_criteria(features)
        self.assertFalse(hypo["met"])
        self.assertFalse(hypo["candidate"])
        self.assertEqual(hypo["status"], "not_met")
        self.assertTrue(hypo["excluded_by_mania_severity"])
        self.assertTrue(mania["met"])
        self.assertEqual(determine_diagnosis(features), ["Bipolar I"])
        report = build_diagnosis_report(features)
        self.assertEqual(
            report["engine_result"],
            "Bipolar I direction",
        )

    def test_row9_bipolar_i_longitudinal_precedence(self):
        """
        Mania outranks hypomania/BP-II (decision-table precedence).

        Same-episode severity markers make hypo.met and mania.met mutually
        exclusive in the MVP feature map, so explicit "longitudinal" wording
        is reserved for has_hypo + has_mania. Precedence is still enforced:
        mania met must never fall through to Bipolar II / MDD.
        """
        features = {
            **_mde_symptom_features(),
            **_activation_core_features(
                activation_duration_days=10,
                activation_marked_impairment="PRESENT",
            ),
            **_cleared_exclusions(),
        }
        self.assertTrue(manic_gate_criteria(features)["met"])
        self.assertFalse(hypomanic_gate_criteria(features)["met"])
        self.assertEqual(determine_diagnosis(features), ["Bipolar I"])
        report = build_diagnosis_report(features)
        self.assertEqual(report["primary"], "Bipolar I")
        self.assertEqual(report["engine_result"], "Bipolar I direction")
        # Even with MDE + activation severity, never emit BP-II / MDD.
        self.assertNotIn(report["primary"], {"Bipolar II", "MDD"})

    def test_row9_explicit_longitudinal_when_both_episode_flags_met(self):
        """Force both episode flags met to exercise the longitudinal label."""
        from unittest.mock import patch

        features = {
            **_mde_symptom_features(),
            **_activation_core_features(activation_duration_days=10),
            **_cleared_exclusions(),
        }
        with patch(
            "karma.mood_rules.manic_gate_criteria",
            return_value={
                "met": True,
                "status": "met",
                "core": True,
                "duration_days": 10,
                "duration_or_hospitalization": True,
                "associated_ok": True,
                "associated_count": 4,
                "severity": True,
                "severity_state": "present",
                "severity_findings": {"B20": "present", "B21": "absent", "B22": "absent"},
                "period_scope_resolved": True,
                "evidence_scope": "selected_activation_period",
                "psychosis": False,
            },
        ), patch(
            "karma.mood_rules.hypomanic_gate_criteria",
            return_value={
                "met": True,
                "status": "met",
                "core": True,
                "duration_days": 5,
                "duration_ok": True,
                "observable_change": True,
                "associated_ok": True,
                "associated_count": 4,
                "mania_severity_present": False,
                "severity_state": "absent",
                "severity_findings": {"B20": "absent", "B21": "absent", "B22": "absent"},
                "candidate": False,
                "psychosis": False,
            },
        ):
            self.assertEqual(
                determine_diagnosis(features),
                ["Bipolar I longitudinal"],
            )
            report = build_diagnosis_report(features)
            self.assertEqual(report["primary"], "Bipolar I")
            self.assertEqual(
                report["engine_result"],
                "Bipolar I takes longitudinal precedence",
            )

    def test_row10_incomplete_assessment(self):
        features = {
            "depressed_mood": "PRESENT",
            # Missing most MDE and bipolar inputs; exclusions unanswered.
        }
        self.assertEqual(
            determine_diagnosis(features),
            ["Incomplete assessment"],
        )
        report = build_diagnosis_report(features)
        self.assertIn("Incomplete assessment", report["engine_result"])

    def test_answered_exclusion_unsure_is_causality_hold_not_incomplete(self):
        """100% route with MEDC01=UNSURE → final Causality hold, not Incomplete."""
        features = {
            **_mde_symptom_features(),
            "lifetime_activation_history": "NO",
            "possible_substance_contribution": "NO",
            "possible_medication_contribution": "NO",
            "possible_medical_condition_contribution": "UNSURE",
        }
        self.assertEqual(exclusion_gate_criteria(features)["status"], "unsure")
        self.assertEqual(determine_diagnosis(features), ["Causality hold"])
        report = build_diagnosis_report(features)
        self.assertEqual(report["primary"], "Causality hold")
        self.assertNotEqual(report["primary"], "Incomplete assessment")

    def test_subthreshold_with_exclusion_unsure_is_criteria_not_established(self):
        features = {
            "depressed_mood": "PRESENT",
            "anhedonia": "ABSENT",
            "low_energy": "PRESENT",
            "sleep_change": "PRESENT",
            "appetite_change": "ABSENT",
            "concentration_or_indecision": "ABSENT",
            "worthlessness_or_guilt": "ABSENT",
            "psychomotor_agitation": "ABSENT",
            "psychomotor_retardation": "ABSENT",
            "death_or_self_harm_thoughts": "ABSENT",
            "depressive_symptoms_same_period": "YES",
            "depressive_episode_two_weeks": "YES",
            "functional_impairment": "CLEAR_BUT_MANAGEABLE",
            "lifetime_activation_history": "NO",
            "possible_substance_contribution": "NO",
            "possible_medication_contribution": "NO",
            "possible_medical_condition_contribution": "UNSURE",
        }
        self.assertEqual(mde_gate_criteria(features)["status"], "subthreshold")
        self.assertEqual(
            determine_diagnosis(features),
            ["Criteria not established"],
        )

    def test_incomplete_only_while_route_open(self):
        """Partial qid answers → Incomplete; filled route → final label, never Incomplete."""
        from tests.test_mood_mvp_one_question import _mdd_session_answers

        partial = {
            "M00": {"value": "low", "feature": "presenting_mood_concern"},
            "D01": {"value": "PRESENT", "feature": "depressed_mood"},
        }
        self.assertEqual(determine_diagnosis(partial), ["Incomplete assessment"])

        complete = _mdd_session_answers()
        # Depression-only mid-route (no B01 / exclusions yet) stays non-final.
        mid = {k: v for k, v in complete.items() if k.startswith(("M", "D", "F"))}
        mid_label = determine_diagnosis(mid)[0]
        self.assertIn(
            mid_label,
            {"Incomplete assessment", "Complete bipolar assessment"},
        )

        labels = determine_diagnosis(complete)
        self.assertNotEqual(labels, ["Incomplete assessment"])
        self.assertEqual(labels, ["MDD"])


class CdsWiringTests(unittest.TestCase):
    def test_session_and_cds_explain_short_psychotic_mania_duration_exception(self):
        from karma.mood_mvp_questions import MVP_QUESTIONS
        from karma.session import Session
        from tests.test_mood_mvp_one_question import _mdd_session_answers

        session = Session(answers=_mdd_session_answers())
        feature_qids = {spec.feature: qid for qid, spec in MVP_QUESTIONS.items()}
        for feature, value in _activation_core_features(
            activation_duration_days=3,
            activation_psychosis="PRESENT",
        ).items():
            session.store_normalized_answer(feature_qids[feature], normalized=value)
        for qid, value in (("P01", "PRESENT"), ("P02", "YES"), ("P03", "NO")):
            session.store_normalized_answer(qid, normalized=value)
        self.assertTrue(session.mvp_complete())
        report = session.finalize_diagnosis()
        self.assertEqual(report["primary"], "Bipolar I")
        self.assertTrue(report["provisional"])
        self.assertEqual(report["criteria"]["manic_episode"]["duration_days"], 3)
        cds = build_clinician_cds(session.answers)
        self.assertEqual(cds["primary"], report["primary"])
        gate_row = next(
            item for item in cds["activation"]["items"]
            if item["text"].startswith("Mania duration gate:")
        )
        self.assertTrue(gate_row["ok"])
        self.assertIn("psychosis exception", gate_row["text"])

    def test_session_and_cds_preserve_baseline_change_result(self):
        from karma.mood_mvp_questions import MVP_QUESTIONS
        from karma.session import Session
        from tests.test_mood_mvp_one_question import _mdd_session_answers

        feature_qids = {spec.feature: qid for qid, spec in MVP_QUESTIONS.items()}
        for baseline, expected_status in (
            ("YES", "met"),
            ("NO", "not_met"),
            ("UNSURE", "unknown_incomplete"),
            (None, "unknown_incomplete"),
        ):
            with self.subTest(baseline=baseline):
                session = Session(answers=_mdd_session_answers())
                activation = _activation_core_features(
                    activation_duration_days=10,
                    activation_marked_impairment="PRESENT",
                )
                for feature, value in activation.items():
                    session.store_normalized_answer(feature_qids[feature], normalized=value)
                if baseline is None:
                    session.answers.pop("B04")
                else:
                    session.store_normalized_answer("B04", normalized=baseline)

                self.assertEqual(session.mvp_complete(), baseline is not None)
                report = session.finalize_diagnosis()
                self.assertEqual(report["statuses"]["mania"], expected_status)
                self.assertEqual(report["primary"] == "Bipolar I", baseline == "YES")
                cds = build_clinician_cds(session.answers)
                self.assertEqual(cds["statuses"]["mania"], expected_status)
                self.assertEqual(cds["primary"], report["primary"])
                baseline_row = next(
                    item for item in cds["activation"]["items"] if "B04" in item["text"]
                )
                self.assertEqual(baseline_row["ok"], baseline == "YES")
                expected_word = {
                    "YES": "confirmed", "NO": "denied", "UNSURE": "uncertain", None: "not asked"
                }[baseline]
                self.assertIn(expected_word, baseline_row["text"])
                if baseline != "YES":
                    self.assertTrue(any("B04" in item for item in cds["unresolved"]))

    def test_cds_exposes_statuses_and_engine_result(self):
        features = {
            **_mde_symptom_features(),
            **_cleared_exclusions(),
            "lifetime_activation_history": "NO",
        }
        # CDS prefers answer payloads; flat features still build a report.
        cds = build_clinician_cds(features)
        self.assertEqual(cds["primary"], "MDD")
        self.assertEqual(cds["direction"], "Major Depressive Disorder")
        self.assertEqual(cds["engine_result"], "MDD direction")
        self.assertEqual(cds["statuses"]["mde"], "met")
        self.assertEqual(cds["statuses"]["mania"], "not_met")
        self.assertEqual(cds["statuses"]["exclusions"], "cleared")
        self.assertEqual(cds["rule_result"]["engine_result"], "MDD direction")

    def test_cds_complete_bipolar_assessment_state(self):
        features = {
            **_mde_symptom_features(),
            **_cleared_exclusions(),
            "lifetime_activation_history": "YES",
        }
        cds = build_clinician_cds(features)
        self.assertEqual(cds["primary"], "Complete bipolar assessment")
        self.assertIn("bipolar assessment", cds["current_state"].lower())
        self.assertTrue(
            any("bipolar" in u.lower() for u in cds["unresolved"])
        )


if __name__ == "__main__":
    unittest.main()
