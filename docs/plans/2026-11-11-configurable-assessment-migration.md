# Configurable disorder evaluation and evidence-driven interview migration

Prepared 11 November 2026 against the current working tree in `mental-health-ai-1`.

Status: planning only. This document does not change application code, clinical rules, question wording, or stored patient records. Existing uncommitted work is part of the baseline and must be preserved.

## 1. Intended outcome and preservation boundary

An authorized configuration selects the disorders an intake should assess. The system resolves their prerequisite evaluations, identifies the evidence those evaluations still require, and asks an applicable approved question for that evidence. It evaluates and reports only the requested diagnoses, with supporting evaluations identified separately.

The first implementation should reuse the existing mania, hypomania, depressive-episode, causality, psychosis-timing and safety behavior. It should not introduce new diagnostic thresholds, code assignments, automatic causation rules, or a new interpretation of uncertainty under the name of refactoring.

Two distinct promises must be tested:

- **Legacy compatibility:** the legacy profile produces the same question sequence, conditional branches, clinical results and existing response fields for the same transcript/evidence.
- **Scoped execution:** a selected profile asks only its required questions and runs only its requested diagnosis evaluators plus necessary supporting evaluations. A different question set can legitimately produce a different amount of evidence; this is not a promise that every scoped interview returns the legacy full-mood label.

For identical appropriately scoped evidence, the underlying clinical predicates and diagnostic precedence remain unchanged. New workflow states such as `not_requested` describe assessment scope; they are not clinical negatives.

## 2. What is live now

The review covered the active interview, evaluators, conditional branches, completion, progress/modules, reports, persistence/reload, API and frontend consumers, and the existing regression suites.

### Active execution path

1. `backend/karma/app.py:469` starts or resumes the intake; `:566` handles a patient message.
2. `backend/karma/interviewer.py:997` handles the turn through `stream_voice_turn`, despite the historical function name. It records the reply, checks safety, normalizes the current question only, selects the next question and saves progress.
3. `backend/karma/session.py:108` delegates required IDs and next-question selection to the Mood MVP route.
4. `backend/karma/mood_mvp_questions.py:1330` constructs a fixed depression-first route with conditional safety, activation, psychosis and exposure follow-ups. `next_mvp_question` picks the first unanswered item.
5. `backend/karma/mood_rules.py:500` evaluates the episode bundle; `:623` applies the shared diagnostic decision table; `:758` builds the report.
6. `backend/karma/clinical.py:734`, `notes.py` and `packet.py` construct the clinician/patient views and persistence payloads.

The older `routing.py` / `questions.py` system is not selecting questions in this live path. Some types and packet metadata still reference it. Its presence should not be mistaken for an already integrated adaptive planner.

### Couplings the migration must address

- `Session.required_ids`, `next_question_id`, `coverage_pct`, `mvp_complete` and `core_gaps` all assume the fixed route.
- `mood_rules.mood_route_is_complete` imports that route, and `determine_diagnosis` uses its result to resolve incomplete presentations. Routing therefore affects output labels as well as interview order.
- `notes._required`, `_module_rows`, `open_gates`, `is_module_start_qid` and `progress_payload` reconstruct route/module state separately. Module introductions and question counts assume static module membership.
- `build_clinician_cds` computes completeness against the fixed route and always constructs depression/activation sections.
- `clinical.build_clinical_record`, `notes.write_cds_ai_rationale` and `packet.build_doctor_packet` gate explanation availability on Mood MVP completeness.
- `packet.py` also imports old `CORE_REQUIRED` / pathway metadata and derives differential hints directly from answers.
- `Session.answers[qid]` stores one answer per question ID. This cannot independently hold the same exposure question for activation and depression.
- `causality.py` currently derives the health-question scope from B01; reviews are keyed by source, not by source and episode. Correctly unassessed depression exclusions must remain unassessed until separate evidence exists.
- `app.RECORD_CACHE` is keyed by session and turn count. Profile, question-policy and assessment changes require a stronger context key.
- API start/resume currently has no assessment-profile contract. Saved profile data would also need to pass through `notes._record`, `session_from_record` and `db._intake_row`.
- Frontend intake pages consume `done`, `complete`, question/chip payloads, module notifications and progress. The clinician UI assumes the shared `mvp_cds` report. Both must receive the same selected assessment context.

