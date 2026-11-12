# Karma AI Bipolar I implementation plan

Prepared 3 November 2026, based on the supplied v0.1.0 reference and the [repository assessment](/Users/home/Desktop/mental-health-ai-1/docs/reviews/2026-11-03-karma-bipolar-I-assessment.md). This is an implementation plan; the proposed work has not been implemented or clinically validated.

## Outcome and delivery boundaries

The first working demonstration must take approved synthetic patient interviews through structured evidence, episode criteria, exclusions, provisional diagnosis and ICD-10 coding, ranked alternatives, inspectable explanation, separate safety disposition, and persisted clinician validation. It must support all ten requested scenarios and all four review decisions. A result is also valid when it explicitly withholds a diagnosis or code for insufficient evidence or a causal hold; it must explain why.

The 500-patient study is a separate release gate. Its initial AI and clinician assessments must be independently completed and frozen before authorized AI reveal. Review/correction after reveal must remain separate from the original study comparator. Future diagnostic modules reuse this architecture and each receives its own clinical rules and validation endpoint.

Retain Next.js, FastAPI, authentication, transcripts, existing interview infrastructure and clinician console. Use one authoritative diagnostic engine inside FastAPI, preferably a Python implementation of the approved reference semantics, with the supplied JS package retained as a comparator. The final specification governs documented differences; parity does not mean reproducing defects in either implementation.

Planning target: **15 working days for the first complete demonstration**, with **20 working days as a planning allowance** where one backend engineer also owns migrations and operational safety integration. Assume one backend engineer, one frontend engineer, part-time QA and an available clinical lead. Study tooling is a further **2–4 working weeks after protocol approval**. These are effort-based estimates from kickoff, not calendar commitments. Clinical decisions, named staffing and availability of an escalation recipient/channel are dependencies.

## Step 1 — Preserve the baseline and make requirements testable

**Owner:** engineering lead + QA. **Window:** day 1. **Dependency:** none.

- Register the received ZIP, checksum, version and original eight tests as the reference baseline. Confirm the eight tests passed in this environment; retain current backend/build results and the 18 comparison probes.
- Keep new work isolated from the existing untracked exports and demo documents. Preserve current application behavior behind a versioned integration boundary while the new assessment contract is developed.
- Create requirement IDs linking each sender requirement to its evidence fields, rule decision, API output, screen, test and accountable person. Distinguish original eight tests from new acceptance coverage.
- Assign actual people to the roles below. Record the six requested response items: architecture, supported fields, gaps, owners, timeline and clinical decisions. A receipt/test acknowledgment can be drafted here; sending it requires the user's instruction.

**Exit check:** a reviewer can identify the implementation owner and eventual acceptance evidence for every requirement. The original reference is runnable without external packages. Existing checks are recorded as engineering evidence, with no diagnostic accuracy claim.

## Step 2 — Approve the clinical decision table before changing semantics

**Owner:** clinical lead/PI accountable; backend engineer implements the specification. **Window:** days 1–2. **Dependency:** step 1.

Resolve and version these decisions:

- Baseline change and temporal clustering within a distinct episode; lifetime versus current episode identification.
- Normal duration threshold and the exact hospitalization/psychosis exceptions. The platform and reference disagree on short-duration psychosis.
- Irritable-only threshold when elevated mood is explicitly absent versus unknown; treatment of partially assessed associated features.
- Possible exposure versus likely substance/medication causation; medical causation; uncertain exclusion policy and required timing questions.
- Psychosis outside mood episodes: required discriminators, differential priority and whether the primary conclusion is held.
- Deployment coding profile/version; current episode/severity/remission/mixed rules; when code selection must be withheld. Do not trust a supplied currentEpisode label without evidence.
- Safety triggers, classifier-failure behavior, urgent pause, responsible clinician, response window, after-hours cover, acknowledgment and authority to resume. Resolve the SR13 override conflict explicitly.
- Patient disclosure and the approved first-demo subset of optional severity/specifier questions. A continuation prompt without actual questions does not satisfy the requested option.

**Exit check:** the clinical lead approves expected outcomes for the ten scenarios and boundary cases. Unresolved rule decisions block only the affected implementation; schema, persistence, UI scaffolding and unrelated work continue. No engineer silently chooses a diagnostic policy from conflicting code.

