# Karma AI: current platform versus requested Bipolar I pathway

Reviewed 3 November 2026 (India). Local source revision: `18fc65057305431544361a62a75c32c4da418c49`.

## Assessment

The current project is a working text-interview and clinician decision-support foundation. It already converts responses into typed answers with quotations, runs deterministic mood rules, shows a question-to-rule trail, detects some safety signals, persists intakes, and accepts clinician confirmation/modification/rejection. The requested Bipolar I vertical slice is **not complete end to end**. The work is an extension and correction of the existing architecture; it does not require replacing the application.

The sender expects an inspectable, versioned provisional assessment containing episode criteria, exclusions, diagnosis and code, evidence for and against, missing discriminators, ranked alternatives, separate safety disposition, and clinician validation. A screening label and an AI-written explanation alone will not meet that requirement. Most of the existing interface and interview infrastructure can be reused.

This review treats the forwarded message and package as requirements to compare against, not authority to implement clinical rules, contact the sender, deploy, or run a patient study. No production application source was edited, no real patient records were opened, and no external messages were sent. New files under `docs/reviews/` contain this assessment and synthetic verification artifacts.

## Verification performed

- Attachment opened and extracted to `/private/tmp/karma-reference-review-20261103/karma-mood-bipolar1-slice`.
- Attachment SHA-256: `440bc5e9ae0d2416af83bd9ecb4c7fed46d1ccf8b100c4cd45bc153e9546d13d`.
- Reference `npm test`: **8 passed, 0 failed**, using Node v18.20.5. No installation required.
- Reference `npm run demo`: succeeded and generated the provisional result, including package code `F31.1` for its explicitly current-manic synthetic input. [Output](/Users/home/Desktop/mental-health-ai-1/docs/reviews/2026-11-03-reference-demo.log).
- Current platform: `PYTHONPATH=backend backend/.venv/bin/python -m unittest discover -s backend/tests -v`: **93 passed**, Python 3.11.5. The expected simulated model-failure messages appear after `OK`. [Log](/Users/home/Desktop/mental-health-ai-1/docs/reviews/2026-11-03-backend-tests.log).
- Current Next.js production build: **passed**. Initial sandbox attempt could not fetch Google Fonts; the network-enabled retry succeeded. Build also reports a Supabase warning about the installed Node runtime. [Log](/Users/home/Desktop/mental-health-ai-1/docs/reviews/2026-11-03-frontend-build.log).
- Existing `node lib/demyDiscoveries.test.mjs`: **8 checks passed**. This helper suite mirrors frontend logic; it does not establish browser integration coverage.
- Ran **18 synthetic structured-input comparisons**, plus classifier-outage, uncertain-domain-rendering, and mocked clinician-action probes. [Full inputs and outputs](/Users/home/Desktop/mental-health-ai-1/docs/reviews/2026-11-03-bipolar-I-probes.json).

These establish executable behavior, not clinical validity or a live patient-to-clinician demonstration. I did not exercise hosted deployment, real model extraction, actual notification delivery, or a real Postgres round trip. The clinician-action probe bypasses authentication and mocks storage to test accepted decisions without writing records. No diagnostic-performance percentage can be inferred from these tests.

Reproduce the additional probes after extracting the reference:

```sh
backend/.venv/bin/python docs/reviews/reproduce_bipolar_review.py /path/to/karma-mood-bipolar1-slice
```

## What is actually live

The patient app is Next.js; `/api/*` proxies to FastAPI. The live interview uses `mood_mvp_questions.py`, not the larger legacy adaptive router.

