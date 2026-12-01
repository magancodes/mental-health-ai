# Mood pathway demonstrations

Open http://localhost:3000/mood-module-testing.html. The earlier bipolar demo address redirects here.

The page is a read-only client demonstration of the current `pmdd_menstrual_exclusions_v1` pathway. All histories and clinician determinations are fictional. Opening it or replaying a review does not create or modify patient records.

## Client presentation

The page opens a curated **26-scenario client library** covering representative MDD, Bipolar I/II, PDD, adjustment, PMDD/PME, specifiers, causal review, remission and the two review findings. Routine enum permutations stay out of this view. The **Library** selector switches to the full 703-case QA library. Related-history links and alternative-answer links respect the selected library; a direct link to a QA-only case explicitly switches to QA mode. The selection lives in `backend/mood_demo_client_cases.py` and references verified cases without changing their outcomes.

## Patient pathway

The searchable library covers PMDD and premenstrual exacerbation, MDD, Bipolar I/II and their boundaries, PDD core criteria and MDE course, stressor reactions, substance/medication/medical explanations, psychosis timing and the existing safety protocol. Each scenario shows the exact production question order, context-sensitive wording, chips or paired controls, recorded response and next question.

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
backend/.venv/bin/python backend/check_published_mood_demo.py
cd backend
.venv/bin/python -m unittest tests.test_live_pathway_api.LivePathwayApiTests.test_all_published_demo_scenarios_match_live_http_pathway -q
```

The verifier describes cases in `backend/build_feature_demo.py`, `backend/mood_demo_chronic_cases.py` and `backend/mood_demo_menstrual_cases.py`, adds review cases and categorical answer variants, then replays every case through production ASGI intake, record, packet and review handlers. External language/safety services, authentication and persistence are isolated with scripted services and temporary storage. It publishes only after the replay and coverage assertions succeed. No seed report is used as an expected clinical answer: production HTTP handlers supply every outcome. Explicit base-case assertions are retained. Categorical variants preserve the preceding submitted answers and change one displayed control; their new routing and outcome are captured without predicting a diagnosis. A coverage ledger records exercised and unexercised options. Four adaptive sweeps cover newly exposed controls; this does not enumerate all combinations of histories or free text. Adjustment example dates are relative to the assessment date and checked against the stated review duration. Causal-review examples must record the matching exposure domain; exposure alone does not establish causation.

The HTML comes from `docs/qa/mood-module-testing.template.html`; viewer behavior and responsive styles are in `public/mood-module-testing.js` and `.css`. The embedded JSON losslessly stores verified traces in a dictionary of repeated values. Python and JavaScript expand references without calculating any clinical findings. Generation asserts the expanded JSON is identical to the captured data; `backend/mood_demo_data.py` reads both packed and older plain fixtures. Regenerate the page rather than editing that JSON manually. `docs/qa/mood-module-test-results.json` records the verification summary.

The DOM contract test executes the actual viewer script against a lightweight DOM fixture. It checks every question render, contextual form and clinician stage, plus filters, reset and patient view. It is a functional rendering test, not a visual browser check.

Current verified coverage: **703 scenarios, 192 fresh-intake questions reached, 32,809 response submissions, 423 resumed sessions and 49 clinician actions**. All **903 categorical options across 254 observed controls** are exercised. The registry also contains three compatibility fallback IDs (`SUB01_PM`, `MED01_PM`, `MEDC01_PM`); fresh intakes capture those findings through shared exposure controls, so the registry metric is 192/195 and these IDs are explicitly listed rather than forced into artificial routes. Coverage is finite and does not establish clinical validity or model accuracy.

Prospective PMDD daily-rating confirmation, PDD onset/severity/remission/additional specifiers, final PDD confirmation, QIDS/YMRS intake and the previously deferred modules remain outside this demonstration. The existing safety policy is shown unchanged. Production authentication, the connected database and real model accuracy are not validated by the isolated replay.

Resolved (`MOOD-QA-03`): fully qualifying current mania takes priority when depression is also reported current. Depressive-period findings remain independently available. Activation-scoped anxiety and mixed-feature findings require their own evidence; mixed features are not inferred from the co-current MDE. The previous expected-failure test now runs as a passing regression. The affected published scenario is regenerated through the production HTTP handlers at its original assessment date.


PMDD cases cover applicability, exact timing options, four/five/eleven-domain boundaries, core-affective requirements, uncertainty, separately attributed distress/interference, outside-window persistence, assessed-period independence, shared medication details, chronic overlap and menstrual cause reviews. The clinician pane retains the independent PMDD and consolidated assessments. Prospective confirmation is displayed as deferred; retrospective answers cannot create confirmed cycles.

The QA tab preserves live discrepancies instead of correcting the underlying rules. `MOOD-QA-05` reproduces a correct urgent safety interruption accompanied by independently recomputed clinician subreports that say “Incomplete assessment” and `safety_priority: false`. The affected fixture includes the actual endpoint projections. No clinical fix is included in this viewer update.

Same-code/date checkpoints in `/private/tmp/mood-demo-http-checkpoints` allow interrupted builds to resume completed HTTP cases. Code, adapter, inputs, route and assessment date identify reusable results. A clean independent replay compares complete reports and patient outcomes; only request-specific audit hashes and review timestamps are excluded from equality comparisons.

`PMDD-QA-01` is a policy-review case, not a confirmed clinical defect: a cycle-confined depressive period requests detailed review while the primary provisional MDD headline remains unchanged. Decide whether that relationship should additionally qualify or hold the primary formulation. The underlying episode findings are retained.
