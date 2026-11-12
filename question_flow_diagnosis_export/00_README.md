# Question → symptom → flow → diagnosis (implementation-verified)

Strictly from `mental-health-ai-1` **code**, cross-checked by executing:

- `karma.mood_mvp_questions` (route/gates/features)
- `karma.mood_rules` (episode criteria + determine_diagnosis)
- `karma.session.Session.finalize_diagnosis` (Safety urgent / Safety triggered overlays)
- `karma.interviewer` call path (`next_question_id`, `_maybe_complete`)
- pytest: `51 passed in 0.09s`

Start here:
1. `00_IMPLEMENTATION_CROSSCHECK.md` — what was verified in code
2. `07_by_question.md` — per-question flow + diagnosis
3. `01_mvp_questions.csv` — machine-readable catalog

Legacy full inventory (`05_*`, `06_*_LEGACY.json`) is included for reference but is **not** what the live Mood MVP interviewer asks.
