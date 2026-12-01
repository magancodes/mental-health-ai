"""Focused specifier gates; the complete suite runs once after all extensions.

    backend/.venv/bin/python backend/check_specifiers.py mixed_features
    backend/.venv/bin/python backend/check_specifiers.py --full

The full suite includes every published HTTP interview replay. Focused gates
keep the shared diagnostic/configuration safeguards and the affected evaluator,
normalization, persistence and HTTP checks, without the historical replay sweep.
"""
import argparse
from pathlib import Path
import sys
import unittest


SHARED = (
    "tests.test_specifier_screen_normalization.SpecifierScreenNormalizationTests",
    "tests.test_diagnostic_boundary.DiagnosticBoundaryTests",
    "tests.test_specifier_controls.SpecifierControlTests",
    "tests.test_mood_episode_fixes.MoodEpisodeFixesTests.test_all_16_core_states_distinguish_negative_uncertain_and_unasked",
    "tests.test_mood_episode_fixes.MoodEpisodeFixesTests.test_lifetime_mania_and_historical_period_are_not_erased_by_negative_core",
    "tests.test_mood_episode_fixes.MoodEpisodeFixesTests.test_current_full_mania_precedes_current_full_depression",
    "tests.test_episode_causality_psychosis.EpisodeCausalityTests.test_missing_or_positive_screen_in_either_period_holds_conclusion",
    "tests.test_episode_causality_psychosis.CompetingPsychosisTests.test_outside_mood_psychosis_requires_review_even_with_complete_timing",
    "tests.test_episode_causality_psychosis.CompetingPsychosisTests.test_psychosis_in_depression_is_separate_from_activation",
)

FOCUSED = {
    "anxious_distress": ("tests.test_anxious_distress_pdd", "tests.test_anxious_distress.AnxiousDistressRulesTests"),
    "mixed_features": ("tests.test_mixed_features_pdd", "tests.test_mixed_features_integration.MixedFeaturesRulesTests"),
    "psychotic_features": ("tests.test_psychotic_features_extensions", "tests.test_mdd_psychosis", "tests.test_episode_causality_psychosis.CompetingPsychosisTests"),
    "rapid_cycling": ("tests.test_rapid_cycling", "tests.test_mdd_course.MddCourseTests.test_rapid_cycling_history_is_not_added_to_the_mdd_route"),
    "melancholic_features": ("tests.test_melancholic_features",),
    "atypical_features": ("tests.test_atypical_features", "tests.test_anxious_distress_pdd.PddAnxiousDistressTests", "tests.test_mixed_features_pdd.PddMixedFeaturesTests"),
    "catatonia": ("tests.test_catatonia", "tests.test_atypical_features.AtypicalTests"),
    "seasonal_pattern": ("tests.test_seasonal_pattern_extensions", "tests.test_mdd_context_specifiers"),
    "peripartum_onset": ("tests.test_peripartum_extensions", "tests.test_mdd_context_specifiers"),
    "remission": ("tests.test_remission_extensions", "tests.test_mood_episode_fixes.RemissionApiTests",
        "tests.test_seasonal_pattern_extensions.SeasonalExtensionTests.test_longitudinal_pattern_is_retained_during_bipolar_remission",
        "tests.test_peripartum_extensions.PeripartumExtensionTests.test_historical_onset_can_describe_the_most_recent_episode_during_remission"),
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("specifier", choices=FOCUSED, nargs="?")
    parser.add_argument("--full", action="store_true", help="Run every backend test and all published HTTP replays")
    args = parser.parse_args(argv)
    if args.full == bool(args.specifier):
        parser.error("Choose one specifier, or --full")
    loader = unittest.defaultTestLoader
    if args.full:
        suite = loader.discover(str(Path(__file__).parent / "tests"))
    else:
        suite = loader.loadTestsFromNames((*SHARED, *FOCUSED[args.specifier]))
    print(f"{'Complete suite' if args.full else args.specifier + ' focused gate'}: {suite.countTestCases()} tests", flush=True)
    return 0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
