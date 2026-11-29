# Mood module testing

Open [Mood module testing](http://localhost:3000/mood-module-testing.html). The previous `/bipolar-feature-demo.html` address redirects here.

The redesigned workspace contains a searchable scenario library, actual intake order, exact question wording/options, patient and clinician results, selectable clinician-review stages, a question registry and coverage/findings. The highlighted response is a replayed synthetic answer. It does not create a patient session when viewed.

## Updated live behavior

New intakes use `mood_episode_state_v1`. Saved intakes retain their pinned question route.

The shared depressive episode rule distinguishes a confirmed core symptom, two explicitly absent core symptoms, and unresolved/unasked evidence. Two explicit negatives fail the mandatory core regardless of the other domain count. A completed otherwise-unipolar assessment displays **Criteria not established**, retains the broad `INSUFFICIENT_EVIDENCE` assessment status, and explains the failed core for the assessed period. Supported bipolar formulations retain their existing precedence. No alternative disorder is assigned automatically.

A qualifying historical manic episode is preserved in `assessed_activation_episode`, separately from the current/selected `episode_classification` and lifetime Bipolar I formulation. Past mania ending does not establish current recovery, remission, or recency. Historical anxiety/mixed-feature questions are not automatically activated when no current episode is identified.

Per the user's clarified scope, **no new current-state screening branch is included**. Conditional Bipolar I remission collection uses `REM01` and `REM02`; duration is reused from validated quoted evidence when explicitly supplied at REM01. The residual/recovery answer and duration never automatically confirm remission. A clinician must determine partial/full remission, record clinical criteria/duration rationale, and confirm no current full episode is present. Full remission additionally requires explicit clinician confirmation of no significant residual symptoms. The client's reference accepts a remission flag but supplies no automatic duration/residual thresholds; none have been invented here. MDD remission expansion remains deferred.

Remission decisions are available in the clinician console through `/api/clinician/session/{id}/bipolar-remission-review`. Evidence hashes prevent stale submissions. Changing residual symptoms invalidates the bound duration evidence without deleting it. Current answers and previous machine formulations remain preserved alongside the review history. Failed persistence cannot apply an unsaved determination.

## Rebuild and verify

From the repository root:

```sh
backend/.venv/bin/python backend/verify_mood_demo.py
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend
npm run build
```

`backend/build_feature_demo.py` remains a compatibility entry point for the verified builder. Its `build(publish_seed=False)` helper creates seed cases without replacing the published page. The verifier captures production ASGI HTTP traces and publishes only after the scenario run completes.

The verifier uses `/api/session/start` and `/api/session/message`, and checks progress, persistence/resume, clinician records, packets, sign-off preservation, and displayed causality/psychosis/mood-congruence/seasonal/peripartum/remission review transitions. The independent parity test replays every published scenario and checks exact messages, chip labels, question order, normalized answers and clinical projections.

The matrix suite exercises 64,744 combinations: 2,048 depressive symptom combinations; 16 distress/impairment states; 1,024 anxious-distress states; 61,440 mixed symptom/observability states; and 216 activation duration/severity/observability boundaries. Added regression tests cover core-state uncertainty, preserved Bipolar I history, remission applicability, quoted-duration reuse, stale evidence, persistence, permission and confirmation requirements.

Authentication and external language/safety models are synthetic. Persistence uses temporary local files, without writing to the connected patient database. Scripted free-text model outputs pass through actual normalization/schema/evidence validation. This does not validate real model accuracy, production authentication/database integration, independent medical validity, or every possible patient history.

Final verification: **133 scenarios, all 150 registered questions, 5,829 answer submissions, 70 resumed sessions.** The full suite ran **461 tests: 460 passed and one expected failure for the documented remaining issue**, with no unexpected failures. The production build and desktop/mobile browser checks passed.

## Findings and scope

`mood-module-issues.json` and the page retain the two resolved findings and one open finding: simultaneous qualifying mania and depression both marked current leave episode selection unresolved, whereas the client handoff gives full current mania precedence. That separate issue is reproduced in **BP I · both periods current**, tracked by an expected-failure test, and left unchanged for the user's decision.

Existing exclusions remain: PMDD/PDD, code/severity expansion, QIDS completion, adjustment assessment, broader output/correction redesign, melancholic/atypical features and catatonia. Safety behavior and the existing intake sequence remain intact.

Artifacts: `public/mood-module-testing.html`, `docs/qa/mood-module-testing.template.html`, `docs/qa/mood-module-test-results.json`, `docs/qa/mood-module-issues.json`.

## Final connection check before GitHub

The production build and complete 461-test suite passed with 460 passing tests and one expected failure for MOOD-QA-03. The testing-page browser check covered all 133 cases and 5,829 displayed steps without runtime errors or desktop/mobile mismatches.

An additional browser integration check ran the actual built clinician page through `lib/api.js` and the Next.js API proxy into a separate backend with synthetic authentication, scripted AI and temporary persistence. It verified remission validation and confirmation, seasonal/peripartum determinations, numeric timing conversion, record refresh, doctor packet contents, review-history preservation, unchanged original intake answers, and restoration after evicting the in-memory backend cache. The actual clinician page also displayed the negative depressive-core explanation correctly.

This check found and fixed a UI connection issue (MOOD-QA-04): review errors could appear in an unrelated section. Validation errors now appear only in the relevant remission, context-specifier, psychosis, congruence or causality form. Backend clinical rules were unchanged in this final testing pass.

Production authentication, real external model accuracy and the connected production database remain outside these isolated checks. Include the new modules, tests and generated QA artifacts when creating the Git commit; no commit or push was performed by the agent.