### Verified baseline

- Backend regression suite: **214 tests passed**.
- Frontend checks: **4 evidence-presentation tests and 8 existing intake-notification checks passed**.
- Read-only probe: with the core activation gates known, ten days, marked impairment and two confirmed associated features, removing the remaining associated-feature observations yields `manic_gate_criteria.status == not_met`.

That last result is a migration constraint: the fixed collection order currently supplies these questions before interview closure. The new planner cannot treat a provisional `not_met` from a partial input view as proof that no additional questions are needed. Readiness must be tracked independently of the unchanged raw rule result.

The referenced `schemas/assessment-output.schema.json` was not found in this repository, including ignored/hidden project paths outside dependency/build directories. Exact external schema compliance remains a separate contract check when the authoritative file is available; planning can proceed using an internal additive contract.

## 3. Meaning of an ON/OFF switch

### Requested diagnoses and prerequisite evaluations are different

Expose simple disorder switches, initially as versioned server-side profiles. Resolve supporting evaluations automatically from a static registry.

Examples:

- **Bipolar I ON, Bipolar II/MDD OFF:** assess activation history, the selected manic-period hypothesis, relevant causal exclusions and psychosis relationships, and the mandatory safety path. Do not automatically collect a full depressive interview solely to reproduce an unused depression panel.
- **MDD ON, bipolar diagnoses OFF:** assess depressive evidence and retain activation-history/exclusion checks needed by the existing MDD decision logic. If B01 opens the activation block, supporting mania/hypomania evaluation may still be necessary. Do not run a Bipolar I diagnosis evaluator or return Bipolar I as a completed primary diagnosis when it is OFF. Return the MDD eligibility result and any required broader clinical review.
- **Bipolar II ON:** require depressive and hypomanic assessments plus the existing lifetime-mania safeguard. Turning Bipolar I OFF does not establish the absence of mania.
- **Several diagnoses ON:** share compatible observations and supporting evaluations instead of asking the same scoped question separately for every target.
- **All diagnoses OFF:** reject an empty ordinary diagnostic profile; permit a separately named, explicitly selected safety-only workflow if the product requires it. Never silently fall back to the full mood interview.

Safety remains an infrastructure obligation for every mood profile. Disabling an induced-disorder diagnosis does not disable causal exclusions needed by a primary mood diagnosis. Disabling a schizophrenia-spectrum diagnosis does not remove psychosis-timing questions required for the selected mood assessment.

OFF must mean `not_requested`, not `absent`, `ruled_out`, or `not_met`. Retain any already collected evidence without presenting an inactive disorder as evaluated.

### Diagnosis-only versus episode characterization

A Bipolar I diagnosis-only profile can omit a full depressive assessment when it is not a dependency of that requested conclusion. A future profile that promises current-episode coding may require depression, severity or course evidence. Declare that depth separately; do not claim the shorter core profile establishes every current-episode code.

This migration adds no ICD-10 selection or new severity/specifier rules. Unsupported capabilities and unimplemented diagnoses must fail profile validation rather than appear to be available because their questions exist in the inventory.

### Proposed configuration shape

Illustrative configuration, not implemented code:

```json
{
  "profile_id": "bipolar_i_core_v1",
  "version": 1,
  "enabled_diagnoses": {
    "BIPOLAR_I": true,
    "BIPOLAR_II": false,
    "MDD": false
  },
  "assessment_depth": "diagnosis_only",
  "question_policy": "required_evidence_v1"
}
```

Persist the requested diagnoses, resolved supporting evaluations, profile/version and applicable rule/question-policy versions when a session starts. The backend chooses or authorizes the profile. Patient messages must not be able to change switches or bypass required dependencies.

Existing sessions without this metadata use `legacy_mood_v1`. A changed deployment default affects new sessions only. A resume request with a conflicting profile must be rejected or explicitly start a new intake; it must not reinterpret the existing interview silently.

## 4. Proposed components

