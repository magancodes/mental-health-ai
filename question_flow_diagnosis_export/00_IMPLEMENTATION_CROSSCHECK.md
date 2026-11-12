# Implementation cross-check report

This report was produced by importing and executing the Python modules under `backend/karma/`, plus pytest. Markdown docs were not treated as source of truth.

## Pytest
- ok: **True**
- summary: `51 passed in 0.09s`

## What the live interviewer actually uses

- **start:** interviewer.start_session → current_qid=M00
- **each_turn:** normalize current_qid only → Session.store_normalized_answer → update_clinical_state → Session.next_question_id → next_mvp_question → fixed bank ask
- **complete:** interviewer._maybe_complete → Session.finalize_diagnosis → doctor packet
- **not_used_for_mvp_turns:**
  - `routing.choose_next_question`
  - `questions.GATES / PATHWAY_IMPORTANT as live ask selector`
  - `questions.next_question`

## Gate predicates (executed)

```json
{
  "opens_safety_block": {
    "PRESENT": true,
    "ABSENT": false,
    "UNCERTAIN": true,
    "None": false
  },
  "opens_bipolar_block": {
    "YES": true,
    "NO": false,
    "UNSURE": true,
    "None": false
  }
}
```

## Route lengths (executed mvp_route)

- **baseline_no_gates:** n=20
- **after_D18_PRESENT:** n=29
- **after_D18_ABSENT:** n=20
- **after_D18_UNCERTAIN:** n=29
- **after_B01_YES:** n=35
- **after_B01_NO:** n=20
- **after_B01_UNSURE:** n=35
- **safety_only_interrupt:** n=9
- **safety_with_plan_SR03_PRESENT:** n=11
- **safety_with_intent_only:** n=10
- **full_gates_D18_PRESENT_SR03_PRESENT_B01_YES:** n=46

## Diagnosis fixtures (executed determine_diagnosis)

All passed: **True**

- [PASS] empty: expected `Incomplete assessment`, got `['Incomplete assessment']`, statuses={'mde': 'unknown_incomplete', 'mania': 'unknown_incomplete', 'hypomania': 'unknown_incomplete', 'exclusions': 'unknown'}
- [PASS] MDD: expected `MDD`, got `['MDD']`, statuses={'mde': 'met', 'mania': 'not_met', 'hypomania': 'not_met', 'exclusions': 'cleared'}
- [PASS] Causality_hold_YES: expected `Causality hold`, got `['Causality hold']`, statuses={'mde': 'met', 'mania': 'not_met', 'hypomania': 'not_met', 'exclusions': 'possible_causal'}
- [PASS] Causality_hold_UNSURE: expected `Causality hold`, got `['Causality hold']`, statuses={'mde': 'met', 'mania': 'not_met', 'hypomania': 'not_met', 'exclusions': 'unsure'}
- [PASS] Incomplete_missing_exclusion: expected `Incomplete assessment`, got `['Incomplete assessment']`, statuses={'mde': 'met', 'mania': 'not_met', 'hypomania': 'not_met', 'exclusions': 'unknown'}
- [PASS] Bipolar_I: expected `Bipolar I`, got `['Bipolar I']`, statuses={'mde': 'unknown_incomplete', 'mania': 'met', 'hypomania': 'candidate', 'exclusions': 'cleared'}
- [PASS] Bipolar_II: expected `Bipolar II`, got `['Bipolar II']`, statuses={'mde': 'met', 'mania': 'not_met', 'hypomania': 'met', 'exclusions': 'cleared'}
- [PASS] Longitudinal_review: expected `Longitudinal review`, got `['Longitudinal review']`, statuses={'mde': 'unknown_incomplete', 'mania': 'not_met', 'hypomania': 'met', 'exclusions': 'cleared'}
- [PASS] Evaluate_mania: expected `Evaluate mania`, got `['Evaluate mania']`, statuses={'mde': 'unknown_incomplete', 'mania': 'candidate', 'hypomania': 'candidate', 'exclusions': 'cleared'}

## Session.finalize_diagnosis overlays (executed)

- **SR13_ABSENT_after_interrupt** → primary `Safety urgent` (disposition=urgent_stop)
- **safety_only_without_SR13_disposition** → primary `Safety triggered` (disposition=None)

## Catalog integrity

- MVP count: 46
- export IDs match code: True
- feature mismatches: []
- text mismatches: []
- shared-domain count check: {'present_features': 8, 'count_mde_domains': 6, 'expected': 6, 'ok': True}

## Corrections applied after code review

- Safety urgent / Safety triggered are Session.finalize_diagnosis overlays, not determine_diagnosis outputs.
- exclusion UNSURE is status 'unsure' (not 'unknown'); unanswered is 'unknown'.
- inventory PATHWAYS / adaptive choose_next_question are NOT the live Mood MVP ask path.
- RULE_OUT_FOLLOWUPS exist in mood_mvp_questions notes but are not asked on mvp_route.
- MOOD_MVP_*.md files were not used as source; they are included only as optional copies.