1. `interviewer.py` scans eligible turns for safety, then normalizes the **current question only**. Replies mentioning other symptoms do not automatically fill those other fields.
2. `normalizer.py` validates typed values and binds evidence to the patient's reply. Exact chip replies use a deterministic map; free text uses the configured language model with uncertain fallbacks.
3. `Session.store_normalized_answer` stores `value`, `feature`, `evidence`, `raw`, `source`, and `asked`, keyed by question ID. A later write to the same ID replaces that answer.
4. The fixed route asks entry/depression questions, splices in suicide-risk questions if opened, asks the activation block when B01 is YES or UNSURE, then three exclusion screens.
5. `mood_rules.py` computes episode statuses and provisional directions. It already has depression, mania and hypomania rules, including a higher associated-feature threshold for irritable-only activation.
6. `clinical.py` builds deterministic `mvp_cds` and optionally attaches a generated rationale when the route is complete. The active build path starts with a fallback record; its differential and timeline arrays remain empty.
7. The clinician console exposes **Record** and **Interview**. The record has structured findings, activation/depression checklists, rule results, safety, missing information, and sign-off. Evidence, scales, timeline and separate sign-off pages remain in source, but the main navigation does not expose them.
8. `notes.py`/`db.py` persist intakes and sign-offs to Postgres or a local file fallback. JSON answers and clinician metadata provide extension points, but they are mutable session records, not immutable assessment runs.

The old broad inventory, unused formulation prompt, restored console files, demo copy, and export documents must not be counted as active capabilities. The existing untracked `question_flow_diagnosis_export` correctly warns about this. Its historical 51-test count is superseded by the 93-test run above.

Source anchors: [turn orchestration](/Users/home/Desktop/mental-health-ai-1/backend/karma/interviewer.py:988), [normalizer](/Users/home/Desktop/mental-health-ai-1/backend/karma/normalizer.py:532), [stored answer](/Users/home/Desktop/mental-health-ai-1/backend/karma/session.py:142), [live route](/Users/home/Desktop/mental-health-ai-1/backend/karma/mood_mvp_questions.py:1245), [record builder](/Users/home/Desktop/mental-health-ai-1/backend/karma/clinical.py:753), [console navigation](/Users/home/Desktop/mental-health-ai-1/components/ConsoleShell.jsx:24).

## Fields and capabilities that can be reused

**Already supported in the active path:** question IDs and feature names; normalized symptom PRESENT/ABSENT/UNCERTAIN and YES/NO/UNSURE answers; numeric duration; raw response and supporting quote; question text and source; activation mood, energy, seven associated domains, hospitalization, psychosis, impairment and baseline-change answers; separate substance, medication and medical screen answers; episode gate statuses; provisional labels; question-level rule decisions; intake progress; clinician assignment; transcript with turn timestamps; saved diagnosis reports; confirmation, modification and rejection with clinician identity, timestamp and reason on disagreement.

**Supported only partially:**

- Four-state evidence: unanswered fields are implicit, and uncertainty is represented, but there is no uniform `present | absent | unknown | not_asked` contract across extraction, storage, rules and UI. A renderer currently loses uncertainty.
- Provenance: question/quote/source are available; each evidence item lacks its own stable identity, episode ID, clinical time interval and extraction model/prompt version. Turn timestamps do not identify when symptoms occurred.
- Lifetime versus current episode: B01 asks lifetime activation and B03 a spell's duration; the data model has one activation feature map, not independently identified lifetime and current episodes.
- Explanation: real quotes, checklists, unresolved fields and per-question decisions exist. Explicit supporting/contradictory/missing evidence collections linked to specific criteria and alternatives do not.
- Exclusions: three screens can hold a primary mood conclusion. Positive exposure is not an adjudicated causal relationship; timing/dechallenge/persistence and medical evidence require follow-up. Follow-up identifiers exist in a constant but are not on the live route.
- Safety: there is a separate scanner, SR ladder, flags, priority caseload and patient safety page. Immediate deterministic risk disposition and acknowledged clinician escalation are incomplete.
- Clinician correction: separate sign-off preserves the original session diagnosis in normal use, but corrections are free text; defer is unavailable; subsequent sign-offs overwrite the previous row.
- Confidence: the displayed value is **evidence completeness**, not a calibrated probability that a diagnosis is correct.

**Missing from the active pathway:** approved ICD-10 coding profile and code selection; psychosis outside mood episodes and schizophrenia-spectrum discrimination; deterministic ranked differentials with discriminating questions; structured contradiction resolution; episode-scoped evidence; optional severity/specifier continuation and persisted decline; immutable AI result snapshots with model/prompt/rule/schema/coding versions; append-only validation history; independent clinician assessment and server-enforced AI reveal controls; separate study outcomes/export.

