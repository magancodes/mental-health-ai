from copy import deepcopy
import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.causality import evidence_hash
from karma.clinical import cds_from_session
from karma.depressive_details import collect_details
from karma.mixed_features import derive_mixed_features
from karma.mood_mvp_questions import get_question_spec
from karma.normalizer import normalize_answer, parse_normalize_payload
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet
from tests.test_mdd_course import mdd_session
from tests.test_mixed_features_integration import mixed_answers, mixed_session
from tests.test_anxious_distress import answer_anxiety
from tests.test_episode_causality_psychosis import psychosis_review


def row(report, identifier):
    return next(item for item in report["specifiers"]["assessments"] if item["id"] == identifier)


class MddSpecifierProjectionTests(unittest.TestCase):
    def test_common_contract_and_supported_episode_specific_features(self):
        s = mdd_session(E04="NO", A01_DEP="PRESENT", A02_DEP="PRESENT")
        mixed_answers(s, ("B05", "B06", "B08"), pattern="NO")
        r = s.mood_assessment()
        self.assertEqual({item["id"] for item in r["specifiers"]["supported"]}, {"anxious_distress", "mixed_features"})
        for item in r["specifiers"]["assessments"]:
            self.assertTrue({"id", "label", "status", "criteria_status", "episode_scope", "temporal_status", "evidence", "evidence_question_ids", "missing_information", "missing_question_ids", "requires_clinician_validation"} <= item.keys())
            self.assertEqual(item["episode_scope"], "assessed_depression")
            self.assertEqual(item["temporal_status"], "current")
        self.assertIn("A05_DEP", row(r, "anxious_distress")["evidence_question_ids"])
        self.assertIn("MX02_DEP", row(r, "mixed_features")["evidence_question_ids"])

    def test_historical_timing_is_preserved_and_unknown_timing_stays_unresolved(self):
        s = mdd_session(D21="PAST", E04="NO", A01_DEP="PRESENT", A02_DEP="PRESENT")
        self.assertEqual(row(s.mood_assessment(), "anxious_distress")["temporal_status"], "historical")
        s.store_normalized_answer("D21", normalized="UNSURE")
        r = s.mood_assessment()
        self.assertEqual(row(r, "anxious_distress")["status"], "insufficient_evidence")
        self.assertFalse(any(item["id"] == "anxious_distress" for item in r["specifiers"]["supported"]))

    def test_held_mdd_does_not_expose_supported_mdd_specifiers(self):
        s = mdd_session(E04="NO", A01_DEP="PRESENT", A02_DEP="PRESENT", P01="PRESENT", P02="YES", P03="NO", P06="PRESENT")
        psychosis_review(s, "BETTER_EXPLANATION")
        r = s.mood_assessment()
        self.assertEqual(r["primary"], "Psychosis review")
        self.assertEqual(r["anxious_distress"]["status"], "supported")
        self.assertEqual(row(r, "anxious_distress")["status"], "requires_clinician_review")
        self.assertFalse(r["specifiers"]["supported"])

    def test_activation_episode_evidence_is_not_labeled_as_mdd_depression(self):
        s = mixed_session(D21="PAST", B23="CURRENT")
        answer_anxiety(s, ["PRESENT"] * 5, "ACT")
        r = s.mood_assessment()
        self.assertFalse(r["specifiers"]["applicable"])
        self.assertFalse(r["specifiers"]["supported"])
        self.assertEqual(row(r, "anxious_distress")["episode_scope"], "assessed_activation")
        self.assertEqual(row(r, "anxious_distress")["status"], "not_applicable")

    def test_general_concentration_and_restlessness_do_not_answer_anxiety_items(self):
        s = mdd_session(D12="PRESENT", D17="PRESENT", E04="NO")
        for qid in ("A03_DEP", "A05_DEP"):
            s.answers.pop(qid)
        r = s.mood_assessment()
        self.assertEqual(r["anxious_distress"]["confirmed_count"], 0)
        self.assertTrue({"A03_DEP", "A05_DEP"} <= set(row(r, "anxious_distress")["missing_question_ids"]))

    def test_saved_report_cds_and_packet_share_consolidation_without_losing_legacy_fields(self):
        s = mdd_session(E04="NO", A01_DEP="PRESENT", A02_DEP="PRESENT")
        expected = s.mood_assessment()["specifiers"]
        restored = session_from_record(_record(s))
        self.assertEqual(restored.mood_assessment()["specifiers"], expected)
        self.assertEqual(cds_from_session(restored)["specifiers"], expected)
        self.assertEqual(build_doctor_packet(restored)["specifiers"], expected)
        self.assertEqual(restored.mood_assessment()["anxious_distress"]["status"], "supported")

    def test_unconfirmed_context_and_psychosis_stay_out_of_supported_list(self):
        s = mdd_session(E04="NO", SEA01="YES", SEA02="YES", SEA03="YES", P01="PRESENT", P02="YES", P03="NO", P06="PRESENT")
        r = s.mood_assessment()
        self.assertEqual(row(r, "seasonal_pattern")["status"], "insufficient_evidence")
        self.assertEqual(row(r, "psychotic_features")["status"], "requires_clinician_review")
        self.assertFalse({"seasonal_pattern", "psychotic_features"} & {item["id"] for item in r["specifiers"]["supported"]})

    def test_clinician_timing_corrections_remain_explicit_in_consolidated_evidence(self):
        s = mdd_session(E04="NO", P01="PRESENT", P02="YES", P03="NO", P06="ABSENT")
        original = deepcopy(s.answers)
        psychosis_review(s, timing={"P06": "PRESENT"})
        finding = row(s.mood_assessment(), "psychotic_features")
        self.assertEqual(finding["status"], "supported")
        self.assertTrue(any(item["source"] == "clinician" and item["findings"].get("timing_findings", {}).get("P06") == "PRESENT" for item in finding["evidence"]))
        self.assertEqual(s.answers, original)


class EnergyDirectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_normal_and_high_energy_both_keep_low_energy_absent(self):
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=AssertionError("local button"))
        counts = []
        for reply, expected in (("About normal", "UNCHANGED"), ("Unusually high", "INCREASED")):
            result = await normalize_answer(get_question_spec("D03"), reply, client)
            self.assertEqual(result["normalized"], "ABSENT")
            self.assertEqual(result["details"]["energy_direction"]["value"], expected)
            s = mdd_session(E04="NO")
            s.store_normalized_answer("D03", normalized=result["normalized"], details=result["details"], raw=reply)
            counts.append(s.mood_assessment()["criteria"]["major_depressive_episode"]["domain_count"])
        self.assertEqual(counts[0], counts[1])
        client.chat_json.assert_not_called()

    async def test_free_text_retains_quoted_high_energy_and_only_opens_clarification(self):
        client = MagicMock()
        client.chat_json = AsyncMock(return_value={"normalized": "ABSENT", "evidence": "much more energy", "details": {
            "energy_direction": {"value": "INCREASED", "evidence": "much more energy"}}})
        text = "During that same period I had much more energy"
        result = await normalize_answer(get_question_spec("D03"), text, client)
        s = mdd_session(E04="NO")
        s.store_normalized_answer("D03", normalized=result["normalized"], details=result["details"], raw=text)
        s.store_normalized_answer("MX01_DEP", normalized="NO")
        mixed = derive_mixed_features(s.answers, "assessed_depression")
        self.assertTrue(mixed["branch_open"])
        self.assertEqual(mixed["confirmed_count"], 0)
        self.assertNotEqual(mixed["status"], "supported")
        self.assertEqual(s.mood_assessment()["primary"], "Complete bipolar assessment")
        self.assertEqual(s.next_question_id(), "MX02_DEP")
        s.store_normalized_answer("MX02_DEP", normalized="NO")
        self.assertEqual(s.mood_assessment()["primary"], "MDD")
        self.assertIn("MX_B05_DEP", s.required_ids())

    def test_unknown_or_conflicting_direction_does_not_establish_high_energy(self):
        s = mdd_session(E04="NO")
        s.store_normalized_answer("D03", normalized="ABSENT", raw="My energy was different")
        self.assertIsNone(collect_details(s.answers)["D03"]["findings"]["energy_direction"]["value"])
        s.store_normalized_answer("D03", normalized="PRESENT", raw="Unusually high", details={"energy_direction": {"value": "INCREASED", "evidence": "Unusually high"}})
        self.assertTrue(collect_details(s.answers)["D03"]["findings"]["energy_direction"]["conflict"])
        self.assertFalse(derive_mixed_features(s.answers, "assessed_depression")["branch_open"])

    def test_contradictory_model_flags_cannot_add_a_confirmed_low_energy_symptom(self):
        result = parse_normalize_payload(get_question_spec("D03"), {"normalized": "PRESENT", "evidence": "high energy", "details": {
            "energy_direction": {"value": "INCREASED", "evidence": "high energy"}}}, "I had high energy")
        self.assertEqual(result["normalized"], "UNCERTAIN")
        self.assertEqual(result["details"]["energy_direction"]["value"], "INCREASED")

    def test_legacy_exact_button_projection_does_not_rewrite_hashed_answers(self):
        s = mdd_session(E04="NO")
        s.answers["D03"] = {"value": "ABSENT", "raw": "Unusually high", "feature": "low_energy"}
        before = deepcopy(s.answers)
        snapshot = evidence_hash(s.answers)
        self.assertEqual(collect_details(s.answers)["D03"]["findings"]["energy_direction"]["value"], "INCREASED")
        self.assertTrue(derive_mixed_features(s.answers, "assessed_depression")["branch_open"])
        self.assertEqual(s.answers, before)
        self.assertEqual(evidence_hash(s.answers), snapshot)