Start with ordinary typed functions and a small explicit registry under `backend/karma/assessment/`. Keep the current application and services. No plugin framework, clinical rule DSL, dynamic code loading or separate microservices are needed.

Proposed modules, none created by this document:

- `contracts.py`: assessment context, evaluator result, evidence requirement, planned question and interview-plan types.
- `profiles.py`: validated, versioned sets of requested diagnoses and assessment depth.
- `registry.py`: named evaluators, their prerequisites and supported capabilities; dependency validation and cycle detection.
- `evaluators/episodes.py`: wrappers for the existing mania, hypomania and depressive-episode functions.
- `evaluators/causation.py` and `evaluators/psychosis.py`: adapters around the existing implementations and their scoped evidence/review contracts.
- `diagnoses/bipolar_i.py`, `bipolar_ii.py`, `mdd.py`: scoped disorder evaluation using the existing relevant decision predicates and safeguards.
- `requirements.py`: structured evidence obligations produced alongside evaluator results, sharing the existing criteria definitions/helpers.
- `planner.py`: select an applicable approved question from active obligations.
- `engine.py`: run the requested diagnoses and prerequisite evaluations against one evidence/context snapshot.
- `presentation.py`: preserve the existing API/CDS fields through a compatibility adapter and expose scope explicitly.
- `evidence.py`: scoped views over existing answers, followed by question-instance support where repeated scoped questions are required.

Keep the existing registry, approved question text, chips and normalizer initially. Extract/move implementations only after wrappers and characterization tests exist. Keep compatibility exports in existing modules while callers migrate.

### Evaluator responsibilities

An episode evaluator returns the original clinical result plus structured evidence obligations. It does not select a conversational response or alter patient answers.

A diagnosis evaluator declares the episode/history/exclusion results it needs, and returns its eligibility/provisional result. A scoped engine must not call the full legacy diagnosis table and merely hide unwanted labels afterward: that would still execute disabled diagnosis work and could still demand unrelated questions.

The legacy profile can retain the full legacy selector behind a compatibility strategy. New profiles need explicit requested-diagnosis dispatch with the original applicable predicates and precedence. For multiple enabled diagnoses, retain current precedence among those conclusions. For a concern outside the requested scope, return a review/limitation finding rather than automatically activating another diagnostic engine.

The actual eligibility conditions must be extracted from `determine_diagnosis`, `_episode_bundle`, `_lifetime_mania_status` and the exclusion policies. They must not be inferred solely from a disorder's name or rewritten into a second, slightly different implementation in the planner.

## 5. Structured missing evidence

Do not route by parsing `missing_information` or `unresolved` text. These lists are presentation strings, include clinician-only tasks and contextual caveats, and are not a complete machine contract for every criterion.

Each evidence requirement should identify:

- Stable requirement ID and owning evaluator/criterion.
- Requested diagnoses that require it, including dependency-only use.
- Evidence feature(s), episode/time scope and source constraints.
- Current evidence state and whether the question was already attempted.
- Approved candidate question IDs and conversational prerequisites.
- Whether a patient answer, clinician review or external observation can resolve it.
- Whether it is presently required, conditionally blocked, satisfied, answered-but-unknown, or not applicable.
- Why it remains unresolved and whether another patient question is allowed.

Keep **raw rule result**, **evidence readiness**, and **interview actionability** separate. A rule can have a currently false criterion while unasked supporting inputs remain. A clinician adjudication can remain unresolved after the patient has answered every applicable question.

Examples of existing evidence mappings:

- Activation duration/selection framing: B03; timing: B23; baseline change: B04.
- Activation mood/energy: B05/B16/B07; associated domains: B02/B06/B08/B09/B11/B12/B13.
- Activation severity: B20/B21/B22; clustering: B24; other periods: B25.
- Depression: existing D-domain groups, D19 clustering, D20 duration, D21 timing and F07 impact.
- Exposure/causation: existing SUB/MED/MEDC screens and their conditional follow-ups, with clinician adjudication as a different actor task.
- Psychosis timing: P01/P02/P03 and P05 only on the existing applicable branch.
- Safety: existing D18/SR route and interrupt behavior, independently of depression being a requested diagnosis.