## Reproduced issues to resolve before acceptance

### 1. Baseline change is collected but not required for mania

`manic_gate_criteria` calculates `met` from mood/energy, duration, associated features and severity; it never includes `activation_baseline_change`. Complete positive criteria with baseline change NO, UNSURE, or omitted still yield **Bipolar I**. The reference rejects all three inputs. This is an implementation mismatch with the requested reference, not merely missing wording.

Source: [mania rule](/Users/home/Desktop/mental-health-ai-1/backend/karma/mood_rules.py:292). Probes: `baseline_change_denied`, `baseline_change_unknown`, `baseline_change_not_asked`.

### 2. Uncertain evidence can display as absent

`_domain_rows` labels a domain absent whenever there is any stored value but no PRESENT value. D01=UNCERTAIN therefore becomes `status: absent` in the depression evidence matrix. This violates the explicit unknown-versus-absent requirement even though the raw answer still contains uncertainty.

Source: [domain rendering data](/Users/home/Desktop/mental-health-ai-1/backend/karma/mood_rules.py:783). Probe: `uncertain_depression_domain`.

### 3. Safety disposition differs substantially from the requested separation

- SR03/SR04 record plan/intent, but `apply_sr13_disposition` decides whether to continue solely from SR13. An intent-positive patient answering able-to-stay-safe PRESENT resumes the mood route.
- SR13 ABSENT/UNCERTAIN stops the interview, but `finalize_diagnosis` replaces the primary diagnostic label with **Safety urgent**. The reference preserves diagnosis and adds independent urgent safety status.
- The CDS safety summary is mainly derived from D18, not the complete SR disposition. Different parts of the record can consequently communicate different risk states.
- The patient chat waits for `done` before routing to the safety page; opening a safety gate alone does not trigger immediate page navigation.
- The per-turn scanner returns `triggered: false` on provider errors. Its docstring calls that fail-closed, but the observed behavior allows the interview to continue without a successful safety classification.
- I found flags and a prioritized caseload, but no delivery/retry/acknowledgment lifecycle for an escalation. A UI statement that the clinician has been flagged does not prove that someone has received or acted on an alert.

Sources: [SR13 disposition](/Users/home/Desktop/mental-health-ai-1/backend/karma/session.py:174), [diagnostic overlay](/Users/home/Desktop/mental-health-ai-1/backend/karma/session.py:267), [scanner error handling](/Users/home/Desktop/mental-health-ai-1/backend/karma/safety_scan.py:36), [CDS safety](/Users/home/Desktop/mental-health-ai-1/backend/karma/mood_rules.py:1566), [patient navigation](/Users/home/Desktop/mental-health-ai-1/app/patient/session/page.js:81).

### 4. Clinical rule policies differ between implementations

Short activation plus hospitalization passes mania in both. Short activation plus psychosis without hospitalization produces **Evaluate mania** in the platform but meets mania in the reference. The platform's existing test explicitly expects this behavior. Do not silently change the code or its test without an approved rule decision.

The platform also returns Bipolar I before checking the later `unsure` exclusion hold when mania is met. With uncertain causal exclusions the reference explicitly returns `PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS`; the platform's primary is simply Bipolar I, although exclusion uncertainty remains in its criteria. That uncertainty needs a prominent, consistent assessment status.

Sources: [decision precedence](/Users/home/Desktop/mental-health-ai-1/backend/karma/mood_rules.py:576), [current psychosis-duration test](/Users/home/Desktop/mental-health-ai-1/backend/tests/test_mood_decision_table.py:202). These are comparisons of executable policies, not a clinical determination of the correct rule.

### 5. The study workflow currently exposes the answer before clinician assessment

The record immediately displays the AI prediction, initializes the clinician diagnosis from it, and offers approval. That is a clinician-assisted review flow, not independent clinician assessment. Hiding a heading would not solve it: caseload/header/packet/record APIs can expose AI impressions too.

