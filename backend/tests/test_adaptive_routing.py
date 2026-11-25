from __future__ import annotations

import unittest
from unittest.mock import patch

from karma.interviewer import (
    _apply_extract,
    _blocking_gaps,
    _catalog_snippet,
    _flow_stage,
    _maybe_complete,
    stream_voice_turn,
)
from karma.questions import BY_ID, opened_pathway_gates, required_now
from karma.routing import choose_next_question, record_routing_decision
from karma.session import Session, Turn


def answer(value, raw: str = "") -> dict:
    return {"value": value, "confidence": 0.95, "raw": raw or str(value)}


def core_answers() -> dict:
    return {
        "OPEN": answer("I have been feeling off lately"),
        "M03": answer("three weeks"),
        "F07": answer("I am falling behind at work"),
        "D18": answer("no"),
    }


class RoutingRulesTests(unittest.TestCase):
    def test_reduced_sleep_opens_discriminator_and_beats_fixed_time_stage(self):
        session = Session()
        session.answers = {
            "OPEN": answer("I am sleeping only three hours but I am not tired"),
            "D04": answer("sleeping only three hours", "sleeping only three hours"),
            "D09": answer("not tired", "sleeping only three hours but not tired"),
        }

        decision = choose_next_question(session, newly_opened=("D04", "D09"))

        self.assertEqual(decision.question_id, "B01")
        self.assertEqual(decision.reason_code, "new_pathway_discriminator")
        self.assertIn("D09", opened_pathway_gates(session.answers))
        self.assertIn("M03", decision.unresolved)

    def test_answered_inventory_item_is_not_selected_again(self):
        session = Session()
        session.answers = {
            "OPEN": answer("sleep has changed"),
            "D04": answer("sleeping less"),
            "D09": answer("not tired"),
            "B01": answer("no"),
        }

        decision = choose_next_question(session, newly_opened=("D04", "D09"))

        self.assertNotEqual(decision.question_id, "D09")
        self.assertNotEqual(decision.question_id, "B01")
        self.assertEqual(decision.question_id, "B02")

    def test_safety_overrides_stay_and_core_routing(self):
        session = Session()
        session.answers = {
            "OPEN": answer("I do not want to be here"),
            "D18": answer("yes"),
        }
        session.safety_flags = ["suicidality"]

        decision = choose_next_question(session, needs_stay=True, urgent_safety=True)

        self.assertEqual(decision.priority, "safety")
        self.assertEqual(decision.question_id, "SR01")
        self.assertEqual(_flow_stage(session, decision=decision), "SAFETY")

    def test_plain_no_is_accepted_after_approved_safety_question(self):
        session = Session()
        session.last_question_id = "D18"

        _apply_extract(
            session,
            {"updates": {"D18": {"value": "no", "confidence": 0.99}}},
            "No.",
        )

        self.assertEqual(session.answers["D18"]["value"], "no")

    def test_flag_without_extracted_gate_still_routes_to_safety_entry(self):
        session = Session()
        session.answers = core_answers()
        session.safety_flags = ["violence"]

        decision = choose_next_question(session)

        self.assertEqual(decision.question_id, "VR01")
        self.assertEqual(decision.reason_code, "safety_unresolved")
        self.assertEqual(decision.priority, "safety")
        self.assertIn("VR01", decision.candidates or (decision.question_id,))

    def test_opened_pathway_blocks_completion_until_important_item_resolved(self):
        """Legacy inventory still opens D09 after reduced sleep — routing only."""
        session = Session()
        session.turns.append(Turn(role="user", text="My sleep changed"))
        session.answers = {**core_answers(), "D04": answer("sleeping less")}

        self.assertIn("D09", required_now(session.answers))
        # Mood MVP completion is driven by next_question_id, not legacy D09.
        self.assertTrue(_blocking_gaps(session))
        self.assertFalse(_maybe_complete(session, "Thanks"))

    def test_mvp_route_complete_allows_close(self):
        from karma.mood_mvp_questions import DEPRESSION_ORDER, RULE_OUT_ORDER

        session = Session()
        session.turns.append(Turn(role="user", text="That is everything"))
        session.answers = {
            qid: answer("ABSENT") for qid in (*DEPRESSION_ORDER, "P01", *RULE_OUT_ORDER)
        }
        # Close comorbidity gates (TRI_STATE NO) so the Mood MVP route ends.
        for qid in ("G01", "K01", "T01", "L10"):
            session.answers[qid] = answer("NO")

        self.assertIsNone(session.next_question_id())
        self.assertFalse(_blocking_gaps(session))
        self.assertEqual(session.coverage_pct(), 100.0)
        self.assertTrue(_maybe_complete(session, "Thanks"))
        self.assertTrue(session.complete)

    def test_complete_core_without_open_pathway_can_close(self):
        """Spine done and M00 discriminators resolved → legacy router may close."""
        session = Session()
        session.turns.append(Turn(role="user", text="I have been stressed"))
        # OPEN opens the M00 pathway; fill its important discriminators so the
        # legacy adaptive router is truly clear to close.
        session.answers = {
            **core_answers(),
            "M02": answer("no"),
            "D01": answer("no"),
            "D02": answer("no"),
            "D03": answer("no"),
            "B01": answer("no"),
            "M01": answer("no"),
        }

        decision = choose_next_question(session)

        self.assertTrue(decision.should_close)
        self.assertEqual(decision.reason_code, "assessment_sufficient")

    def test_stay_move_is_preserved_without_inventing_a_clinical_id(self):
        session = Session()
        session.answers = {"OPEN": answer("I feel low")}

        decision = choose_next_question(session, needs_stay=True)

        self.assertIsNone(decision.question_id)
        self.assertEqual(decision.reason_code, "stay_with_presenting_problem")
        self.assertEqual(_flow_stage(session, decision=decision), "STAY")

    def test_catalog_contains_discovery_gates_and_discriminators(self):
        catalog = _catalog_snippet(Session())
        for qid in ("D04", "D09", "B01", "B02", "SR01", "VR01"):
            self.assertIn(f"- {qid}:", catalog)

    def test_routing_audit_records_reason_and_approved_text(self):
        session = Session()
        decision = choose_next_question(session)

        row = record_routing_decision(session, decision)

        self.assertEqual(row["question_id"], "OPEN")
        self.assertEqual(row["reason_code"], "core_unresolved")
        self.assertEqual(row["question_text"], BY_ID["OPEN"].text)
        self.assertEqual(session.last_question_id, "OPEN")