These are mappings to the current implemented rules, not a new clinical catalogue. Preserve grouped-domain counting and the distinction between decreased need for sleep and depressive sleep change.

### Initial collection policy

Release 1 should conservatively collect the declared existing inputs for each active evaluator. Preserve existing proven gates and stable order within those requirements. Do not introduce a new minimum/maximum symptom-count algorithm or automatic early-negative stopping during this migration.

Short-circuit only where the existing gate and new parity tests demonstrate that omitted evidence cannot change the applicable clinical result or mandatory follow-up obligations. The default legacy profile must still ask its original sequence.

Current handling of uncertain associated symptoms and partial criterion inputs must be characterized explicitly. Any desired change to the clinical interpretation of those answers is a separate versioned rule change, not a hidden requirement-planner optimization.

## 6. Next-question behavior

After a response:

1. Preserve the current safety scan/interrupt priority.
2. Normalize the active approved question only, using the existing normalizer.
3. Store its observation and provenance in the active question/period context.
4. Resolve active evaluators from the pinned profile and dependency registry.
5. Reuse the clinical evaluators to refresh findings and structured requirements.
6. Collect patient-actionable obligations for those active evaluations.
7. Apply the existing conditional gates, period anchors, question sequencing and permission state.
8. Deduplicate compatible question instances, select one deterministically and record why it was selected.
9. If no patient-actionable work remains, finish or pause according to workflow state while preserving unresolved clinical findings.

### Selection and stopping rules

- Existing safety work interrupts ordinary work.
- Apply gate/framing prerequisites before symptom details. B03 anchors the selected activation period; its framing cannot be discarded merely because a severity exception could satisfy duration.
- B24 and D19 must follow the relevant symptom discussion. P02/P03 need the existing positive/uncertain experience context. Exposure follow-ups need a selected period and their applicable screen.
- Use a stable, versioned order to break ties. Keep existing order for the legacy profile; do not let model-generated importance scores choose clinical content.
- A shared question is reused only when its feature meaning, period, time window and verification requirements match. Question ID alone is insufficient for deduplication across periods.
- An answered `UNCERTAIN`/`UNSURE` is not an unasked question. Preserve the existing behavior of spending the turn and carrying the uncertainty forward. Existing designated follow-ups can resolve further detail; do not loop over the same question because its evidence remains unknown.
- A clinician-only causal determination creates a review task, not an endless patient question queue.
- `not_requested`, gated-off, declined, not asked, unknown, and answered negative are separate states. Refusal must never provide an exclusion or negative symptom.

Question-selection audit records should contain the evaluator, requirement, requested target/dependency reason, period scope, gate state, priority and question-policy version. Patient-facing explanations should use the approved module language rather than expose suspected diagnoses.

## 7. Scope, storage and shared context

### One plan/context for every consumer

Introduce one assessment context and one interview-plan service. All required IDs, next question, completion, progress, module cards, clinician completeness, explanations and exports must consume them.

Specifically migrate `Session`, `notes._required/_module_rows/open_gates`, clinician CDS completeness, packet metadata and rationale gating together before activating a shorter profile. Leaving one of these on the old route would create phantom missing questions, incorrect completion or unavailable reports.

Keep interview completion separate from diagnostic certainty. An interview can finish with unresolved exclusions or unknown criteria. Existing `done`/`complete` fields need a compatibility mapping; new fields should explain the completion reason without presenting scope-limited coverage as a confidence score.

Filter module membership and introduction counts using active planned questions. Preserve existing first-module and resume notification behavior. D18 may remain required for safety while the depression diagnosis and full depressive module are OFF.

### Evidence and repeated questions

Begin with adapters over current `answers` for legacy sessions. Preserve current raw values, quotes and the one-current-question extraction rule. Add canonical four-state metadata without rewriting historic `UNCERTAIN` values or inventing episode dates.

For the selected activation and depressive periods, use stable session-local context identifiers when the interview actually identifies those periods. Unknown historical links remain unknown; reported other periods stay unassessed under the current minimal history policy.

Before a profile asks the same causal question for two periods, introduce a question-instance key containing the question ID and period scope. New instances become the authoritative data for that profile, with legacy answer dictionaries produced only as derived scoped views. Avoid independently editable duplicate sources of truth.