Sources: [prediction and prefill](/Users/home/Desktop/mental-health-ai-1/app/doctor/patient/[id]/page.js:69), [record API](/Users/home/Desktop/mental-health-ai-1/backend/karma/app.py:840). The study requires a separate persisted clinician assessment, submission lock and server-side reveal policy.

### 6. Review records are not an audit history

The API accepts confirm/modify/reject, rejects defer, and requires reasons for disagreement. The database upserts one sign-off per session; the file store also replaces that entry. The final diagnosis is folded into a comment in the DB path rather than stored as a typed coded outcome. There is no immutable AI-assessment ID binding that review to the exact result seen.

Sources: [API decisions](/Users/home/Desktop/mental-health-ai-1/backend/karma/app.py:958), [sign-off persistence](/Users/home/Desktop/mental-health-ai-1/backend/karma/notes.py:2577), [DB overwrite](/Users/home/Desktop/mental-health-ai-1/backend/karma/db.py:472).

## Required demonstration: case-by-case readiness

Every case still needs the common complete output: evidence with provenance, applied rules, provisional diagnosis/status, code or explicit reason for no code, evidence for/against, missing discriminators, ranked alternatives, safety and review state. No current case meets that whole contract because coding, ranked differentials and versioned review are absent.

1. **Clear lifetime mania:** core engine returns Bipolar I. Needs episode identity, current-versus-past distinction, approved code, exclusions and full trace. The synthetic reference case explicitly sets the current episode to manic; its `F31.1` output must not be generalized to all lifetime-mania histories.
2. **Short activation without hospitalization/psychosis:** mania is not met in both engines. Our focused fixture leaves depression unanswered, so the platform says Incomplete assessment; that label is not evidence of an erroneous mania result. The full demo must explicitly establish negatives and distinguish subthreshold from missing data.
3. **Short-duration hospitalization:** mania passes in both. Needs trace explaining the duration exception and the common outputs.
4. **Irritable-only presentation:** four associated features pass; three do not. Both positive and negative boundary cases should be shown, plus elevated mood unknown versus explicitly absent.
5. **Substance/medication-related activation:** both block the primary mood conclusion on positive causality input. The platform produces generic Causality hold; needs exposure/timeline evidence and ranked causal alternatives. Medication has a separate platform field; the reference combines it with substances.
6. **Possible medical causation:** Causality hold works. Needs medical timeline, evidence and an explicit alternative rather than only the generic hold label.
7. **Psychosis outside mood episodes:** no corresponding field on the live platform route; the adapter cannot represent this evidence. The platform remains Bipolar I without a spectrum alternative. The reference adds a high-priority spectrum differential but still retains primary Bipolar I, so the desired degree of diagnostic hold needs a clinical decision.
8. **Current suicidality:** detection and SR questions exist. Immediate routing based on intent/plan, diagnostic separation, scanner-failure behavior, complete safety display and an operational escalation lifecycle need work.
9. **Incomplete or contradictory information:** incomplete gate statuses and missing questions exist. Unknown rendering, baseline contradiction handling, same-field changes, preserved conflicting evidence and episode-scoped reconciliation are incomplete. Add explicit contradiction fixtures, not only blank fields.
10. **Clinician confirmation/correction/rejection:** all three are accepted in the mocked API probe (correction is named modify). Defer is rejected. Needs typed corrected diagnosis/code/evidence, review bound to frozen AI output, append-only history and independent pre-reveal assessment for study mode.

## Recommended integration architecture

Keep FastAPI as the clinical workflow boundary and Next.js as the patient/clinician interface. Use one authoritative diagnostic rules implementation in the service. Prefer a Python port of the small JS reference with differential parity fixtures; keep the original JS as an executable comparator. A separate Node service is an option if the team requires the supplied package to remain the runtime source, but adds deployment and version coordination. Avoid maintaining two independent production decision engines.

