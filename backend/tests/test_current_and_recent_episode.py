import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.clinical import cds_from_session
from karma.episode_timing import canonical_end_date
from karma.interviewer import _normalize_current_only
from karma.mood_mvp_questions import EPISODE_TIMING_ROUTE, EPISODE_REVIEW_ROUTE, get_question_spec
from karma.normalizer import normalize_answer
from karma.notes import _patient_provisional, _record, progress_payload, session_from_record
from karma.packet import build_doctor_packet
from tests.test_episode_causality_psychosis import assessed_session


def timing_session(**values):
    session = assessed_session(**values)
    session.mood_route_version = EPISODE_TIMING_ROUTE
    return session


class CurrentAndRecentEpisodeTests(unittest.TestCase):
    def test_current_depression_and_current_hypomania_are_described_specifically(self):
        for dep, act, expected in (("CURRENT", "PAST", "depressed"), ("PAST", "CURRENT", "hypomanic")):
            with self.subTest(expected=expected):
                session = timing_session(D21=dep, B23=act)
                report = session.finalize_diagnosis()
                self.assertEqual(report["primary"], "Bipolar II")
                self.assertEqual(report["diagnosis_label"], f"Bipolar II disorder, current episode {expected}")
                self.assertEqual(report["episode_classification"]["temporal_status"], "current")
                self.assertIn(f"current episode {expected}", cds_from_session(session)["current_state"])
                self.assertIn(f"current episode {expected}", _patient_provisional(session)["impression_sentence"])
                self.assertNotIn("D22", session.required_ids())
                self.assertNotIn("B30", session.required_ids())

    def test_end_dates_follow_exclusions_when_both_qualifying_periods_ended(self):
        session = timing_session(D21="PAST", B23="PAST")
        route = session.required_ids()
        self.assertEqual(route[-2:], ["D22", "B30"])
        self.assertLess(route.index("MEDC01_DEP"), route.index("D22"))
        self.assertEqual(session.next_question_id(), "D22")
        session.answers["B29"]["value"] = "NO"
        self.assertNotIn("D22", session.required_ids())

    def test_ended_periods_with_clear_chronology_select_most_recent(self):
        for dep, act, expected in (
            ("2026-03", "2026-09", "hypomanic"),
            ("2026-09", "2026-03", "depressed"),
            ("2026-03-03", "2026-03-10", "hypomanic"),
            ("2025", "2026-01", "hypomanic"),
        ):
            with self.subTest(dep=dep, act=act):
                session = timing_session(D21="PAST", B23="PAST", D22=dep, B30=act)
                report = session.mood_assessment()
                self.assertEqual(report["diagnosis_label"], f"Bipolar II disorder, most recent episode {expected}")
                self.assertEqual(report["episode_classification"]["temporal_status"], "most_recent")

    def test_overlap_unknown_and_equal_end_dates_preserve_lifetime_diagnosis(self):
        for dep, act in (("2026-03", "2026-03-10"), ("2026", "2026-09"),
                         ("2026-03-03", "2026-03-03"), ("UNSURE", "2026-09"),
                         (None, "2026-09"), ("Invalid date", "2026-09")):
            with self.subTest(dep=dep, act=act):
                session = timing_session(D21="PAST", B23="PAST", D22=dep, B30=act)
                report = session.mood_assessment()
                self.assertEqual(report["primary"], "Bipolar II")
                self.assertEqual(report["episode_classification"]["temporal_status"], "unresolved")
                self.assertEqual(report["diagnosis_label"], "Bipolar II disorder")
                self.assertTrue(any("Most recent episode unresolved" in item for item in report["missing_information"]))

    def test_uncertain_or_simultaneous_current_timing_is_not_resolved_by_priority(self):
        for dep, act in (("CURRENT", "CURRENT"), ("CURRENT", "UNSURE"), ("UNSURE", "PAST")):
            session = timing_session(D21=dep, B23=act)
            result = session.mood_assessment()
            self.assertEqual(result["episode_classification"]["temporal_status"], "unresolved")
            self.assertNotIn("D22", session.required_ids())

    def test_causal_hold_keeps_the_lifetime_diagnosis_unestablished(self):
        session = timing_session(MED01_DEP="YES")
        self.assertEqual(session.mood_assessment()["primary"], "Causality hold")
        self.assertNotIn("Bipolar II", _patient_provisional(session)["impression_sentence"])

    def test_existing_intakes_keep_their_original_route(self):
        session = timing_session(D21="PAST", B23="PAST")
        session.mood_route_version = EPISODE_REVIEW_ROUTE
        restored = session_from_record(_record(session))
        self.assertNotIn("D22", restored.required_ids())
        self.assertIsNone(restored.mood_assessment()["episode_classification"])


class EpisodeEndDateNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_relative_buttons_resolve_to_month_bounds_against_a_fixed_date(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Buttons normalize locally"))
        values = {}
        for qid, reply in (("D22", "About 8 months ago"), ("B30", "About 2 months ago")):
            spec = get_question_spec(qid)
            spec = spec.model_copy(update={"metadata": {**spec.metadata, "end_date_reference": "2026-11-29"}})
            values[qid] = (await normalize_answer(spec, reply, client))["normalized"]
        self.assertEqual(values["D22"], "2026-03-01/2026-03-31")
        self.assertEqual(values["B30"], "2026-09-01/2026-09-30")
        session = timing_session(D21="PAST", B23="PAST", **values)
        self.assertIn("most recent episode hypomanic", session.mood_assessment()["diagnosis_label"])
        client.chat_json.assert_not_called()

    async def test_absolute_dates_unknown_and_reload_through_normal_entrypoint(self):
        session = timing_session(D21="PAST", B23="PAST")
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("Known dates normalize locally"))
        for qid, answer in (("D22", "2025-03"), ("B30", "2025-09")):
            self.assertEqual(session.next_question_id(), qid)
            session.current_qid = qid
            await _normalize_current_only(client, session, answer)
            session = session_from_record(_record(session))
        self.assertEqual(session.next_question_id(), None)
        self.assertEqual(progress_payload(session)["coverage_pct"], 100)
        self.assertEqual(build_doctor_packet(session)["episode_classification"]["type"], "hypomanic")
        self.assertEqual(session.answers["D22"]["raw"], "2025-03")
        client.chat_json.assert_not_called()

    async def test_approximate_typed_month_preserves_bounds_and_failed_extraction_stays_unknown(self):
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={
            "normalized": "2025-03-01/2025-03-31", "evidence": "Around March 2025",
        })
        result = await normalize_answer(get_question_spec("D22"), "Around March 2025", client)
        self.assertEqual(result["normalized"], "2025-03-01/2025-03-31")
        client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
        result = await normalize_answer(get_question_spec("D22"), "I can't place when it ended", client)
        self.assertEqual(result["normalized"], "UNSURE")
        from datetime import date
        for invalid in ("2026-02-30", "2030-01", "March", "2025-03-20/2025-03-01"):
            self.assertEqual(canonical_end_date(invalid, date(2026, 11, 29)), "UNSURE")