Use existing JSON storage initially if practical. Explicitly carry new context/instance fields through `notes._record`, `clinician_meta`, `db._intake_row` and `session_from_record`; storing them only at the top level of a file-store record would lose them on the database path.

### Causality scope is a concrete migration dependency

Today the health questions target activation when B01 opens that block. The code correctly leaves separate depressive contributors unresolved. A new MDD profile must not reinterpret those activation answers as depression evidence simply because Bipolar I is OFF.

Two valid initial behaviors are available:

- Preserve that gap and finish with the existing need for depression-specific review.
- After question-instance/scoped-view support is implemented, collect the approved health questions separately for the depressive period and evaluate that evidence in its actual scope.

The second option needs an explicit evidence-scope adapter. Do not change B01 or fake a closed activation history to persuade `evaluate_exclusions` that global answers belong to depression.

Clinician reviews also need source-and-period identity before they can coexist for both periods. Preserve legacy source-keyed review behavior under the legacy adapter. Do not copy or silently rehash a clinician review to make it valid for a different period.

### Versions, resume and caches

Persist profile/version, requested targets, resolved evaluator roles, question policy, clinical rule version and evidence-context format. Unsupported pinned versions must be handled explicitly rather than substituted with the latest global default.

Retain the current causality evidence-hash semantics for existing reviews. Add a separate assessment-context fingerprint for profile, policy, rules, evidence and scope; do not change the old hash to solve an unrelated cache problem.

Use that context fingerprint or assessment-run ID for record/rationale/packet caching. Clinician review changes must invalidate all derived views. Readers must not secretly switch targets or broaden assessment scope.

Legacy records retain the compatibility profile and existing reload behavior initially. Historical rule implementations are not recoverable merely because a record contains a version string; fully frozen historical replay is a separate storage/version-retention capability.

## 8. File-by-file migration responsibilities

