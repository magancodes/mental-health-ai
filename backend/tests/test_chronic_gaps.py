import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.chronic_gaps import assess_gap, gap_current
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import PDD_IMPACT_ROUTE, PDD_FEATURES_ROUTE, get_question_spec, patient_facing_text, chip_options_for
from karma.normalizer import normalize_answer
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from tests.test_chronic_features import chronic_session, answer_shared


def gap_session(age=30, frequency="YES", duration="3 years"):
    s = chronic_session(age, frequency, duration)
    s.mood_route_version = PDD_IMPACT_ROUTE
    if frequency == "YES" and duration == "3 years" and age is not None:
        for qid, values in (("D03", {"energy":"PRESENT"}), ("D04", {"sleep":"PRESENT"}),
                             ("D10", {}), ("D12", {}), ("D14", {})):
            answer_shared(s, qid, **values)
    return s


def answer_gap(s, text):
    s.store_normalized_answer("PDD03", normalized=text, raw=text, evidence=text)
    return s.mood_assessment()["chronic_mood"]["persistence"]


class ChronicGapTests(unittest.TestCase):
    def test_conditional_route_and_existing_routes_are_preserved(self):
        s = gap_session()
        self.assertEqual(s.next_question_id(), "PDD03")
        route = s.required_ids()
        self.assertEqual(route.count("PDD03"), 1)
        self.assertLess(route.index("D10"), route.index("PDD03"))
        self.assertLess(route.index("PDD03"), route.index("F07"))
        s.mood_route_version = PDD_FEATURES_ROUTE
        self.assertNotIn("PDD03", s.required_ids())
        for finding, span, age in (("NO","3 years",30),("UNSURE","3 years",30),("YES","6 months",30),("YES","UNSURE",30),("YES","3 years",None)):
            s = gap_session(age,finding,span)
            self.assertNotIn("PDD03",s.required_ids())
        s = gap_session()
        s.safety_disposition = "urgent_stop"
        self.assertIsNone(s.next_question_id())

    def test_month_boundary_qualifiers_and_ranges(self):
        for text, expected in (("No symptom-free stretch","met"),("I never had a symptom-free stretch","met"),
                               ("some symptoms always remained","met"),("0 months","met"),("1 month","met"),
                               ("2 months","met"),("Two months or less","met"),("up to 2 months","met"),
                               ("less than 2 months","met"),("2 months and 1 day","not_met"),
                               ("two months and one day","not_met"),("3 months","not_met"),
                               ("more than 2 months","not_met"),("Longer than two months","not_met"),
                               ("1-2 months","met"),("1 to 3 months","unresolved"),
                               ("at least 2 months","unresolved"),("2-3 months","unresolved")):
            with self.subTest(text=text):
                s = gap_session()
                result = answer_gap(s,text)
                self.assertEqual(result["status"],expected)
                self.assertEqual(result["reported_interval"],text)
                self.assertIs(result["persistence_met"],True if expected == "met" else False if expected == "not_met" else None)
                self.assertIsNone(s.next_question_id())

    def test_days_weeks_and_calendar_dates_do_not_guess_sixty_days(self):
        for text, expected in (("8 weeks","met"),("9 weeks","not_met"),("59 days","met"),
                               ("60 days","unresolved"),("62 days","unresolved"),("63 days","not_met"),
                               ("2025-01-01 to 2025-03-01","met"),("from 2025-01-01 to 2025-03-02","not_met"),
                               ("from 2025-07-01 to 2025-09-01","met"),("from 2025-07-01 to 2025-09-02","not_met"),
                               ("from 2025-01 to 2025-03","unresolved")):
            with self.subTest(text=text):
                self.assertEqual(answer_gap(gap_session(),text)["status"],expected)

    def test_improvement_mde_recovery_and_partial_answers_are_not_symptom_free(self):
        for text in ("I felt better for 3 months", "3 months without a full MDE", "episode-free for 3 months",
                     "2 months but low energy remained", "There was no symptom-free gap longer than 3 months",
                     "about 2 months", "UNSURE", "several weeks", "1 month and another gap of 3 months"):
            with self.subTest(text=text):
                result = answer_gap(gap_session(),text)
                self.assertEqual(result["status"],"unresolved")
                self.assertIsNone(result["persistence_met"])

    def test_e03_is_not_reused_and_pdd_does_not_change_mdd_interval_rules(self):
        s = gap_session()
        s.store_normalized_answer("E04",normalized="YES")
        s.store_normalized_answer("E01",normalized=2)
        s.store_normalized_answer("E02",normalized="YES")
        s.store_normalized_answer("E03",normalized="AT_LEAST_TWO_MONTHS",raw="3 months",evidence="3 months")
        self.assertEqual(s.next_question_id(),"PDD03")
        before = s.mood_assessment()
        result = answer_gap(s,"2 months")
        after = s.mood_assessment()
        self.assertTrue(result["persistence_met"])
        self.assertEqual(after["course_assessment"],before["course_assessment"])
        self.assertEqual(after["primary"],before["primary"])
        self.assertEqual(after["criteria"]["major_depressive_episode"],before["criteria"]["major_depressive_episode"])
        self.assertIn("shortest",get_question_spec("E03").text.lower())

    def test_reuses_only_explicit_longest_fully_symptom_free_evidence(self):
        s = gap_session()
        raw = "3 years; longest symptom-free interval was 2 months"
        s.store_normalized_answer("PDD02",normalized=raw,raw=raw,evidence=raw)
        report = s.mood_assessment()
        self.assertEqual(report["chronic_mood"]["duration"]["status"],"met")
        self.assertNotIn("PDD03",s.required_ids())
        self.assertEqual(report["chronic_mood"]["persistence"]["source_question_id"],"PDD02")
        self.assertTrue(report["chronic_mood"]["persistence"]["persistence_met"])
        self.assertNotIn("PDD03",s.answers)
        s = gap_session()
        raw = "3 years; the longest better stretch was 2 months"
        s.store_normalized_answer("PDD02",normalized=raw,raw=raw,evidence=raw)
        self.assertIn("PDD02",s.required_ids())
        self.assertIsNone(s.mood_assessment()["chronic_mood"]["persistence"]["persistence_met"])

    def test_clarification_can_refine_a_range_without_a_false_conflict(self):
        s = gap_session()
        raw = "3 years; longest symptom-free gap was between 1 and 3 months"
        s.store_normalized_answer("PDD02",normalized=raw,raw=raw,evidence=raw)
        self.assertEqual(s.next_question_id(),"PDD03")
        result = answer_gap(s,"2 months")
        self.assertFalse(result["conflicting_evidence"])
        self.assertEqual(result["status"],"met")
        self.assertEqual(len(result["evidence"]),2)

    def test_reuses_current_frequency_anchor_but_never_a_stale_duration_gap(self):
        s = gap_session()
        old = "3 years; longest symptom-free gap was 3 months"
        s.store_normalized_answer("PDD02",normalized=old,raw=old,evidence=old)
        revised = "Low most of the day on most days for 3 years, a different period"
        s.store_normalized_answer("PDD01",normalized="YES",raw=revised,evidence=revised)
        self.assertEqual(s.next_question_id(),"PDD03")
        self.assertIsNone(s.mood_assessment()["chronic_mood"]["persistence"]["persistence_met"])
        revised = "Low most of the day on most days for 3 years; longest symptom-free gap was 2 months"
        s.store_normalized_answer("PDD01",normalized="YES",raw=revised,evidence=revised)
        self.assertNotIn("PDD03",s.required_ids())
        finding = s.mood_assessment()["chronic_mood"]["persistence"]
        self.assertEqual(finding["source_question_id"],"PDD01")
        self.assertTrue(finding["persistence_met"])

    def test_conflicting_evidence_is_preserved_for_clinician_review(self):
        s = gap_session()
        raw = "3 years; longest symptom-free interval was 3 months"
        s.store_normalized_answer("PDD02",normalized=raw,raw=raw,evidence=raw)
        result = answer_gap(s,"No symptom-free stretch")
        self.assertTrue(result["conflicting_evidence"])
        self.assertEqual(result["status"],"unresolved")
        self.assertEqual(len(result["evidence"]),2)

    def test_uncertainty_does_not_loop_and_changed_chronic_evidence_invalidates_gap(self):
        s = gap_session()
        answer_gap(s,"UNSURE")
        self.assertIsNone(s.next_question_id())
        answer_gap(s,"2 months")
        self.assertTrue(gap_current(s.answers))
        answer_shared(s,"D03",energy="ABSENT")
        self.assertFalse(gap_current(s.answers))
        self.assertEqual(s.next_question_id(),"PDD03")
        result = s.mood_assessment()["chronic_mood"]["persistence"]
        self.assertTrue(result["stale_followup"])
        self.assertIsNone(result["persistence_met"])
        answer_gap(s,"2 months")
        s.store_normalized_answer("D11",normalized="ABSENT",raw="No weight change",evidence="No weight change")
        self.assertTrue(gap_current(s.answers))

    def test_reload_packet_clinician_view_and_exact_timeline_are_preserved(self):
        s = gap_session()
        quote = "from 2025-01-01 to 2025-03-02"
        finding = answer_gap(s,quote)
        restored = session_from_record(_record(s))
        self.assertEqual(restored.answers["PDD03"],s.answers["PDD03"])
        self.assertEqual(restored.mood_assessment()["chronic_mood"]["persistence"],finding)
        self.assertEqual(cds_from_session(restored)["chronic_mood"]["persistence"],finding)
        packet = build_doctor_packet(restored)
        self.assertEqual(packet["chronic_mood"]["persistence"],finding)
        self.assertIn(quote,packet_markdown(packet))
        self.assertTrue(finding["review_required"])
        self.assertEqual(finding["status"],"not_met")
        self.assertNotIn("PDD",restored.mood_assessment()["diagnosis_label"])

    def test_saved_reference_date_and_age_wording(self):
        s = gap_session(16)
        self.assertIn("irritable",patient_facing_text("PDD03",patient_age=16))
        self.assertNotIn("irritable",patient_facing_text("PDD03",patient_age=30))
        answer_gap(s,"since 2025-01-01")
        s.answers["PDD03"]["duration_reference_date"] = "2025-03-01"
        finding = s.mood_assessment()["chronic_mood"]["persistence"]
        self.assertEqual(finding["status"],"met")
        self.assertEqual(session_from_record(_record(s)).mood_assessment()["chronic_mood"]["persistence"],finding)


class GapNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_chips_and_free_text_preserve_patient_evidence_without_model_conversion(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("must not call model"))
        for label, value in chip_options_for("PDD03"):
            result = await normalize_answer(get_question_spec("PDD03"),label,client)
            self.assertEqual(result["normalized"],value)
            self.assertEqual(result["evidence"],label)
        text = "from 2025-01-01 to 2025-03-01"
        result = await normalize_answer(get_question_spec("PDD03"),text,client)
        self.assertEqual(result["normalized"],text)
        self.assertEqual(result["evidence"],text)
        client.chat_json.assert_not_called()