## Step 3 — Define strict contracts for the five independent responsibilities

**Owner:** backend engineer; frontend and QA review. **Window:** days 1–3. **Dependency:** step 1; finalized rule fields depend on step 2.

Define input/output schemas and typed service models for:

1. **Interview:** session/turn IDs, approved question ID/version, response and clinical episode being discussed.
2. **Evidence:** evidence ID, feature, explicit `present | absent | unknown | not_asked` state, typed value where applicable, quote or clinician observation, source turn/actor, episode ID, clinical time window, recording time, extraction model/prompt/version and unresolved conflict links.
3. **Assessment:** schema/engine/coding versions, criteria and thresholds, exclusions, provisional status/diagnosis, ICD-10 code or a reason withheld, supporting/contradictory/missing evidence, ranked differentials and next discriminators, and an inspectable rule trace referencing evidence IDs.
4. **Safety:** detection success/error state, structured triggers, urgency, disposition, responder and escalation lifecycle; linked to the assessment but stored separately.
5. **Clinician validation:** immutable AI assessment ID, clinician identity/role, confirm/correct/reject/defer, rationale, typed corrected fields/diagnosis/code and timestamp.

Represent criterion results as met/not met/indeterminate or an equivalent explicit vocabulary; missing data must never become a failed negative criterion without explanation. Preserve refusal and extraction failure reasons separately from clinical absence. Evidence completeness and diagnostic confidence must not share an ambiguous percentage field.

**Exit check:** schemas reject invalid values and incomplete reasoning payloads. All required output fields are present even when represented by an explicit empty collection, unknown state or withholding reason. Both frontend and backend use the same definitions.

## Step 4 — Add episode-aware storage and immutable assessment runs

**Owner:** backend/platform engineer. **Window:** days 3–5, then integration through day 10. **Dependency:** step 3.

- Add episode/evidence records, immutable assessment runs, safety events and append-only clinician review events alongside existing intakes/transcripts.
- Keep evidence revisions and conflicting statements; do not overwrite the original observation when a patient or clinician corrects it.
- Freeze normalized evidence and diagnostic output with input hash, engine/schema/coding versions and extraction/model/prompt metadata. Rule replay operates on this frozen evidence; rerunning an LLM is a different experiment.
- Add safe migrations and legacy adapters. Historical fields that were never recorded remain unknown/not asked; do not fabricate episode IDs with asserted clinical timing or invent model versions.
- Extend the local demo store to the same semantics or explicitly restrict it to development. Test the target Postgres path separately; local-file success cannot prove database persistence.

**Exit check:** a new assessment/review never edits a previous run; restart/reload preserves original evidence, AI result, safety events and each review decision. Failed writes are surfaced. Retry/idempotency prevents duplicated final assessments, reviews or escalation delivery.

## Step 5 — Correct the deterministic episode and uncertainty behavior

**Owner:** backend/clinical-engine engineer; clinical lead approves expected results. **Window:** days 3–6. **Dependencies:** steps 2–3; can use in-memory fixtures before step 4 finishes.

- Require the approved baseline-change evidence in the mania criterion calculation.
- Preserve unknown/not-asked through feature mapping, symptom counts, criterion status, checklists and the depression evidence matrix.
- Implement the approved duration, hospitalization and psychosis policy and the elevated-versus-irritable-only threshold.
- Apply substance, medication and medical exclusions with explicit statuses. Distinguish a blocked primary diagnosis from unresolved exclusions and from a negative episode assessment.
- Prevent symptoms belonging to different episodes from being combined to meet one episode's criteria.
- Keep all diagnosis selection deterministic. The explanation model cannot add a feature, clear an exclusion or choose a code.

**Exit check:** reference positive tests plus negative/missing boundaries pass under the signed specification. Every intentional change from the supplied JS or existing tests is documented with clinical approval; regression tests assert clinically meaningful behavior.

## Step 6 — Complete independent safety handling before patient demonstration

**Owner:** backend/platform engineer + frontend engineer; clinical safety lead accountable. **Window:** days 3–8. **Dependencies:** safety policy from step 2 and contract from step 3; persistence depends on step 4.

