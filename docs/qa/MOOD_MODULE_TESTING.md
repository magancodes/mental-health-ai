# Mood pathway demonstrations

Open http://localhost:3000/mood-module-testing.html. The earlier bipolar demo address redirects here.

The page is a read-only client demonstration of the current `pdd_chronic_review_v1` pathway. All histories and clinician determinations are fictional. Opening it or replaying a review does not create or modify patient records.

## Patient pathway

The searchable library covers MDD, Bipolar I/II and their boundaries, PDD core criteria and MDE course, stressor reactions, substance/medication/medical explanations, psychosis timing and the existing safety protocol. Each scenario shows the exact production question order, context-sensitive wording, chips or paired controls, recorded response and next question.

“Try a different next answer” links only to verified cases with the same preceding answers. Later answers in those cases can also differ. “Compare related histories” explicitly permits different earlier histories. These controls switch verified fixtures; they do not run a separate JavaScript diagnostic engine.

PDD cases include adult/adolescent duration thresholds, missing age, uncertainty, one versus two chronic features, self-esteem/hopelessness, gap boundaries, chronic impact, all four MDE course patterns, typed twelve-week intervals and competing explanations. Adjustment examples show skipped follow-ups, ongoing versus ended consequences, timing failures, impact attribution and competing full MDEs.

## Clinician preview

The adjacent clinician pane projects the production result: episode criteria/counts, separately assessed chronic criteria, course, quoted timelines, missing information, alternatives and whole-period exclusions. Its review forms reproduce verified submissions. Replay each saved stage to see what changed and inspect the clinician identity, rationale and saved audit metadata.

Demonstrations include:

- Whole chronic-period substance, medication, medical and psychosis determinations.
- Supported, unsupported and deferred adjustment determinations, plus invalidation after a competing-cause correction.
- Existing psychosis timing/congruence, seasonal/peripartum and Bipolar I remission reviews.
- Existing general clinician sign-off, which remains separate from engine findings.

The patient tab uses the production **rule-based** patient outcome function. AI-written summaries, generated clinical notes and clinician Q&A are excluded. Evidence JSON can be downloaded for the selected fictional case and review stage.

## Rebuild and verify

From the repository root:

```sh
backend/.venv/bin/python backend/verify_mood_demo.py
node lib/moodDemo.test.mjs
cd backend
.venv/bin/python -m unittest tests.test_live_pathway_api.LivePathwayApiTests.test_all_published_demo_scenarios_match_live_http_pathway -q
```

The verifier seeds cases in `backend/build_feature_demo.py` and `backend/mood_demo_chronic_cases.py`, adds review cases, then replays every case through production ASGI intake, record, packet and review handlers. External language/safety services, authentication and persistence are isolated with scripted services and temporary storage. It publishes only after the replay and coverage assertions succeed. Adjustment example dates are relative to the assessment date and checked against the stated review duration. Causal-review examples must record the matching exposure domain; exposure alone does not establish causation.

The HTML comes from `docs/qa/mood-module-testing.template.html`; viewer behavior and responsive styles are in `public/mood-module-testing.js` and `.css`. The embedded JSON contains verified traces. Regenerate the page rather than editing that JSON manually. `docs/qa/mood-module-test-results.json` records the verification summary.

The DOM contract test executes the actual viewer script against a lightweight DOM fixture. It checks every question render, contextual form and clinician stage, plus filters, reset and patient view. It is a functional rendering test, not a visual browser check.

Current verified coverage: **186 scenarios, 159/159 registered questions, 7,850 response submissions, 114 resumed sessions and 37 clinician actions**. Coverage is finite and does not establish clinical validity or model accuracy.

PDD onset/severity/remission/additional specifiers, final PDD confirmation, QIDS intake and the previously deferred modules remain outside this demonstration. The existing safety policy is shown unchanged. Production authentication, the connected database and real model accuracy are not validated by the isolated replay.

Known pre-existing limitation (`MOOD-QA-03`): when full mania and depression are both marked current, Bipolar I remains the primary formulation but current episode selection is unresolved. Its expected-failure regression remains documented separately from the PDD checks.
