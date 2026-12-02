import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.chronic_duration import assess_duration, parse_timeline
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import PDD_FEATURES_ROUTE, PDD_FREQUENCY_ROUTE, get_question_spec
from karma.normalizer import normalize_answer
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from tests.test_mdd_course import mdd_session


def chronic_session(age=30, frequency="YES", timeline="Yes"):
    s = mdd_session(E04="NO")
    s.mood_route_version = PDD_FEATURES_ROUTE
    s.patient_age = age
    s.store_normalized_answer("PDD01", normalized=frequency, raw=timeline, evidence=timeline)
    return s


def duration(s, text):
    s.store_normalized_answer("PDD02", normalized=text, raw=text, evidence=text)
    return s.mood_assessment()["chronic_mood"]["duration"]


class ChronicDurationTests(unittest.TestCase):
    def test_conditional_question_and_legacy_route(self):
        s = chronic_session()
        self.assertEqual(s.next_question_id(), "PDD02")
        self.assertEqual(s.required_ids().count("PDD02"), 1)
        self.assertEqual(s.required_ids()[s.required_ids().index("PDD01") + 1], "PDD02")
        s.mood_route_version = PDD_FREQUENCY_ROUTE
        self.assertNotIn("PDD02", s.required_ids())
        for finding in ("NO", "UNSURE", None):
            s = chronic_session(frequency=finding)
            self.assertNotIn("PDD02", s.required_ids())

    def test_age_adjusted_boundaries(self):
        for age, text, status in ((30,"2 years","met"),(30,"24 months","met"),(30,"730 days","met"),
                                  (30,"23 months","below_threshold"),(30,"729 days","below_threshold"),(30,"two years and six months","met"),
                                  (17,"1 year","met"),(17,"12 months","met"),(17,"364 days","below_threshold"),
                                  (18,"1 year","below_threshold"),(None,"3 years","unresolved"),(-1,"3 years","unresolved")):
            with self.subTest(age=age, text=text):
                finding = duration(chronic_session(age), text)
                self.assertEqual(finding["status"], status)
                self.assertEqual(finding["required_years"], None if age is None or age < 0 else 1 if age < 18 else 2)

    def test_explicit_ranges_and_qualifiers(self):
        for text, expected in (("18-30 months","unresolved"),("1 to 3 years","unresolved"),
                               ("between 2 and 3 years","met"),("24 - 36 months","met"),("6-11 months","below_threshold"),
                               ("at least 2 years","met"),("less than 2 years","below_threshold"),
                               ("up to 2 years","unresolved"),("over 3 years","met")):
            with self.subTest(text=text):
                s = chronic_session()
                result = duration(s, text)
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["reported_timeline"], text)
                self.assertIsNone(s.next_question_id())

    def test_ambiguous_history_does_not_become_eligibility(self):
        for text in ("depressed for years", "several years", "about two years", "1 year and then 1 year later",
                     "3 years before, but this pattern lasted 2 weeks", "not sure", "-3 years", "3-1 years", "1/2 year", "1 and a half years",
                     "three years ago", "nearly two years", "two years or less", "not two years", "the current worsening lasted 3 years", "a recent episode lasted 3 years", "9" * 400 + " years"):
            with self.subTest(text=text):
                self.assertIsNone(parse_timeline(text))
                finding = duration(chronic_session(), text)
                self.assertEqual(finding["status"], "unresolved")
                self.assertIsNone(finding["duration_met"])

    def test_reuses_duration_only_from_supported_chronic_answer(self):
        for age, text, status in ((30,"Low most of the day on most days for three years.","met"),
                                  (17,"Irritable all day every day for 12 months.","met"),
                                  (30,"Low most of the day on most days for 1 year.","below_threshold")):
            s = chronic_session(age, timeline=text)
            self.assertNotIn("PDD02", s.required_ids())
            result = s.mood_assessment()["chronic_mood"]["duration"]
            self.assertEqual(result["source_question_id"], "PDD01")
            self.assertEqual(result["status"], status)
        s = chronic_session()
        s.answers["M03"]["value"] = 1095
        s.answers["D20"]["value"] = "YES"
        self.assertEqual(s.next_question_id(), "PDD02")

    def test_uncertainty_does_not_loop_and_changed_parent_invalidates_followup(self):
        s = chronic_session()
        duration(s, "UNSURE")
        self.assertIsNone(s.next_question_id())
        s.store_normalized_answer("PDD01", normalized="YES", raw="Yes, a different period", evidence="Yes, a different period")
        self.assertEqual(s.next_question_id(), "PDD02")
        self.assertTrue(s.mood_assessment()["chronic_mood"]["duration"]["stale_followup"])
        self.assertEqual(duration(s,"3 years")["status"], "met")
        s.store_normalized_answer("PDD01", normalized="NO", raw="No", evidence="No")
        self.assertNotIn("PDD02", s.required_ids())
        self.assertIsNone(s.mood_assessment()["chronic_mood"]["duration"]["duration_met"])

    def test_dates_preserve_bounds_and_calendar_anniversary(self):
        for text, expected in (("from 2023-01-01 to 2025-01-01","met"),
                               ("from 2023-01-01 to 2024-12-31","below_threshold"),
                               ("from 2023 to 2025","unresolved"),
                               ("from 2024-02-29 to 2026-02-28","met")):
            self.assertEqual(duration(chronic_session(), text)["status"], expected, text)
        s = chronic_session()
        duration(s, "since 2024-11-30")
        s.answers["PDD02"]["duration_reference_date"] = "2026-11-30"
        finding = s.mood_assessment()["chronic_mood"]["duration"]
        self.assertEqual(finding["status"], "met")
        restored = session_from_record(_record(s))
        self.assertEqual(restored.mood_assessment()["chronic_mood"]["duration"], finding)
        for text in ("from 2024", "since 2099-01-01", "from 2024-01-01 to 2023-01-01", "from 2024-02-30 to 2026-01-01"):
            self.assertIsNone(parse_timeline(text, "2026-11-30"))

    def test_evidence_and_threshold_reach_cds_packet_and_reload(self):
        s = chronic_session(16)
        text = "That same pattern continued for 14 months."
        finding = duration(s, text)
        restored = session_from_record(_record(s))
        for qid in ("PDD01", "PDD02"):
            self.assertEqual(restored.answers[qid], s.answers[qid])
        self.assertEqual(cds_from_session(restored)["chronic_mood"]["duration"], finding)
        packet = build_doctor_packet(restored)
        self.assertEqual(packet["chronic_mood"]["duration"], finding)
        self.assertIn(text, packet_markdown(packet))
        self.assertEqual(finding["required_years"], 1)
        self.assertNotIn("PDD", restored.mood_assessment()["diagnosis_label"])

    def test_exact_timeline_is_not_lost_after_existing_raw_limit(self):
        s = chronic_session()
        text = "That same pattern " + "continued " * 60 + "for 3 years."
        finding = duration(s, text)
        self.assertEqual(finding["status"], "met")
        restored = session_from_record(_record(s))
        self.assertEqual(restored.mood_assessment()["chronic_mood"]["duration"]["reported_timeline"], text)

    def test_duration_does_not_change_episode_counts_or_diagnosis(self):
        s = chronic_session()
        before = s.mood_assessment()
        for text in ("6 months", "3 years", "UNSURE"):
            duration(s, text)
            after = s.mood_assessment()
            self.assertEqual(after["primary"], before["primary"])
            self.assertEqual(after["criteria"]["major_depressive_episode"], before["criteria"]["major_depressive_episode"])


class ChronicDurationNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_timeline_uses_verbatim_text_without_model_conversion(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("must not call model"))
        for text in ("18 to 30 months", "since 2024-01-01", "depressed for years"):
            result = await normalize_answer(get_question_spec("PDD02"), text, client)
            self.assertEqual(result["normalized"], text)
            self.assertEqual(result["evidence"], text)
        result = await normalize_answer(get_question_spec("PDD02"), "Not sure", client)
        self.assertEqual(result["normalized"], "UNSURE")
        client.chat_json.assert_not_called()