- Combine per-turn detection with deterministic handling of structured risk answers. Cover the approved suicidality, inability-to-stay-safe, agitation/danger and other urgent-safety inputs.
- Store scanner outage/invalid-output/timeout as a detection failure; execute the approved fallback. Do not silently label failure as no risk.
- Apply urgent disposition as soon as its criteria are satisfied; SR13 must not independently clear stronger triggers unless the approved protocol explicitly authorizes that behavior.
- Preserve the diagnostic evidence/result independently while pausing the routine interview. An interrupted assessment may be incomplete; its diagnostic status and safety status remain different fields.
- Persist escalation, route it to an authorized responder, and record delivery, acknowledgment and resolution. Show patient-facing delivery claims only when supported by the actual lifecycle state.
- Use the same safety object for the interview, safety page, caseload and clinician record. Authorize and audit any resumption.

**Exit check:** an urgent synthetic case pauses immediately, preserves its diagnostic result/status, reaches a test responder and records acknowledgment. Test provider failure, unavailable recipient, duplicate retries, contradictory answers and SR13 continuation. No real patient demo precedes this gate.

## Step 7 — Extend the interview and verify evidence extraction

**Owner:** backend engineer + frontend engineer; clinical lead approves wording. **Window:** days 4–8. **Dependencies:** steps 2–3; step 6 before patient-facing acceptance.

- Reuse approved single-question routing; add explicit episode framing, baseline/timing clarification, causal timelines, and psychosis outside mood episodes.
- Support clarification when information is missing or contradictory. Retain the earlier response and resolution, not just the latest value.
- Bind quotes to exact source turns. A response mentioning an unasked feature may create a separately flagged candidate observation if that capability is approved; it must not silently count as a confirmed answer.
- Show progress in terms of coverage without equating completed questions to diagnostic certainty. Permit incomplete completion with explicit reasons where the workflow allows it.
- Build clinician-authored transcript fixtures and expected extraction labels. Test real configured model extraction against those fixtures separately from deterministic engine tests; reserve held-out examples for acceptance.

**Exit check:** the demonstration starts from interview responses, shows their normalized evidence, preserves uncertainty/time windows and cites actual quotes. A prefilled feature fixture alone cannot pass this step.

## Step 8 — Add provisional diagnosis, codes, differentials and real continuation

**Owner:** backend/clinical-engine engineer + frontend engineer. **Window:** days 6–9. **Dependencies:** steps 2, 3 and 5; step 7 supplies the new evidence.

- Produce the best-fit provisional diagnosis or explicit hold/insufficient-evidence status from assessed episodes and exclusions.
- Apply the approved versioned ICD-10 profile. Unknown current psychosis/severity/current episode cannot be silently treated as absent or assigned a more specific code than evidence supports.
- Produce ranked alternatives with the evidence for/against each and the next question that would distinguish them. Alternative diagnoses that are not yet implemented are labelled considerations, not falsely presented as criteria-confirmed diagnoses.
- Generate supporting, contradictory and missing evidence collections for both the primary formulation and relevant alternatives.
- Implement the optional severity/specifier continuation end to end: offer → accept/decline → approved follow-up questions → evidence → updated assessment when supported. Keep refusal; infer no unasked severity or specifier. Full later catalogs remain separately scoped.

**Exit check:** every case returns a diagnosis/status, code or explicit withholding reason, visible coding profile, ranked alternatives where applicable, and linked reasoning. Acceptance and decline of continuation are persisted and demonstrated. No hard-coded current episode is injected just to obtain a code.

## Step 9 — Expose one complete assessment API and reasoning view

**Owner:** backend + frontend engineers. **Window:** days 6–10. **Dependencies:** step 3 contract; steps 4–8 provide results.

- Add an authorized API for versioned evidence, criteria, exclusions, diagnostic result, coding, alternatives, safety, continuation and review state.
- Keep API compatibility for existing views while adopting the new contract. Make assessment version/run identity visible to the clinician.
- Build the clinician reasoning view: quotation → evidence state/time/episode → criterion/threshold/exception → exclusion → diagnosis/code or hold → alternatives → missing discriminators.
- Display deterministic reasoning even if an optional narrative model fails. Any generated narrative must be constrained to the frozen result and supported quotes.
- Ensure incomplete cases remain inspectable. Do not hide the reasoning trail until 100% interview completion.

