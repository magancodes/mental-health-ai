import unittest

from karma.clinical import cds_from_session
from karma.notes import _patient_provisional, _record, session_from_record
from karma.packet import build_doctor_packet
from tests.test_mdd_course import mdd_session
from tests.test_mixed_features_integration import mixed_answers
from tests.test_episode_causality_psychosis import psychosis_review


class HistoricalMddTests(unittest.TestCase):
    def test_past_only_episode_is_historical_without_dates_or_remission(self):
        s = mdd_session(D21="PAST", E04="NO")
        r = s.mood_assessment()
        self.assertEqual(r["primary"], "MDD")
        self.assertEqual(r["episode_classification"], {
            "type": "depressed", "temporal_status": "historical",
            "reason": "qualifying_historical_depression", "evidence_question_ids": ["D21"],
        })
        self.assertTrue(r["criteria"]["major_depressive_episode"]["symptom_met"])
        self.assertFalse({"D22", "B30", "REM01"} & set(s.required_ids()))
        self.assertNotIn("remission", r["episode_classification"])
        self.assertNotIn("most recent", r["diagnosis_label"])
        self.assertNotIn("current episode", r["diagnosis_label"])

    def test_historical_episode_opens_scoped_specifiers(self):
        s = mdd_session(D21="PAST", E04="NO")
        for qid in ("MX01_DEP", "A01_DEP", "A02_DEP", "A03_DEP", "A04_DEP", "A05_DEP"):
            s.answers.pop(qid, None)
        self.assertEqual(s.next_question_id(), "MX01_DEP")
        s.store_normalized_answer("MX01_DEP", normalized="NO")
        self.assertEqual(s.next_question_id(), "A01_DEP")
        self.assertEqual(s.mood_assessment()["anxious_distress"]["temporal_status"], "historical")

    def test_supported_specifiers_remain_historical_in_both_views(self):
        s = mdd_session(D21="PAST", E04="NO", A01_DEP="PRESENT", A02_DEP="PRESENT")
        mixed_answers(s, ("B05", "B06", "B08"), pattern="NO")
        r = s.mood_assessment()
        self.assertEqual(r["primary"], "MDD")
        self.assertEqual(r["mixed_features"]["status"], "supported")
        self.assertEqual(r["anxious_distress"]["status"], "supported")
        self.assertIn("historical", cds_from_session(s)["current_state"])
        patient = _patient_provisional(s)["impression_sentence"]
        self.assertIn("past", patient)
        self.assertIn("anxiety during that past period", patient)
        self.assertNotIn("current episode", patient)

    def test_unknown_timing_stays_unresolved_and_requests_d21_review(self):
        for value in ("UNSURE", None):
            s = mdd_session(D21=value, E04="NO")
            r = s.mood_assessment()
            self.assertEqual(r["episode_classification"]["temporal_status"], "unresolved")
            self.assertTrue(any("D21" in text for text in r["missing_information"]))
            self.assertNotIn("historical", r["diagnosis_label"])
            self.assertNotIn("D22", s.required_ids())

    def test_current_classification_is_preserved(self):
        r = mdd_session(D21="CURRENT", E04="NO").mood_assessment()
        self.assertEqual(r["episode_classification"]["temporal_status"], "current")
        self.assertNotIn("historical", r["diagnosis_label"])

    def test_psychotic_features_do_not_erase_historical_wording(self):
        s = mdd_session(D21="PAST", E04="NO", P01="PRESENT", P02="YES", P03="NO", P06="PRESENT")
        psychosis_review(s)
        r = s.mood_assessment()
        self.assertEqual(r["psychotic_features"]["status"], "supported")
        self.assertIn("historical", r["diagnosis_label"])
        self.assertIn("past", _patient_provisional(s)["impression_sentence"])

    def test_saved_reports_preserve_historical_episode(self):
        s = mdd_session(D21="PAST", E04="NO")
        restored = session_from_record(_record(s))
        expected = s.mood_assessment()["episode_classification"]
        self.assertEqual(restored.mood_assessment()["episode_classification"], expected)
        self.assertEqual(cds_from_session(restored)["episode_classification"], expected)
        self.assertEqual(build_doctor_packet(restored)["episode_classification"], expected)