- `mood_rules.py`**:** wrap/extract episode predicates first. Add structured requirements/readiness through their owning evaluation layer. Separate requested diagnosis dispatch from report formatting. Preserve exports and characterize route-completion-dependent outcomes.
- `mood_mvp_questions.py`**:** keep question specs/text/chips. Retain the old route as the legacy strategy. Move new target-aware selection into the assessment planner, not into hundreds of new disease checks here.
- `normalizer.py`**:** retain normalized values, chip behavior, quotation binding and uncertain fallbacks. Do not allow the conversational model to set diagnoses, enable modules or credit other question IDs.
- `interviewer.py`**:** replace direct next-question/completion lookups with the selected planning strategy. Keep safety interruption, current-question normalization and text response contracts. Use the active plan for module counts and period framing.
- `session.py`**:** persist pinned context and expose plan-derived methods. Preserve old methods through adapters. Keep current safety dispositions intact during the structural migration.
- `causality.py` **/** `psychosis.py`**:** retain decisions and uncertainty policies. Add scoped adapters and review/task identity where repeated period evidence becomes supported.
- `notes.py`**:** share plan-derived requirements/progress, scope patient cards and rationale context, persist new fields and preserve legacy loads. Remove hardcoded active-route reconstruction incrementally.
- `clinical.py`**:** consume the selected assessment result consistently. Scope headers, evidence and completeness. Do not rebuild the global diagnosis table behind a profile-specific report.
- `packet.py`**:** use selected-plan order and scope; replace old `CORE_REQUIRED`/pathway metadata for new profiles. Mark supporting evaluations separately from requested diagnoses and avoid disabled-diagnosis claims in hints.
- `app.py`**:** authorize profile selection at intake creation, preserve it on resume, scope review/report endpoints, and update cache identity. A response filter alone is not scoped evaluation.
- `db.py`**:** round-trip profile/context, question instances and scoped reviews using the selected storage format. Test real file persistence and the database-row adapter independently.
- `lib/api.js` **/ patient pages / module components:** carry a server-approved profile choice if exposed, consume selected-plan progress and preserve existing notification behavior. Do not make browser state authoritative for clinical switches.
- `RecordContext.jsx` **/ clinician pages / summaries:** preserve compatibility fields while hiding irrelevant diagnosis panels or marking them not requested. Internal supporting episode evidence may be shown with its actual role. Apply the same scope in record, header, packets, journal and clinician-assistant context.
- `routing.py` **/** `questions.py`**:** do not activate the old router accidentally or delete these modules during the first extraction. Retire remaining metadata dependencies only after their consumers and tests migrate.

## 9. Staged implementation plan

### Stage 0 — Characterize and freeze the current behavior

Capture the current worktree/rule version and existing tests. Add reference fixtures for full and partial inputs, transcript replays, conditional routes, progress, snapshots/reload and report fields. Preserve current known clinical behavior even where a later clinical change may be desirable.

Acceptance: the baseline 214 tests and frontend checks pass; fixtures cover route-dependent label resolution and no clinical change is mixed into extraction work.

### Stage 1 — Introduce evaluator wrappers and contracts

Add the episode, causation and psychosis wrappers. Return existing results plus typed structured obligations and readiness. Keep the live next-question function unchanged. Use the current implementations as the comparison oracle.

Acceptance: raw evaluator outputs match current functions across supported fixtures; adding requirements does not mutate answers, stale reviews, labels or generated narratives. Explicit negatives/unknown/unasked states remain distinct.

### Stage 2 — Add the registry and pinned profiles

Implement profile validation and dependency resolution. Initially only the legacy profile is enabled for live sessions. Add requested/dependency roles and persist context through both storage paths and resume.

Acceptance: old sessions use the legacy profile; new defaults cannot alter resumed sessions; unknown targets/cycles/unavailable capabilities are rejected; patient turns cannot change switches.

### Stage 3 — Introduce a shared plan service in legacy mode

Provide one plan object for Session, required IDs, progress/modules, completeness and report availability. Its legacy strategy delegates to the existing route/order. Replace duplicated route reconstruction across consumers while preserving payloads.

Acceptance: the same transcript asks the same questions in the same order, including safety, B01, D21, P01/P03 and exposure branches. Module notifications, points, counts and resume behavior remain consistent. Existing packets/rationale remain available at the same point.

### Stage 4 — Build the evidence planner in shadow mode

Compute active requirements and candidate questions without affecting the live interview. Record selection reasons. Check conversational prerequisites, unknown-answer handling, patient versus clinician tasks and deterministic tie-breaking.

Acceptance: for the legacy profile, planned questions and completion match the legacy strategy. A partial `not_met` never closes a required input path. Shadow execution does not ask questions, call extra language models, overwrite reviews or alter assessment results.

### Stage 5 — Extract scoped diagnosis execution and period views

Build explicit requested-diagnosis runners from the existing decision conditions. Ensure that inactive diagnosis evaluators do not execute. Add stable activation/depression views and question-instance/scoped-causality support where required. Preserve the legacy selector strategy and old review/hash semantics.

Acceptance: the same complete scoped evidence preserves its clinical predicates; dependency-only episode evaluation is identifiable; an inactive diagnosis is never asserted or ruled out. Current-period evidence does not clear a different period. Unsupported multi-episode history remains a review gap.

### Stage 6 — Activate selected profiles across the complete flow

Enable Bipolar I core first. Activate MDD-only, Bipolar II and combined profiles after their history/exclusion/scope obligations pass the acceptance matrix. Update the clinician and patient views alongside backend selection, not afterward.

Acceptance: questions outside the resolved dependency set are absent; required supporting questions remain; shorter interviews can complete and produce coherent scoped reports. No dependency or disabled panel generates phantom incompleteness. Existing affirmative mania and causal-hold behavior is retained.

### Stage 7 — Roll out and simplify

Retain the legacy profile as an explicit rollback option for new sessions. Keep active session profiles pinned. Roll out by approved cohort/profile, inspect route and output differences, and only then make a new profile the default. A staff switch UI can select validated profiles after server-side behavior is stable.

Remove compatibility code and inactive legacy dependencies only after no live consumer relies on them. A later optimization can reduce unnecessary questions further, with its own version and proof that omitted evidence does not change clinical conclusions or required review obligations.

## 10. Required acceptance and regression tests

### Clinical behavior preservation

- Existing mania, baseline, clustering, duration/severity exception and irritable-only thresholds.
- Explicit negative severity for hypomania; unknown severity cannot establish it or clear lifetime mania.
- Depression grouped domains, duration, timing and impairment behavior.
- B25 unassessed history and current-versus-historical psychosis distinctions.
- Exposure versus causation, clinician adjudication, stale-review invalidation and period scope.
- Full legacy decision-table precedence, incomplete-to-completed route behavior and safety overrides.

### Profile and execution matrix

- Bipolar I only, Bipolar II only, MDD only, every pair and all three requested diagnoses: all seven nonempty combinations.
- Empty ordinary profile rejected; explicit safety-only mode separately exercised if supported.
- Unknown/unimplemented diagnoses, invalid versions and dependency cycles rejected.
- Instrument call counts: OFF diagnosis evaluators are not executed, rather than merely absent from the response.
- Supporting mania/hypomania checks remain available for MDD/Bipolar II when required; their corresponding diagnosis targets remain not requested.
- OFF diagnoses are never reported as absent or excluded; concern outside scope yields a limitation/review result without silent scope expansion.

### Evidence planning and intake

- Only requirements of the active dependency closure generate questions.
- Existing negative gates skip their children; uncertainty opens the existing designated follow-ups without indefinite repetition.
- Critical framing/clustering/experience prerequisites are respected.
- Partial associated-feature evidence cannot terminate a required evaluation solely on a temporary `not_met`.
- Compatible shared requirements produce one question instance; different episode scopes do not collapse.
- B03, D20 and M03 retain their distinct duration meanings.
- Patient-inaccessible clinician tasks preserve uncertainty and allow appropriate interview closure.
- Same evidence/profile/policy gives the same next-question choice and selection reason.

### Integration, persistence and user experience

- Active plan, required IDs, progress, module cards, intro counts and current question agree after every answer.
- A smaller profile can finish without answering the full fixed mood route; explanation generation uses that selected completion contract.
- Mid-interview resume retains profile/version, question, scope, unknown answers and review validity after both file-store and database-row round trips.
- Repeated source questions and clinician decisions for activation/depression remain independent.
- Record, header, patient journal, packet, evidence and rationale share assessment scope and context; no disabled diagnosis leaks through an old helper.
- Caches and narratives invalidate when evidence/review context changes, without changing the original evidence hash format silently.
- Existing one-question-only extraction, deterministic chips, outage fallbacks and Demy first-module/resume tests continue to pass.
- Safety interrupt/resume/urgent-stop behavior is exercised under every supported profile and cannot be disabled by disorder switches.

Run the complete backend suite, all frontend checks and production build after meaningful integration changes. Add transcript replay and API tests for new profiles; unit tests of dependency sets alone are insufficient.

## 11. Explicitly separate follow-on work

This migration creates configurable evaluation and evidence-driven collection. It does not silently complete the wider clinical handoff. The following remain separately scoped work:

- New or revised diagnostic criteria, threshold/uncertainty policies or a different WHO/DSM criteria interpretation.
- ICD-10 coding, complete current-episode severity, mixed/remission/specifier assessment and their optional continuation questions.
- Full reconstruction of multiple historical activation/depressive episodes.
- A new acute-risk disposition or notification/acknowledgment protocol; first preserve existing behavior.
- Independent clinician-assessment-before-AI-reveal controls and study evaluation endpoints.
- Full immutable assessment/review history and execution of archived historical engine versions.
- New induced, adjustment, other-specified, psychosis or non-mood disorder engines.

Those features can later use the same registry and evidence contracts. Inventory presence alone must not mark them supported.

## 12. Completion criteria for this migration

The migration is complete when an authorized profile controls actual diagnosis execution and patient question selection; dependency requirements remain intact; all consumers share the same plan; unknown, unasked and not-requested remain distinct; saved sessions resume in the same context; the legacy profile remains behaviorally compatible; and the full clinical/integration/regression tests pass.

Recommended first implementation unit: **typed evaluator wrappers and structured requirements, with the existing route still active**. That establishes the contract the switches and planner need while keeping the current clinical logic directly testable against its original implementations.