class FakeMoodMvpClient:
    """Mood MVP turn path: safety scan + single-question normalize only."""

    def __init__(self):
        self.stream_called = False
        self.json_calls = 0

    async def chat_json(self, messages, **kwargs):
        self.json_calls += 1
        # First call is usually safety scan; later calls are normalize.
        blob = " ".join(str(m.get("content") or "") for m in messages).lower()
        if "safety" in blob or "suicid" in blob:
            return {"triggered": False, "evidence": "", "reason": ""}
        return {
            "normalized": "low",
            "value": "low",
            "evidence": "feeling low",
            "confidence": 0.9,
        }

    async def chat_stream(self, messages, **kwargs):
        self.stream_called = True
        yield "This should not be used for approved clinical questions."


class IntegratedTurnTests(unittest.IsolatedAsyncioTestCase):
    async def test_mood_mvp_turn_normalizes_current_only_and_advances(self):
        session = Session()
        session.current_qid = "M00"
        client = FakeMoodMvpClient()
        with patch("karma.notes.refresh_and_save", return_value={}):
            with patch(
                "karma.interviewer.normalize_answer",
                return_value={
                    "normalized": "low",
                    "evidence": "feeling low",
                    "confidence": 0.9,
                },
            ):
                events = [
                    event
                    async for event in stream_voice_turn(
                        client,
                        session,
                        "I've been feeling low for a while.",
                    )
                ]

        final = events[-1]
        self.assertFalse(client.stream_called)
        self.assertEqual((session.answers.get("M00") or {}).get("value"), "low")
        # Only the current Mood MVP item is credited — no multi-ID extract.
        self.assertNotIn("D04", session.answers)
        self.assertEqual(session.current_qid, "M03")
        self.assertFalse(final.get("done"))
        self.assertIn("assistant", final)


if __name__ == "__main__":
    unittest.main()
