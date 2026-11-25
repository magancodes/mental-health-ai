"""Borderline personality disease form: L-block route and Section II gate."""

from __future__ import annotations

import unittest

from karma.bpd_rules import bpd_gate_criteria
from karma.mood_mvp_questions import (
    BPD_ORDER,
    MVP_QUESTIONS,
    bpd_route,
    mvp_route,
    opens_bpd_block,
)
from karma.mood_rules import build_diagnosis_report, determine_diagnosis
from karma.notes import _module_rows
from karma.session import Session
from tests.test_mood_mvp_one_question import _mdd_session_answers


def _ans(qid: str, value):
    return {
        "value": value,
        "feature": MVP_QUESTIONS[qid].feature,
        "evidence": str(value),
    }


def _bpd_full(**overrides):
    base = {
        "L10": "YES",
        "L01": "PRESENT",
        "L02": "PRESENT",
        "L03": "PRESENT",
        "L04": "PRESENT",
        "L05": "PRESENT",
        "L06": "ABSENT",
        "L07": "ABSENT",
        "L08": "ABSENT",
        "L09": "ABSENT",
        "L11": "YES",
        "L12": "CLEAR_BUT_MANAGEABLE",
    }
    base.update(overrides)
    return {qid: _ans(qid, value) for qid, value in base.items()}


class BpdFormRoutingTests(unittest.TestCase):
    def test_closed_gate_is_one_screen_before_rule_outs(self):
        answers = {
            "B01": _ans("B01", "NO"),
            "P01": _ans("P01", "ABSENT"),
        }
        route = mvp_route(answers)
        self.assertLess(route.index("P01"), route.index("L10"))
        self.assertLess(route.index("L10"), route.index("SUB01"))
        self.assertEqual(bpd_route(answers), ("L10",))
        self.assertFalse(opens_bpd_block("NO"))

    def test_open_gate_asks_every_criterion(self):
        self.assertTrue(opens_bpd_block("YES"))
        self.assertTrue(opens_bpd_block("UNSURE"))
        route = bpd_route({"L10": _ans("L10", "YES")})
        self.assertEqual(route[0], "L10")
        for qid in BPD_ORDER:
            self.assertIn(qid, route)
        self.assertEqual(route[1], "L01")


class BpdCriteriaTests(unittest.TestCase):
    def test_five_criteria_meet_the_section_ii_pattern(self):
        features = {MVP_QUESTIONS[q].feature: a["value"] for q, a in _bpd_full().items()}
        gate = bpd_gate_criteria(features)
        self.assertTrue(gate["met"])
        self.assertEqual(gate["criterion_count"], 5)
        self.assertEqual(gate["status"], "met")

    def test_four_criteria_do_not_meet(self):
        features = {
            MVP_QUESTIONS[q].feature: a["value"]
            for q, a in _bpd_full(L05="ABSENT").items()
        }
        gate = bpd_gate_criteria(features)
        self.assertFalse(gate["met"])
        self.assertEqual(gate["status"], "not_met")

    def test_pattern_is_primary_when_mood_is_not_established(self):
        answers = _mdd_session_answers()
        answers["D01"] = _ans("D01", "ABSENT")
        answers["D02"] = _ans("D02", "ABSENT")
        answers.update(_bpd_full())
        labels = determine_diagnosis(answers)
        self.assertEqual(labels[0], "Borderline PD")
        report = build_diagnosis_report(answers)
        self.assertEqual(report["primary"], "Borderline PD")
        self.assertEqual(report["criteria"]["borderline_pd"]["status"], "met")

    def test_established_mood_keeps_primary_and_lists_the_pattern(self):
        answers = {**_mdd_session_answers(), **_bpd_full()}
        labels = determine_diagnosis(answers)
        self.assertEqual(labels[0], "MDD")
        self.assertIn("Borderline PD", labels)
        report = build_diagnosis_report(answers)
        self.assertEqual(report["primary"], "MDD")
        self.assertEqual(report["comorbid"], ["Borderline PD"])
        modules, _, _, _ = _module_rows(Session(answers=answers))
        patterns = next(row for row in modules if row["id"] == "patterns")
        self.assertEqual(patterns["title"], "Longer-term patterns")
        self.assertGreaterEqual(patterns["total"], 12)
        self.assertIn("L01", [item["question_id"] for item in patterns["items"]])


if __name__ == "__main__":
    unittest.main()