**Interview layer:** existing question catalogue and turn orchestration. It selects clinically approved questions and collects replies; it never assigns diagnosis or code. Add episode framing, causal/psychosis discriminators and explicit permission to continue into severity/specifiers. Keep patient refusal and diagnostic uncertainty as different states.

**Evidence layer:** extend the normalizer into a typed evidence adapter. Each item should carry `evidence_id`, `assessment_id`, `episode_id`, `feature`, explicit state, typed value when applicable, quotation/observation, source turn ID, clinical time window, recorded time and extractor version. Preserve multiple conflicting observations and their resolution rather than overwriting a question answer. Existing question IDs and quotes migrate naturally.

**Deterministic diagnostic layer:** pure versioned functions consume frozen evidence and return criterion results with input evidence IDs, thresholds, exceptions, exclusions, provisional status/diagnosis, approved coding profile/code or reason withheld, and ranked differentials with discriminating questions. LLM-written explanation may paraphrase this trace but cannot change the decision or introduce evidence. Confidence labels must retain their actual meaning.

**Independent safety layer:** consume each reply and structured risk findings; retain classifier success/error state. Produce a versioned safety disposition separately from mood diagnosis. Persist escalation events with assigned responder, delivery status, acknowledgment and resolution. Resume rules require an approved protocol. Share one safety state across patient and clinician views.

**Clinician validation layer:** allow confirm/correct/reject/defer, rationale, coded replacement outcome and field-level amendments. Store reviews as new events linked to immutable AI assessment IDs. Never rewrite the original AI output. Study mode first collects and locks an independent clinician assessment, then permits authorized AI reveal; subsequent adjudication is a separate event.

**Persistence and API:** keep intakes/transcripts, add evidence items, immutable assessment runs, safety events, clinician assessments, review events, and study enrollment/outcomes. Each assessment run records evidence snapshot/hash plus schema/rule/coding/model/prompt versions. Expose an authorized endpoint for the complete assessment and a separate blind clinician submission/reveal flow. Validate schemas in CI and at service boundaries; JSONB storage capacity alone does not enforce a contract.

**Audit and validation:** deterministic replay uses fixed metadata or compares the clinical payload excluding generation time. Every requested case gets a frozen structured fixture, an interview transcript/extraction fixture, API persistence/reload verification and a clinician UI acceptance check. Test negative and missing-data boundaries, model outages, refusal and repeated review actions as well as positive cases.

## Proposed owners and first-demonstration timeline

No named implementation owners or reliable responsibility map were established from the repository. The roles below are proposed assignments, not claims about who has committed to the work. Estimates assume one backend engineer, one frontend engineer, part-time QA, and a clinical lead available for rule decisions. Clock starts after scope/rule approval; this is roughly **15 working days (three weeks)**, not a deployment promise.

- **Clinical lead / clinical PI:** owns rule policy, approved question wording, exclusions, psychosis timing, coding profile, safety protocol and expected case outcomes. Resolve blocking decisions in days 1–2; review fixtures throughout; sign off the first demonstration on days 13–15.
- **Backend/clinical-engine engineer:** owns evidence schema, episode linkage, baseline/uncertainty fixes, reference adapter/port, deterministic outputs, coding and differentials. Contract and fixtures days 1–3; engine and evidence work days 3–7; assessment snapshots/replay and review APIs days 6–10.
- **Backend/platform engineer** (may be the same person, with reduced parallel capacity): owns migrations, safety events, delivery/acknowledgment, version audit and integration endpoints. Days 4–10. Availability of a clinic escalation channel is an external dependency.
- **Frontend engineer:** owns episode-aware patient interview additions, continuation choice, complete clinician reasoning view, shared safety state and four review actions. Scaffold against the contract days 3–5; integrate days 6–11.
- **QA/validation engineer:** owns case fixtures, boundary/outage tests, extraction checks, persistence/reload checks and review scripts. Starts day 2; full integration/review days 10–15. The eight reference tests are retained and expanded.
- **Study PI + statistician/data lead + backend/frontend owners:** own independent assessment, blinding/reveal permissions, module-specific endpoints, adjudication, enrollment and export. Define these before demo design freezes; study operation needs a separate milestone. Allow an additional **2–4 working weeks** for study workflow and validation tooling after protocol approval, excluding ethics/regulatory processes and patient recruitment.

