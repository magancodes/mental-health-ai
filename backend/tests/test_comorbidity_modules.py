"""Live GAD / panic / PTSD / BPD route + gate criteria."""

from __future__ import annotations

import unittest

from karma.comorbidity_rules import (
    bpd_gate_criteria,
    gad_gate_criteria,
    panic_gate_criteria,
    ptsd_gate_criteria,
)
from karma.mood_mvp_questions import (
    BPD_ORDER,
    GAD_ORDER,
    MVP_QUESTIONS,
    PANIC_ORDER,
    PTSD_ORDER,
    comorbidity_route,
    mvp_route,
    next_mvp_question,
)
from karma.mood_rules import build_diagnosis_report, determine_diagnosis
from tests.test_mood_mvp_one_question import _mdd_session_answers


def _ans(qid: str, value):
    return {
        "value": value,
        "feature": MVP_QUESTIONS[qid].feature,
        "evidence": str(value),
    }


def _gad_full(**overrides):
    base = {
        "G01": "YES",
        "G02": "PRESENT",
        "G03": "YES",
        "G04": "PRESENT",
        "G05": "PRESENT",
        "G06": "PRESENT",
        "G07": "ABSENT",
        "G08": "ABSENT",
        "G09": "ABSENT",
        "G10": "CLEAR_BUT_MANAGEABLE",
    }
    base.update(overrides)
    return {qid: _ans(qid, value) for qid, value in base.items()}


def _panic_full(**overrides):
    base = {
        "K01": "YES",
        "K02": "PRESENT",
        "K03": "PRESENT",
        "K04": "ABSENT",
        "K05": "ABSENT",
        "K06": "YES",
        "K07": "YES",
        "K08": "ABSENT",
    }
    base.update(overrides)
    return {qid: _ans(qid, value) for qid, value in base.items()}


def _ptsd_full(**overrides):
    base = {
        "T01": "YES",
        "T02": "PRESENT",
        "T03": "PRESENT",
        "T04": "PRESENT",
        "T05": "PRESENT",
        "T06": "YES",
        "T07": "MAJOR_DISRUPTION",
    }
    base.update(overrides)
    return {qid: _ans(qid, value) for qid, value in base.items()}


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


class ComorbidityRoutingTests(unittest.TestCase):
    def test_closed_gates_sit_between_psychosis_and_rule_outs(self):
        answers = {
            "B01": _ans("B01", "NO"),
            "P01": _ans("P01", "ABSENT"),
        }
        route = mvp_route(answers)
        self.assertLess(route.index("P01"), route.index("G01"))
        self.assertLess(route.index("G01"), route.index("K01"))
        self.assertLess(route.index("K01"), route.index("T01"))
        self.assertLess(route.index("T01"), route.index("L10"))
        self.assertLess(route.index("L10"), route.index("SUB01"))
        for qid in (*GAD_ORDER, *PANIC_ORDER, *PTSD_ORDER, *BPD_ORDER):
            self.assertNotIn(qid, route)

    def test_open_gad_gate_extends_detail(self):
        answers = {"G01": _ans("G01", "YES")}
        route = comorbidity_route(answers)
        self.assertEqual(route[0], "G01")
        for qid in GAD_ORDER:
            self.assertIn(qid, route)

    def test_mdd_fixture_still_completes_to_mdd(self):
        answers = _mdd_session_answers()
        self.assertIsNone(next_mvp_question(answers))
        self.assertEqual(determine_diagnosis(answers), ["MDD"])


class ComorbidityCriteriaTests(unittest.TestCase):
    def test_gad_met(self):
        features = {MVP_QUESTIONS[q].feature: a["value"] for q, a in _gad_full().items()}
        gate = gad_gate_criteria(features)
        self.assertTrue(gate["met"])
        self.assertEqual(gate["associated_count"], 3)

    def test_gad_needs_three_associated(self):
        features = {
            MVP_QUESTIONS[q].feature: a["value"]
            for q, a in _gad_full(G06="ABSENT").items()
        }
        self.assertFalse(gad_gate_criteria(features)["met"])

    def test_panic_met(self):
        features = {MVP_QUESTIONS[q].feature: a["value"] for q, a in _panic_full().items()}
        self.assertTrue(panic_gate_criteria(features)["met"])

    def test_ptsd_met(self):
        features = {MVP_QUESTIONS[q].feature: a["value"] for q, a in _ptsd_full().items()}
        self.assertTrue(ptsd_gate_criteria(features)["met"])

    def test_bpd_met_with_five_criteria(self):
        features = {MVP_QUESTIONS[q].feature: a["value"] for q, a in _bpd_full().items()}
        gate = bpd_gate_criteria(features)
        self.assertTrue(gate["met"])
        self.assertEqual(gate["criterion_count"], 5)

    def test_gad_primary_when_mood_none(self):
        answers = {
            **{k: v for k, v in _mdd_session_answers().items() if k not in {"D01", "D02"}},
            "D01": _ans("D01", "ABSENT"),
            "D02": _ans("D02", "ABSENT"),
            **_gad_full(),
        }
        # Drop closed G01=NO from MDD fixture so GAD answers win.
        labels = determine_diagnosis(answers)
        self.assertEqual(labels[0], "GAD")
        report = build_diagnosis_report(answers)
        self.assertEqual(report["primary"], "GAD")
        self.assertIn("GAD", report["comorbid"])

    def test_mdd_keeps_primary_with_comorbid_gad(self):
        answers = {**_mdd_session_answers(), **_gad_full()}
        labels = determine_diagnosis(answers)
        self.assertEqual(labels[0], "MDD")
        self.assertIn("GAD", labels)
        report = build_diagnosis_report(answers)
        self.assertEqual(report["primary"], "MDD")
        self.assertEqual(report["comorbid"], ["GAD"])


if __name__ == "__main__":
    unittest.main()
