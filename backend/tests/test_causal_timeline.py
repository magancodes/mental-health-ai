"""The current pathway asks one onset question and only applicable follow-ups."""
import unittest

from karma.mood_mvp_questions import (
    CAUSAL_TIMELINE_ROUTE, EPISODE_REVIEW_ROUTE, chip_normalized_value,
    chip_options_for, get_question_spec,
)
from tests.test_episode_causality_psychosis import assessed_session


def current_session(**answers):
    session = assessed_session(**answers)
    session.mood_route_version = CAUSAL_TIMELINE_ROUTE
    return session


class CausalTimelineTests(unittest.TestCase):
    def test_exactly_one_medication_onset_question_per_period(self):
        session = current_session(MED01_ACT="YES", MED01_DEP="UNSURE")
        route = session.required_ids()
        for suffix in ("ACT", "DEP"):
            self.assertEqual(route.count(f"MED07_{suffix}"), 1)
            self.assertNotIn(f"MED02_{suffix}", route)
            for base in ("MED05", "MED03", "MED04"):
                self.assertIn(f"{base}_{suffix}", route)

    def test_onset_answer_alone_supplies_before_or_after_evidence(self):
        for value, field in (("BEFORE", "independence_evidence"), ("AFTER", "temporal_association_evidence")):
            with self.subTest(value=value):
                session = current_session(MED01_ACT="YES", MED07_ACT=value)
                view = session.mood_assessment()["episode_exclusions"]["assessed_activation"]["details"]["medication"]
                self.assertTrue(view[field])
                self.assertNotIn("MED02", view["follow_up_findings"])
                self.assertFalse(any("MED02" in item for item in view["missing_information"]))
                self.assertNotIn("MED02_ACT", session.answers)

    def test_unsure_onset_is_not_inferred_from_other_answers(self):
        session = current_session(MED01_ACT="YES", MED07_ACT="UNSURE", MED04_ACT="YES")
        view = session.mood_assessment()["episode_exclusions"]["assessed_activation"]["details"]["medication"]
        self.assertEqual(view["follow_up_findings"]["MED07"], "UNSURE")
        self.assertTrue(any("MED07" in item for item in view["missing_information"]))
        self.assertEqual(view["state"], "unresolved")

    def test_older_records_keep_their_pinned_route_and_missing_fields(self):
        session = assessed_session(MED01_ACT="YES")
        self.assertEqual(session.mood_route_version, EPISODE_REVIEW_ROUTE)
        self.assertIn("MED02_ACT", session.required_ids())
        medical = session.mood_assessment()["episode_exclusions"]["assessed_activation"]["details"]["medical"]
        self.assertNotIn("MEDC10", medical["follow_up_findings"])

    def test_retained_conflicting_legacy_onset_is_visible(self):
        session = current_session(MED01_ACT="YES", MED02_ACT="YES", MED07_ACT="BEFORE")
        view = session.mood_assessment()["episode_exclusions"]["assessed_activation"]["details"]["medication"]
        self.assertTrue(any("MED02 and MED07" in item for item in view["contradictory_evidence"]))
        self.assertEqual(session.answers["MED02_ACT"]["value"], "YES")

    def test_no_cessation_skips_post_effect_followup_without_missing_requirement(self):
        session = current_session(SUB01_ACT="YES", SUB04_ACT="NOT_STOPPED", MED01_DEP="YES", MED03_DEP="NOT_STOPPED")
        route = session.required_ids()
        for qid in ("SUB06_ACT", "MED06_DEP"):
            self.assertNotIn(qid, route)
        views = session.mood_assessment()["episode_exclusions"]
        for scope, source, qid in (("assessed_activation", "substance", "SUB06"), ("assessed_depression", "medication", "MED06")):
            view = views[scope]["details"][source]
            self.assertIn(qid, view["not_applicable_question_ids"])
            self.assertNotIn(qid, view["follow_up_findings"])
            self.assertFalse(any(qid in item for item in view["missing_information"]))

    def test_medical_treatment_and_recovery_gates_are_separate(self):
        for treated in ("YES", "NO", "UNSURE"):
            for recovered in ("YES", "NO", "UNSURE"):
                with self.subTest(treated=treated, recovered=recovered):
                    session = current_session(MEDC01_DEP="YES", MEDC10_DEP=treated, MEDC11_DEP=recovered)
                    route = session.required_ids()
                    self.assertEqual("MEDC04_DEP" in route, treated == "YES")
                    self.assertEqual("MEDC08_DEP" in route, recovered == "YES")
                    if treated == "YES":
                        self.assertLess(route.index("MEDC10_DEP"), route.index("MEDC04_DEP"))
                    if recovered == "YES":
                        self.assertLess(route.index("MEDC11_DEP"), route.index("MEDC08_DEP"))
                    view = session.mood_assessment()["episode_exclusions"]["assessed_depression"]["details"]["medical"]
                    for qid, gate in (("MEDC04", treated), ("MEDC08", recovered)):
                        self.assertEqual(qid in view["not_applicable_question_ids"], gate == "NO")
                        self.assertEqual(qid in view["follow_up_findings"], gate == "YES")
                    if treated == "UNSURE":
                        self.assertTrue(any("MEDC10" in item for item in view["missing_information"]))
                    if recovered == "UNSURE":
                        self.assertTrue(any("MEDC11" in item for item in view["missing_information"]))

    def test_unknown_cessation_does_not_assume_post_cessation_persistence(self):
        session = current_session(SUB01_ACT="YES", SUB04_ACT="UNSURE", MED01_DEP="YES", MED03_DEP="UNSURE")
        self.assertNotIn("SUB06_ACT", session.required_ids())
        self.assertNotIn("MED06_DEP", session.required_ids())
        for scope, source, gate in (("assessed_activation", "substance", "SUB04"), ("assessed_depression", "medication", "MED03")):
            view = session.mood_assessment()["episode_exclusions"][scope]["details"][source]
            self.assertEqual(view["not_applicable_question_ids"], [])
            self.assertTrue(any(gate in item for item in view["missing_information"]))

    def test_applicability_does_not_transfer_between_periods(self):
        session = current_session(MEDC01_ACT="YES", MEDC01_DEP="YES", MEDC10_ACT="NO", MEDC11_ACT="NO", MEDC10_DEP="YES", MEDC11_DEP="YES")
        route = session.required_ids()
        self.assertNotIn("MEDC04_ACT", route)
        self.assertNotIn("MEDC08_ACT", route)
        self.assertIn("MEDC04_DEP", route)
        self.assertIn("MEDC08_DEP", route)

    def test_retained_inapplicable_recovery_evidence_is_flagged_not_counted(self):
        session = current_session(MEDC01_DEP="YES", MEDC10_DEP="NO", MEDC11_DEP="NO", MEDC04_DEP="YES", MEDC08_DEP="YES")
        view = session.mood_assessment()["episode_exclusions"]["assessed_depression"]["details"]["medical"]
        self.assertEqual(len(view["contradictory_evidence"]), 2)
        self.assertFalse(any("recovery" in item for item in view["independence_evidence"]))
        self.assertEqual(session.answers["MEDC08_DEP"]["value"], "YES")

    def test_illness_and_medication_buttons_match_stored_direction(self):
        for suffix in ("ACT", "DEP"):
            illness = f"MEDC07_{suffix}"
            medication = f"MED07_{suffix}"
            self.assertEqual(chip_normalized_value(illness, "Mood symptoms started first"), "BEFORE")
            self.assertEqual(chip_normalized_value(illness, "The medical illness started first"), "AFTER")
            self.assertEqual(chip_normalized_value(medication, "Mood symptoms started before the medication change"), "BEFORE")
            self.assertFalse(any("using it" in label for qid in (illness, medication) for label, _ in chip_options_for(qid)))
            for base in ("MEDC02", "MEDC03"):
                self.assertNotIn("recently", get_question_spec(f"{base}_{suffix}").text.lower())