First review deliverable: all ten requested scenarios selectable as synthetic cases, full reasoning output inspectable, actual evidence extraction demonstrated from approved transcripts, code/profile visible or explicitly withheld, persisted and reloadable safety/review outcomes, and clinician confirm/correct/reject/defer. A fast fixture-only engine showcase could be made in 2–3 days; it would not satisfy the requested end-to-end review.

## Clinical decisions to obtain

1. **Rule authority:** is the JS reference normative even where it conflicts with existing rules/tests, or should a jointly approved specification supersede both? Specifically decide the short-duration psychosis exception.
2. **Evidence sufficiency:** require explicit baseline change and same-episode symptom clustering? How should unknown elevated mood affect the irritable-only threshold? Can criteria be provisionally met with unasked associated symptoms when enough positives exist?
3. **Exclusion policy:** distinguish possible exposure from likely causation; decide when unknown/unsure exclusions permit a flagged provisional diagnosis versus a hold. Specify medication persistence and medical causation follow-ups.
4. **Psychosis timing:** what evidence and duration outside mood episodes should change differential priority, require hold, or trigger specialist review? The reference currently adds a differential without blocking Bipolar I.
5. **Coding policy:** approve the deployment jurisdiction/profile/version, the mapping of diagnostic terminology to WHO ICD-10 labels, single-episode/lifetime-versus-current distinctions, and when to withhold code. Decide how mixed features versus a mixed episode are represented. The reference's map is explicitly preliminary.
6. **Safety protocol:** approve disposition for intent, plan, inability to stay safe, agitation/danger, scanner failure and contradictory risk responses; specify responder, response window, after-hours cover, acknowledgment and resume authority. The current SR13 continuation policy and reference immediate-stop policy differ.
7. **Scope and patient disclosure:** approve which results patients see, how severity/specifier continuation is offered, and what refusal means. The first slice should not infer a current episode or specifier from a lifetime answer.
8. **Study endpoints:** define independent clinician assessment timing and what information is allowed before submission; set module-level reference standards, indeterminate/deferred categories and adjudication. Report depression, Bipolar I, Bipolar II, suicidality and severity separately; prespecify handling of missing data and subgroup/sample-size analysis with the statistician. Do not combine them into one mental-health accuracy score.

These are decision requests for the clinical/product team; this code review does not adjudicate clinical criteria or validate the preliminary ICD profile.

## Limitations of the supplied reference itself

All eight supplied tests pass, but they test a small deterministic core. They do not establish interview extraction, UI, persistence, escalation delivery, independent clinician assessment, or clinical validity. No supplied test specifically covers medical causation, clinician confirmation/rejection/defer, negative irritable-only threshold, or the full missing/contradictory-information requirements.

- `known()` treats `not_asked` as known. A synthetic `not_asked` causal exclusion yields `PROVISIONAL_DIAGNOSIS` rather than unresolved exclusion status.
- Current-episode coding trusts an input `type`. Unknown current psychosis can select the code labelled without psychotic symptoms. No current-episode diagnostic validation is implemented.
- Missing-information reporting does not comprehensively inventory unknown associated features or all alternative discriminators. Contradictory evidence contains only two specific checks.
- Psychosis outside mood episodes raises an alternative but does not itself stop a high-confidence Bipolar I result.
- The schema has loosely typed nested objects and arrays and does not require every reasoning field. Stronger input and output contracts are needed.
- Continuation is a returned prompt/policy, not an implemented interview module. Clinician validation is an in-memory object transformation, not an authenticated persistent workflow. Safety routing is an output flag/instruction, not an operational escalation service.
- `generatedAt` varies unless provided, so byte-for-byte replay requires fixed metadata or a clinical-payload comparison.

The right acceptance target is the sender's complete evidence-to-validation workflow, with approved semantics and expanded tests, not simply copying the JS engine and displaying its label.
