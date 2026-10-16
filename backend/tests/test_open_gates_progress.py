"""Progress payload reports gates that increase the question count."""

from __future__ import annotations

import unittest

from karma.mood_mvp_questions import BIPOLAR_ORDER
from karma.notes import progress_payload
from karma.session import Session


def _payload(**answers: dict) -> dict:
    session = Session()
    session.answers = answers
    return progress_payload(session)


class OpenGatesProgressTests(unittest.TestCase):
    def test_closed_gates_add_no_questions(self):
        payload = _payload(
            **{
                "D18": {"value": "ABSENT"},
                "B01": {"value": "NO"},
            }
        )
        self.assertEqual(payload["open_gates"], [])
        self.assertEqual(payload["route_count"], len(payload["route_ids"]))
        self.assertNotIn("SR02", payload["route_ids"])
        self.assertNotIn("B02", payload["route_ids"])

    def test_safety_gate_increases_route(self):
        closed = _payload(**{"D18": {"value": "ABSENT"}})
        opened = _payload(**{"D18": {"value": "PRESENT"}})
        safety = next(g for g in opened["open_gates"] if g["id"] == "safety")
        self.assertGreaterEqual(safety["questions_added"], 9)
        self.assertIn("SR02", safety["question_ids"])
        self.assertNotIn("SR05", safety["question_ids"])
        self.assertEqual(
            opened["route_count"],
            closed["route_count"] + safety["questions_added"],
        )

    def test_safety_followup_adds_plan_questions(self):
        opened = _payload(**{"D18": {"value": "PRESENT"}})
        closer = _payload(
            **{
                "D18": {"value": "PRESENT"},
                "SR03": {"value": "PRESENT"},
            }
        )
        safety = next(g for g in closer["open_gates"] if g["id"] == "safety")
        self.assertIn("SR05", safety["question_ids"])
        self.assertIn("SR06", safety["question_ids"])
        self.assertEqual(
            closer["route_count"],
            opened["route_count"] + 2,
        )

    def test_bipolar_gate_adds_high_energy_block(self):
        closed = _payload(**{"B01": {"value": "NO"}})
        opened = _payload(**{"B01": {"value": "YES"}})
        self.assertEqual([g["id"] for g in opened["open_gates"]], ["bipolar"])
        bipolar = opened["open_gates"][0]
        self.assertEqual(bipolar["questions_added"], len(BIPOLAR_ORDER))
        self.assertIn("B02", bipolar["question_ids"])
        self.assertEqual(opened["route_count"], closed["route_count"] + len(BIPOLAR_ORDER))
        self.assertTrue(bipolar["why"])


if __name__ == "__main__":
    unittest.main()