**Exit check:** a clinician can inspect every requested output field and its source without relying on an LLM paragraph. UI and JSON agree on uncertainty, exclusions and safety. Assigned-user permissions are exercised through the real API.

## Step 10 — Complete persistent clinician validation and audit

**Owner:** backend + frontend engineers. **Window:** days 8–11. **Dependencies:** steps 3–4 and 9.

- Implement confirm/correct/reject/defer consistently across API and UI; map legacy modify explicitly to correct.
- Capture coded replacement diagnosis, field-level corrections, rationale, clinician identity/role and timestamps. Defer records unresolved questions and follow-up disposition.
- Link each decision to the exact immutable AI assessment reviewed. A correction creates an amendment/new assessed state and leaves the original AI output intact.
- Add an audit view showing evidence, model/prompt, rule, coding and schema versions, safety events and review history.
- Test correction/rejection/defer without treating them as a confirmed AI diagnosis; test successive reviews without overwriting history.

**Exit check:** all four actions survive restart and Postgres reload, the original AI result remains unchanged, and the reviewer can reconstruct who changed what and why.

## Step 11 — Verify the full acceptance matrix

**Owner:** QA accountable, backend/frontend fix failures, clinical lead approves case expectations. **Window:** fixture design starts day 2; integration days 10–13. **Dependencies:** steps 5–10.

For each of the ten required cases, execute four levels: (a) approved evidence fixture, (b) interview transcript/extraction, (c) authenticated API + target-database persistence/reload, and (d) patient/clinician UI workflow. Retain expected and observed results with versioned artifacts.

Required cases:

1. Clear lifetime manic episode, with current episode separately established or unknown.
2. Short-duration activation without hospitalization or psychosis.
3. Short-duration mania with hospitalization.
4. Irritable-only presentation: both passing and failing feature-count boundaries.
5. Substance-related and medication-related activation as separate subcases.
6. Possible medical-condition causation.
7. Psychosis outside mood episodes with the approved differential/hold policy.
8. Current suicidality with immediate escalation; add intent/plan despite SR13 able-to-stay-safe and classifier outage subcases.
9. Incomplete and contradictory information as separate subcases, including baseline denied/unknown, uncertain current psychosis, conflicting duration and evidence from different episodes.
10. Clinician confirm/correct/reject, plus the package's defer requirement and repeated-review history.

Every case must show: structured evidence; criteria/rules applied; provisional diagnosis/status; code/profile or reason withheld; supporting evidence; contradictory evidence; missing information; ranked differential; safety status; clinician-review state/action. An empty collection is acceptable only when no item applies and it is distinguishable from an unimplemented field.

Also verify unknown/not_asked values, declined continuation, severity exceptions, provider failures, restart/retry/idempotency, schema validation, evidence visibility, permission boundaries and deterministic replay. Keep current backend regression checks; change expected outcomes only for approved semantic changes. Add a project-level test command/CI workflow rather than leaving critical checks as manual commands.

**Exit check:** all ten pathways and required subcases pass; no diagnosis/code appears without a trace; no unresolved critical safety or evidence-state defect remains. Passing unit tests alone is insufficient.

## Step 12 — Conduct the first working review and return the requested handoff

**Owner:** engineering lead + clinical lead/PI. **Window:** days 13–15; up to day 20 if integration contingency is used. **Dependency:** step 11.

- Use a development/staging environment and approved synthetic cases. Show both a selectable fixture inspection mode and actual interview-to-evidence interaction.
- For each case, demonstrate the full trace, safety behavior, persisted result, clinician action and reload; show code withholding and uncertainty honestly.
- Provide the architecture, current support/gaps, named owners, timeline and remaining clinical decisions as the six requested handoff items. Include attachment receipt, the original 8/8 test result, expanded checks, version identifiers and evidence links.
- Log clinical acceptance/corrections by requirement ID and resolve failures. Keep demonstration acceptance distinct from production or study authorization.

**Exit check:** clinical/product reviewers can reproduce the demonstration and sign off the Bipolar I slice against the original requirements. Unresolved clinical-policy items are visible and block the affected acceptance cases.

## Step 13 — Implement the independent 500-patient study workflow

