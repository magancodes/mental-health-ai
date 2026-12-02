# First-review clinician intakes

Open http://127.0.0.1:3000/mood-module-testing.html while the local Next.js server is running.

The page contains **76 fictional patient histories**, each shown as an intake the clinician has just opened. The displayed clinical data is the actual `mvp_cds` response from the clinician-record endpoint, captured before any clinician determination or sign-off. AI/LLM fields are excluded. There are no fictional clinician submissions, review-stage controls, patient outcome tabs or patient completion summaries.

## What the clinician sees

The page opens on **Clinician overview**, with **Recorded responses** available as a separate tab. A cue beside the tabs summarizes existing engine findings or outstanding tasks; it does not assign a new clinical priority or declare any intake unnecessary to review. Switching to a different scenario returns to clinician overview. The statistics strip is omitted from the main interface; detailed counts remain under Coverage & scope.

The clinical overview shows the provisional direction, current state, evidence completeness, safety headline/body, at-a-glance intake details, symptom criteria, scoped specifier findings, causal alternatives and outstanding clinical tasks. Findings are rendered from the captured clinician record, rather than reconstructed from the intake-finalization report. Differences between those endpoints are not silently reconciled.

Clinician-dependent specifiers remain unestablished. Reported episode counts do not become qualified rapid cycling; screening concerns do not become a catatonia examination; recovery answers do not become confirmed remission. Assessment fields awaiting completion are listed without invented responses.

Recorded patient answers are available in a separate evidence view. This is intake evidence, not the patient's post-interview outcome. The JSON download contains the captured non-AI clinician snapshot.

## Filters and scenario selection

Pathways are **MDD, PDD, PMDD/menstrual patterns, Bipolar I (BP1), Bipolar II (BP2), stressor-related/adjustment and safety**. These identify assessment contexts, not confirmed diagnoses. A history can belong to more than one pathway when it contains genuinely separate contexts, such as PMDD with an independent bipolar history.

The specifier filter updates to the examples available within the selected pathway. Unsupported bipolar melancholic/atypical/catatonia attachments are not offered. The specifier filter is disabled when a pathway has no specifier examples. Search supports titles, tags and question IDs.

`backend/mood_demo_curated_cases.py` defines the histories. Each has at most three focus tags. The set covers all ten optional specifier assessment contexts, core diagnostic boundaries, safety, exclusions, chronology, PDD duration/course, menstrual patterns and typed symptom details. Cases 11 and 12 use ordinary MDD and Bipolar II patient histories with applicable optional screens answered negatively. Assessments remain enabled; these cases do not change configuration or supply clinician determinations. It deliberately does not enumerate every categorical answer permutation.

## Rebuild and verify

From the repository root:

```sh
backend/.venv/bin/python backend/verify_mood_demo.py --no-options
PYTHONPATH=backend backend/.venv/bin/python -m unittest tests.test_curated_mood_demo tests.test_mood_demo_coverage
node lib/moodDemo.test.mjs
backend/.venv/bin/python backend/check_published_mood_demo.py
npm run build
```

The generator replays each history through actual ASGI intake and clinician-record handlers with fictional users, scripted external services and temporary persistence. First-open mode rejects clinician actions and skips the test helper's usual synthetic sign-off check. It captures the clinician response before any such operation. Clinical outcomes are not calculated in JavaScript.

The independent checker replays all published histories without generation checkpoints and compares the exact clinician snapshots, safety data, prompts, controls, stored answers and diagnostic reports. The DOM contract checks all question renders and clinician snapshots, pathway-specific filters, pending states, safety and evidence navigation. Artifact tests prohibit clinician-source determinations, AI/LLM fields and patient outcome payloads; they also verify default-enabled configuration and negative-screen diagnostic invariance and honest coverage counts.

The generated HTML is built from `docs/qa/mood-module-testing.template.html`. Rendering and responsive styles live in `public/mood-module-testing.js` and `.css`. The embedded fixture JSON is losslessly packed; update the generator and republish instead of editing it manually. Coverage and independent verification are recorded in `docs/qa/mood-module-test-results.json`.

## Coverage and limits

The set contains **76 intakes, 3,787 recorded responses, 162 of 207 registry questions, 44 save/resume checks and zero clinician submissions**. Unvisited questions and unexercised choices remain explicit. Synthetic replay does not establish production authentication, database connectivity, real-model accuracy or clinical validity.

PDD confirmation remains subject to clinician validation. Mixed, psychotic and melancholic PDD package findings describe a relevant associated depressive episode. Prospective menstrual ratings, cyclothymic attachment and bipolar melancholic/atypical/catatonia extensions remain outside the agreed scope. Engine diagnostic rules and the existing safety policy are unchanged by this presentation update.