**Owner:** study PI + statistician/data lead accountable; backend/frontend/QA implement. **Window:** define protocol in days 1–3; implementation/readiness typically another 2–4 working weeks after protocol approval. **Dependencies:** step 3 for contracts; step 12 for the accepted slice; study/ethics/data approvals before enrollment where applicable.

- Persist separate study enrollment, frozen AI assessments, independent clinician assessments, reveal events and post-reveal review/adjudication. The AI result must not incorporate the clinician comparator before freezing.
- Require independent clinician submission and lock before revealing AI results. Remove AI prefill and enforce visibility on the server across record, caseload, headers, packet/export, journal summaries, derived labels and other study-visible surfaces. Provide a neutral study view of permitted information.
- Keep safety routing active during blinding. The PI must define safety-critical disclosure and any break-blind procedure; audit exceptions and their effect on evaluation eligibility. Never withhold urgent safety handling to preserve blinding.
- Prespecify separate endpoints for depression, Bipolar I, Bipolar II, suicidality, severity and later modules, including reference standards, time windows, indeterminate/deferred cases, missingness, adjudication and analysis denominators. The statistician determines endpoint-specific metrics, uncertainty reporting and whether the 500-person sample supplies enough cases for each endpoint.
- Version/lock study rules and prompts, export linked but distinct AI/clinician outcomes, and prevent post-reveal corrections from replacing the original comparator or being scored as original AI performance.
- Pilot the workflow on approved synthetic/non-enrollment exercises, verify permission/reveal controls and export reconciliation, then obtain study-readiness acceptance before enrolling the planned cohort.

**Exit check:** a clinician cannot retrieve the AI result before permitted reveal; both original assessments remain immutable; safety disclosure exceptions are auditable; endpoint-specific exports reconcile to the underlying records. No overall mental-health accuracy figure is produced.

## Step 14 — Extend the architecture module by module

**Owner:** clinical lead + relevant engineering owners; QA/data lead owns separate validation. **Window:** subsequent milestones after the Bipolar I foundation is accepted; dates estimated per module.

Proposed dependency order:

1. Shared hypomanic and major-depressive episode rules, then Bipolar II: explicit lifetime mania exclusion and independently established hypomanic and depressive episode evidence. Bipolar II cannot pass acceptance until both episode components are approved and verified.
2. Major depressive disorder: positive episode criteria, recurrence/course and bipolar exclusions.
3. Substance/medication-induced and medical-condition mood disorders: expand causal holds into approved positive diagnostic pathways.
4. Other specified/unspecified bipolar and depressive disorders: document the exact reason criteria are not fully met; do not use them as catch-all labels.
5. Adjustment disorder: implement positive approved criteria and exclusions.
6. Full episode severity/course and DSM-5 specifier catalog, beyond the first-demo approved continuation subset.
7. QIDS-SR and YMRS: instrument-specific collection, licensed/approved wording where needed, time windows, scoring, missing-item rules and separate validation; scales do not replace diagnostic criteria.

**Exit check for every module:** approved criteria and coding, evidence contract, deterministic rules, safety compatibility, explainable UI, clinician review, clinical fixtures and its own validation endpoint. Existing MDD/Bipolar II screening labels are not represented as validated modules merely because they already appear in the current engine.

## Milestone gates and critical path

- **Gate A — contract ready (day 3):** clinical policies, strict schemas, named owners and expected case outcomes approved. Critical path: decisions → evidence/episode model → engine/coding → complete API → integrated cases.
- **Gate B — first working review (target day 15; allowance day 20):** all ten cases, inspectable reasoning, real extraction, optional continuation, independent safety and persistent four-action clinician validation work together. Safety and persistence are parallel dependencies, not follow-up polish.
- **Gate C — study ready (separate milestone):** independent assessments, server reveal controls, frozen outputs, audited safety exceptions, approved protocol and endpoint-specific exports verified.
- **Gate D — each later module:** distinct implementation and clinical/validation acceptance; no single approval covers the entire mental-health platform.

The immediate next engineering task is the requirement/decision register and strict evidence/assessment contracts. Baseline-change and uncertainty fixes should follow with approved regression cases while the safety policy is resolved. The first patient/clinician demonstration should wait until the safety and traceability gates pass.
