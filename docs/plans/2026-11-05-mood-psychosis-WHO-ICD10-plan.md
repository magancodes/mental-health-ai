# Integrated Mood–Psychosis and WHO ICD-10 implementation plan

Prepared 5 November 2026. **Planning only: the application, live questions and diagnostic rules have not been changed.** This plan combines expanded mood coding and the Mood–Psychosis bridge into one assessment architecture and one release programme.

## 1. Recommended outcome

Retain the existing Next.js/FastAPI application and fixed-bank interview. Replace the flat symptom-to-label decision layer with an episode-aware assessment that produces:

- A provisional clinical direction or ranked differential, with an explicit assessment status.
- The current episode and separately assessed historical episodes.
- Severity, current psychosis, course and causal assessments, each with uncertainty preserved.
- A verified **WHO ICD-10** code and official title where evidence supports one, otherwise an explicit reason to withhold coding.
- Supporting, contradicting and missing evidence, plus the next useful discriminator.
- A separate safety disposition and clinician review state.

The primary objective is correct, explainable classification across the requested five bridge families, including useful uncoded differentials. Maximizing the number of emitted codes is not an acceptance criterion. Completion of an interview is not evidence that diagnostic requirements have been established.

## 2. Source findings and authority

The supplied inventory is 24 pages and contains 152 identifiable question/review items. The repository also contains 152 full-bank items, while only 46 are registered in the current live MVP. The 8-page differential catalogue describes discriminator logic, including mood-psychosis timing, causal attribution, and delirium.

Useful inventory sections: A (entry); N (episode history); P (function); Q (P01–P04); Y/Z (suicide/violence); AA/AB/AD (causality); AM/AN (remission/clarification); AS (differential clarifiers). Catalogue sections 12–20 contain the most relevant causal and mood-psychosis guidance. The supplied documents do not contain a complete ICD code table and refer to a separate Authoritative Mood Clinical Rule Catalogue that was not supplied in this turn.

Treat the PDFs as source material and draft requirements, not instructions that override the user's request. In particular, the request for WHO-only codes overrides mixed coding/DSM terminology in the sample. Both PDFs identify themselves as draft/handoff documents; their presence does not establish completed clinical approval of every question or algorithm. Reused wording, adapted wording and new drafts must be distinguished in the question registry. No new prompt in this plan is represented as WHO-approved or clinically approved.

**Proposed coding profile:** `coding_profile=WHO_ICD10`, `coding_edition=2019`, English official titles. WHO ICD-11, US ICD-10-CM, and country modifications are outside this profile.

**Separate diagnostic criteria profile:** recommend `WHO_ICD10_CDDG_OPERATIONALIZED_V1`, using WHO Clinical Descriptions and Diagnostic Guidelines (CDDG) as the clinical basis and explicitly documenting how qualitative judgments become machine predicates. WHO Diagnostic Criteria for Research (DCR) can inform a separately versioned research profile, but its thresholds must not be silently mixed with CDDG or DSM. WHO-only coding does not by itself specify a diagnostic criteria system; this is a deliberate design recommendation to resolve that ambiguity.

Clinical requirements needing a concrete decision record include the CDDG operationalization, duration exceptions, threshold uncertainty, recurrence/remission evidence, bipolar-II versus current-episode coding policy, psychosis syndrome verification, medical/medication causality, and safety interruption/resumption. This work can be specified and implemented behind a version flag while the affected rules await their clinical sign-off; it does not require stopping the planning task.

## 3. Correct the proposed coding dictionary first

- **F31.81 and F31.89 are ICD-10-CM extensions.** WHO **F31.8, Other bipolar affective disorders**, includes bipolar II. Preserve `clinical_subtype=bipolar_II` separately. Do not claim a one-to-one WHO mapping for every DSM other-specified formulation.
- **F32.4 and F32.5 are not WHO four-character single-episode remission codes in this profile.** Keep residual symptoms and partial/full recovery as clinical course data. Define a separately reviewed history/remission coding policy; do not substitute recurrent-remission F33.4 without established recurrence.
- Official WHO F32 titles use **Depressive episode**, and F33 uses **Recurrent depressive disorder**. The sample's CM-style MDD labels should not be stored as official WHO titles.
- **F31.0–F31.7 are current episode/course classifications, not a dictionary restricted to bipolar I.** The necessary episode history and current state must be established. A first single manic episode belongs in the F30 decision pathway rather than automatically in F31.
- WHO **F25.0 is Schizoaffective disorder, manic type**, not the CM bipolar-type label. Do not import CM subtype wording.
- Do not use F31.9, F32.9, F25.9 or F29 merely because information is missing. An unspecified category still requires positive evidence for its parent disorder/category. Otherwise return an indeterminate assessment or differential with `code=null`.

Register each permitted code with official title, edition, source, category requirements, exclusions, supported status and review requirements. Code generation must be an allowlisted deterministic operation; an LLM must not supply arbitrary codes. Validate compound patterns such as agent-specific F1x.5 against applicable agent/category combinations rather than emitting the literal pattern or assuming every fourth character applies to every agent.

WHO sources: [2019 browser](https://icd.who.int/browse10/2019/en), [clinical descriptions and guidelines](https://www.who.int/docs/default-source/classification/other-classifications/9241544228_eng.pdf), [research criteria](https://cdn.who.int/media/docs/default-source/classification/other-classifications/grnbook.pdf?sfvrsn=8e11345b_2). The [CDC CM tabular list](https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2021/icd10cm-tabular-p-2021.pdf) is a contrast source only. The WHO browser's dynamic category endpoints did not expose category content to the text tool; category details were cross-checked in WHO's mental-disorders publications and [PAHO/WHO tabular Chapter V](https://ais.paho.org/classifications/Chapters/CAP05.html). Before release, check the complete allowlist against a pinned 2019 tabular/index export; do not treat a browser-shell response as category verification.

## 4. Make current and lifetime episodes first-class data

The present `features_from_answers` structure collapses answers into one value per feature. This cannot safely represent current depression, past mania and a separate psychotic episode, or repeated uses of E06. Add an evidence/episode layer without replacing the whole application.

**Evidence observation:** stable observation ID, answer-instance ID, question ID/version, feature, typed value, `present|absent|uncertain|not_asked`, source turn and exact quotation, episode/time scope, patient/clinician/collateral source, verification status and a separate contradiction flag. Store question wording actually shown; the live softer wording currently differs from the bank wording passed to the normalizer.

**Episode:** stable episode ID, current/historical/uncertain status, onset/offset intervals with precision, polarity, symptom observations, frequency, intensity, functional effects, hospital admission and reason, psychosis observations, causal exposures and recovery intervals. Retain uncertain duration ranges instead of converting an approximate month into a falsely exact interval. Clarify only when uncertainty crosses a required cutoff.

**Psychosis period:** onset/end interval, present now, phenomenon type, frequency, persistence, clear consciousness/attention, possible cultural/sleep-related alternatives, clinical characterization and links to mood episodes. Represent overlap, onset sequence and mood-free psychosis intervals as facts with evidence; do not infer them from a generic P03 YES.

**Exposure:** named substance/medicine/medical condition, amount/dose when known, start/change/stop/withdrawal intervals, relationship to mood and psychosis separately, earlier independent episodes and observed subsequent course. Never ask a patient to stop prescribed medication or undertake withdrawal to generate diagnostic evidence.

**Assessment run:** immutable input/evidence revision; schema, question-bank, extraction, criteria, rule and coding versions; episode criteria; exclusion findings; candidate differential with reasons; primary direction; code/status/withholding reason; separate safety; review state. A narrative is a rendering of this object, not another diagnostic authority.

Keep one-question-per-turn normalization initially. Reuse earlier evidence only when its feature, episode and time scope are explicit and compatible; a vague free-text answer must not silently complete multiple criteria. Repeating a question for a different episode creates a new instance, not an overwrite of the old qid. Legacy qid payloads remain readable through an adapter but cannot manufacture missing timing or symptom frequency.

## 5. Extend the live interview by missing evidence, not by appending a long questionnaire

The future route should select the next approved question by unresolved clinical variables. Do not activate the old full-bank router wholesale or assume adding items to `inventory.py` makes them live. The current path requires `QuestionSpec`, normalization, route selection, module/progress display, storage and completion handling to be wired together.

Recommended order:

1. Natural entry, baseline change and current-versus-past framing (M00, M01, M02, M03).
2. An independent general psychosis screen, not conditional on B01 or depressive positives. P01 currently says “during these mood changes,” so a broader lifetime/current gateway needs the proposed PX01 wording or an explicitly reviewed equivalent.
3. Assess the current mood presentation using existing depression/activation items plus only missing frequency, severity and WHO symptom details. Ask B01 lifetime activation before deciding an apparently unipolar depressive presentation.
4. When psychosis is positive or uncertain, open the bridge immediately: current/past status, P01–P03 where applicable, phenomenon type, onset sequence, persistence and overlap. Reuse B22 as evidence of psychosis during a particular activation episode, not as a substitute for current/general psychosis assessment.
5. Reconstruct only the historical episodes needed to distinguish F30/F31, F32/F33, bipolar II, remission or the psychosis differential. E01 is a screen/count, not proof that each episode qualified; anchor E06 and targeted episode questions to each important period.
6. Ask causal timelines. Move medical/withdrawal/confusion checks earlier when relevant to immediate safety. SUB01 or MED01 exposure alone opens clarification, not an automatic induced-disorder diagnosis.
7. Ask residual mixed/remission/severity discriminators where their information can change the result. Finish with a coded provisional assessment or an explicit unresolved differential, even when all applicable questions have been spent.

At every point, a safety event can pause ordinary interviewing. A patient can decline or be unable to answer; preserve those states and specify clinician follow-up rather than looping indefinitely or fabricating negative answers. Progress should distinguish interview coverage from diagnostic certainty and adjust when branches open.

### Reuse from the supplied inventory

The appendix/JSON records **58 reusable items beyond today's live set: 57 patient items and one clinician item**. This is a conditional candidate pool, not 58 additions every patient receives.

- Entry/history: M01, M02, E01–E06, REM01.
- Depression/function: D09, D13, D15, F01–F06.
- Activation/mixed: B10, B14, B15, B17–B19, MX01.
- Psychosis relationship: P01–P03; **P04 remains clinician-completed**.
- Causality: SUB02–SUB04, MED02–MED04, MEDC02–MEDC05, AD01–AD02.
- Indicated safety: SR01, SR09, VR01–VR10, CAT01–CAT04.
- Conflict resolution: CLARIFY.

The PDF's substance and medical follow-ups are explicitly mood-worded. They do not establish a psychosis-exposure relationship unless that relationship is separately answered. Adaptations are listed transparently below. Existing live D18/SR wording also differs from the supplied inventory; reconcile that wording and test what the answer actually supports before using it as a depressive-death-thought or acute-risk criterion.

### Gaps requiring drafted clarifiers or clinician observations

The 22 proposed/adapted prompts in the appendix cover a mood-independent psychosis gateway; current/past psychosis; onset/duration/frequency; overlap and sequence; voice, thought-interference and control phenomena; content/cultural context; psychosis-specific causal timing; delirium red flags; depressive frequency/confidence/future outlook/intensity; social inhibition; and mixed duration/prominence.

These are **drafts for clinical review**, not approved instruments. A gateway can be multi-phenomenon, but follow-ups should collect one unresolved variable at a time; split compound draft questions where the normalizer would otherwise conflate answers. Reuse one timing/causality template with distinct exposure/episode instances instead of copying questions for every substance.

Some essential variables should be clinician/collateral observations: disorganized speech, negative symptoms differentiated from depression/medication, catatonic examination, psychotic-versus-nonpsychotic interpretation, clear consciousness, medical evidence and likely medication causality. Patient self-report alone cannot establish every one of these. If verification is unavailable, show the candidate differential and withheld code rather than claiming full autonomous coverage.

## 6. Rules for the integrated engine

### 6.1 Assess syndromes under the selected criteria profile

Create pure deterministic functions that assess each episode and return met/not-met/indeterminate plus criterion-level reasons. Count only observations that belong to that episode and satisfy the relevant frequency/intensity definition. For uncertain observations compute a supported minimum and possible maximum where helpful; do not count uncertainty as either a confirmed symptom or a confirmed absence.

The existing DSM-style depression ≥5/9 and activation core-plus-seven-associated-items algorithms are not an adequate WHO clinical implementation. WHO depressive severity considers the balance and intensity of symptoms, not just one global F07 value. WHO's clinical and research versions have differences that must remain explicit: for example CDDG clinical grading is not the DCR's fixed 4/6/8-total implementation. Likewise, do not make a DSM increased-energy requirement or seven-item count the universal WHO mania rule. Re-map existing observations to the selected WHO criteria once, without double-counting B07 and B12 activity. B14 and social-inhibition evidence address additional WHO activation features.

Store `symptom_pattern`, `episode_status` and `disorder_status` separately. An excluded mood episode can still have a clearly supported symptom pattern. A short/uncertain activated presentation should retain a bipolar/activation differential and the failed criterion rather than disappear into “No mood episode established.”

### 6.2 Assess causal alternatives without equating exposure with cause

Represent each contributor as screened negative, exposed/possible, unresolved, likely causal, or clinician-supported causal attribution, with reasons. Assess mood and psychosis relationships separately. A patient may have a primary illness and a contributing exposure simultaneously.

Use agent identity, timing, prior independent episodes, persistence and known clinical context. Avoid a universal “clears after X days” rule across all drugs and medical conditions. The engine must preserve primary-versus-induced alternatives when causal evidence is inconclusive; neither casual exposure nor an UNSURE answer should inconsistently bypass exclusions for one diagnostic family.

### 6.3 Resolve the five bridge families using both syndrome and timing

1. **Mood disorder with psychotic symptoms:** require a supported current mood episode/severity and psychotic phenomena, evaluate their relationship, and exclude a better-supported WHO schizoaffective/primary/causal classification. “Psychosis only with mood” is supportive, not a complete standalone rule.
2. **Schizoaffective direction:** assess the WHO-defined combination of prominent affective and schizophrenia-characteristic phenomena in the same episode, using the explicit selected criteria profile. P03-positive psychosis after mood settles raises a differential; it does not diagnose F25. Conversely, do not require P03 YES to consider F25 when characteristic syndromes co-occur.
3. **Primary schizophrenia-spectrum direction:** characterize the required phenomena, persistence and course, then evaluate the mood relationship and exclusions. Do not hard-code the DSM six-month rule into a WHO profile. Distinguish schizophrenia from acute/transient or other nonorganic psychosis; a broad spectrum suspicion does not justify F20.9.
4. **Substance/medication-induced psychosis direction:** require more than exposure. Substance codes need a supported agent and applicable syndrome; medication-related formulations require an agent-specific reviewed WHO mapping or a withheld code. Keep intoxication-only perceptual disturbance and withdrawal delirium separate.
5. **Psychosis due to medical/neurological illness:** require medical evidence and a plausible causal relationship; distinguish hallucinosis from a predominantly delusional syndrome when considering F06.0 versus F06.2. Do not infer a medical cause from MEDC01 alone.

Delirium/acute medical illness is a competing safety/medical pathway, not a forced choice among these five psychiatric formulations. Trauma/dissociation, sleep-transition experiences, culturally shared beliefs, sensory problems and intrusive thoughts can remain targeted considerations rather than being forced into a psychotic-disorder code.

The catalogue's mood-free psychosis and “mood occupies a limited proportion” descriptions are useful discriminator observations, but must not become unreviewed DSM schizoaffective/primary-psychosis rules inside the WHO criteria profile. WHO CDDG and DCR are distinct, and a DCR requirement concerning two weeks of schizophrenia-characteristic symptoms is not the DSM rule of two mood-free weeks.

### 6.4 Select clinical direction, then select the code

Assess all relevant candidates before selecting one. This should be a deterministic differential resolution with explicit exclusions and unresolved alternatives, not the current early return of Bipolar I/II before causality uncertainty is considered. Do not rank every schizophrenia/medical candidate above every mood disorder merely because a screening flag exists.

The selector should:

- Apply urgent safety/medical disposition independently, pausing ordinary route where indicated while retaining evidence.
- Identify supported causal/medical syndromes and unresolved exclusions.
- Compare mood-psychotic, schizoaffective, primary psychosis and induced candidates using the episode/syndrome relationship.
- Determine qualifying mood course and the current episode independently of historical severity.
- Return a primary provisional direction when justified, otherwise a ranked differential/indeterminate status with the next discriminator.
- Run the separate WHO coding mapper against the supported formulation. Return exactly one primary code under the agreed policy, with additional diagnoses/causal condition metadata represented separately.

Bipolar-II phenotype and WHO current-episode categories need a documented primary-coding policy because WHO F31.8 includes bipolar II while F31 categories also describe episode/course states. Keep clinical subtype and current episode as separate fields, and never emit a CM code to avoid this modelling decision.

### 6.5 Keep safety separate from diagnosis

The existing SR13 stop/continue mechanism is insufficient as the only disposition rule for a psychosis bridge. Add structured danger-to-self, danger-to-others, command experiences, recent behavior, inability to maintain basic care, severe agitation/catatonia and delirium/acute medical triggers under an explicit safety policy. Positive psychosis by itself should not automatically mean an urgent stop; assess the risk and medical context.

A reassuring SR13 must not silently clear a stronger unresolved risk trigger. A model/scanner error must remain a detection failure with a configured fallback, not a documented negative screen. Store referral/escalation delivery and acknowledgment if the product claims follow-up has been arranged. Preserve diagnostic assessment status even when safety interrupts; do not overwrite the only diagnosis field with a safety label.

## 7. Specific code changes and implementation sequence

Create an integrated assessment package within the existing backend rather than another service or frontend diagnostic engine:

- `assessment_models.py`, `evidence.py`, `episodes.py`: typed evidence, scopes, intervals, episodes and immutable assessment contract.
- `mood_episode_rules.py`, `psychosis_rules.py`, `causal_rules.py`: criteria with auditable predicates and exclusions.
- `diagnosis_selector.py`, `coding/who_icd10_2019.py`, `coding_rules.py`: deterministic formulation and code allowlist/mapping.
- `interview_route_v2.py`, expanded question specs: missing-variable routing, repeated question instances, source/approval metadata and branch completion.
- `mood_rules.py`: compatibility adapter during migration; no silent change to legacy results without a version marker.
- `session.py`, `interviewer.py`, `normalizer.py`, `safety_scan.py`: question instance/scoping, actual shown wording, structured normalization, independent safety state and interruption/resumption.
- `clinical.py`, `packet.py`, `notes.py`: the same authoritative result and evidence trail across clinician record, packet, narrative and reload. Remove fallback prose that suggests a disorder was excluded simply because it was unasked.
- `db.py`/`schema.sql`: migrations for versioned evidence/assessments/reviews; test Postgres and the development file store separately.
- Clinician overview/evidence/timeline/sign-off pages; patient module/progress and safety pages; reference dashboard where maintained: reflect new branches, code withholding, evidence gaps and clinician-only observations. Do not expose draft technical criterion labels as patient instructions.

Correct these existing behaviors with explicit regression fixtures: D16/D17 reversal, use of M03 to override an explicitly contradictory episode-specific D20, unknown severity treated as absent for hypomania, absence of current-versus-historical activation, causal UNSURE bypass for bipolar labels, and candidate activation disappearing into a negative-looking primary label. Version the D16/D17 migration: do not blindly invert old stored free-text normalizations without knowing how they were produced.

The six implementation milestones and their dependency/exit checks are listed in Appendix C. The first executable slice must already cross the bridge end to end; do not spend an initial release merely attaching ICD labels to the eight old outcomes. Mixed/remission and detailed spectrum subtypes can expand within this project after the core architecture and evidence exist.

Planning estimate, not a commitment: approximately **4–6 working weeks** for a guarded integrated first release with one backend engineer, one frontend engineer, QA support and timely clinical review. Detailed subtype coverage, study validation and operational escalation integrations can extend this. Re-estimate after milestone 1; do not make elapsed time substitute for unmet exit criteria. Production deployment and patient clinical validation are not part of this planning turn.

## 8. Persistence, clinician review and compatibility

Keep the raw legacy assessment version readable. Do not reclassify historical patients under new rules without creating an explicitly labelled new assessment run. Fields not collected by the old intake remain not asked/unknown.

Persist clinician confirm/correct/reject/defer decisions as amendments tied to the exact assessment run, with actor, time, corrected formulation/code and rationale. The document's P04 interpretation and observation-dependent psychosis criteria live here or in verified collateral evidence. Corrections must not overwrite the original AI output. An assessment cache key must include evidence revision and rule/coding/question versions rather than turn count alone.

Enforce assigned-clinician access to sensitive psychosis/collateral evidence. Patient views should distinguish completed intake from review status using appropriate patient-facing content; automatic extraction must not claim a confirmed diagnosis. Retain current API adapters until new views consume the new assessment object consistently.

## 9. Verification and release criteria

Use the 30 acceptance scenarios in Appendix D at four levels: deterministic evidence fixtures, actual question/normalizer transcript fixtures, authenticated API plus database reload, and patient/clinician UI paths. Exercise the WHO/CM distinction, each supported code, absent/uncertain/not-asked states, duration boundaries, episode mixing, contradictions, causal ambiguity, acute safety and provider failures. Include a culturally/contextually nonpsychotic positive-screen case.

Question tests must verify exact rendered wording, source/approval version, branch gates, repeated-episode scoping, decline handling and absence of clinician-only P04 from the patient route. Reject an active question without an approved registry entry or normalizer contract. Evaluate multilingual/communication cases separately if those are in the intended deployment; a disorganized-speech observation must not be inferred solely from second-language performance or transcription failure.

Use clinician-authored expected decisions and a held-out set; code membership and automated tests cannot measure clinical diagnostic accuracy. Record performance per diagnostic family and safety endpoint, not a single overall mental-health accuracy claim. Scores/rank positions are not calibrated probabilities unless independently validated.

Existing targeted rule/intake tests were run during planning to establish a baseline; they do not validate any proposed changes. Run the full backend suite and frontend build during implementation, then the new integrated acceptance paths. Shadow comparison should expose intentional changed results without affecting live patient labels until the new version is enabled.

Release is ready only when each advertised family is either fully supported under its evidence/verification contract or clearly presented as a differential with explicit code withholding. No additional source document, new question or operational rule has been declared clinically approved by this plan.

## Appendices

The following appendices are generated from the accompanying planning manifest. They are proposals, not deployed configuration.

<!-- GENERATED APPENDICES -->

### Appendix A — Proposed coverage and evidence gates

**Single activation episode**

- Target: F30.0, F30.1, F30.2; F30.9 only for an established unspecified manic episode.
- Delivery: Core integrated release.
- Required evidence: Current episode, WHO syndrome, duration, impairment, psychosis characterization, no qualifying previous episode, exclusions.
- Guard: A single manic episode is not automatically coded F31.1/F31.2. Unknown history is not proof of no history.

**Bipolar current activation**

- Target: F31.0, F31.1, F31.2.
- Delivery: Core integrated release.
- Required evidence: Current hypomanic/manic episode, psychosis state and qualifying previous affective episode.
- Guard: Historical mania does not establish current mania. F31.* is not exclusively bipolar I.

**Bipolar current depression**

- Target: F31.3, F31.4, F31.5.
- Delivery: Core integrated release.
- Required evidence: Current WHO depressive severity, current psychosis and authenticated prior hypomanic/manic/mixed episode.
- Guard: Do not infer severe depression just because psychosis is reported; assess competing F25/F20 and medical/causal pathways.

**Bipolar II / established unspecified bipolar**

- Target: F31.8; F31.9 when bipolar disorder itself is established.
- Delivery: Core integrated release.
- Required evidence: Episode-level history, supported bipolar-II formulation or established bipolar disorder with unresolved subtype.
- Guard: Bipolar II uses WHO F31.8; define one primary coding policy versus episode coding to prevent duplicate/conflicting primary codes.

**Single depressive episode**

- Target: F32.0, F32.1, F32.2, F32.3; F32.9 when an episode is established but specificity is unavailable.
- Delivery: Core integrated release.
- Required evidence: WHO symptom profile, frequency/intensity, same episode/duration, psychosis, severity and lifetime history.
- Guard: Do not carry over DSM ≥5/9 as the WHO rule or code a subthreshold/unknown screen F32.9 automatically.

**Recurrent depressive disorder**

- Target: F33.0, F33.1, F33.2, F33.3; F33.9 when recurrence is established but specificity is unavailable.
- Delivery: Core integrated release.
- Required evidence: At least two qualifying depressive episodes, intervening recovery, current severity/psychosis, bipolar exclusion.
- Guard: E04 YES alone does not authenticate a prior episode or establish recurrence.

**Mixed and remission course**

- Target: F31.6, F31.7, F33.4; single mixed episode F38.0 only under a separate reviewed rule.
- Delivery: Follow-on coverage within the same project.
- Required evidence: Mixed-pole prominence and duration, prior episodes; or established disorder plus current absence/residual symptoms and remission duration.
- Guard: MX01 YES is not sufficient for F31.6; REM01 mostly back to normal is not sufficient for remission coding.

**Mood disorder with psychotic symptoms**

- Target: F30.2, F31.2, F31.5, F32.3, F33.3 as appropriate.
- Delivery: Core integrated release.
- Required evidence: Appropriate mood syndrome/severity/current episode, psychotic phenomena, relationship and WHO exclusions.
- Guard: Psychosis only during mood is supportive, not sufficient: assess schizophrenia-characteristic phenomena and F25 criteria too.

**Schizoaffective disorder**

- Target: F25.0, F25.1, F25.2; F25.9 only when the disorder is established and subtype unclear.
- Delivery: Bridge in core release; code requires clinician-verified syndrome evidence.
- Required evidence: Qualifying affective and schizophrenia-characteristic syndromes, episode overlap/onset and exclusions under the selected WHO criteria profile.
- Guard: P03 YES is neither necessary nor sufficient. Do not require DSM psychosis without mood for two weeks as the WHO definition.

**Primary schizophrenia-spectrum / other primary psychosis**

- Target: F20.9 if schizophrenia established but subtype unresolved; F23.9 if acute/transient category established; F29 if nonorganic psychosis established but unspecified.
- Delivery: Bridge in core release; specific codes guarded.
- Required evidence: Psychosis syndrome, character, persistence, onset/course, mood relationship, exclusion assessment and clinician verification.
- Guard: Do not code F20.9 for every possible spectrum disorder. F23.9 needs its category requirements. F29 is not a placeholder for unknown causality or an unassessed positive screen.

**Substance-induced psychosis**

- Target: Agent-specific F1x.5 where applicable, e.g. F10.5, F12.5, F14.5, F15.5.
- Delivery: Bridge in core release.
- Required evidence: Agent identity, use/withdrawal timeline, psychosis timing, independent episodes, persistence and exclusion of intoxication-only phenomena/delirium.
- Guard: F1x.5 is a pattern, not a literal billable output; not all subcategories apply to every substance. F19.5 is not the default for any unknown agent.

**Medication-associated psychosis**

- Target: Verified agent/etiology-specific WHO code, or code withheld.
- Delivery: Bridge in core release.
- Required evidence: Medication/dose/change timeline, symptom relationship, independent psychosis, dechallenge evidence if already available, clinician causality review.
- Guard: Do not assign every medicine to F1x.5 or invent a single generic medication-induced code. Never instruct medication discontinuation as an assessment experiment.

**Medical / neurological psychosis**

- Target: F06.0 or F06.2 when applicable; underlying condition additionally recorded/coded when established.
- Delivery: Bridge in core release; clinician evidence required.
- Required evidence: Established medical condition, plausible temporal/mechanistic relationship, psychosis phenotype and delirium exclusion.
- Guard: MEDC01 YES or a patient-reported illness alone does not prove causation.

**Delirium / acute medical concern**

- Target: F05.- or substance-related delirium category only after syndrome/etiology assessment; otherwise suspected delirium with code withheld.
- Delivery: Immediate safety prerequisite.
- Required evidence: Acute/fluctuating attention or awareness change, cognitive disturbance and medical/intoxication/withdrawal context.
- Guard: Route for urgent medical assessment; do not force the five psychiatric bridge choices. Suspicion is enough to pause interviewing, not enough to assign a definitive code.

**Other specified / chronic mood and psychosis subtypes**

- Target: Potential later WHO F32.8, F33.8, F34.-, F38.-, F22.-, F28 and detailed F20/F23 subtypes.
- Delivery: Later, evidence-dependent expansion.
- Required evidence: Separate category-specific rules and questions.
- Guard: No catalogue completeness claim; do not use other/unspecified codes to conceal missing criteria.

### Appendix B — Exact source-bank items and drafted additions

All items below are outside the current 46-question live registration. Page references are to the supplied 24-page inventory PDF. Source-bank wording is transcribed from that PDF; it may differ slightly from the repository full-bank wording. P04 is a clinician instruction, not a patient question.

**Entry and episode history**

- **M01 — Change from normal** (p. 2; patient): “Does this feel different from how you normally are?”
- **M02 — Current versus previous** (p. 2; patient): “Is this mainly happening now, or have you had similar periods before as well?”
- **E01 — Number of episodes** (p. 9; patient): “How many separate periods like this do you think you have had in your life?”
- **E02 — Return to baseline** (p. 9; patient): “Between those periods, were there times when you felt mostly back to your usual self?”
- **E03 — Length of better periods** (p. 9; patient): “About how long did those better periods last?”
- **E04 — Previous depression** (p. 9; patient): “Have there been other times when you were low or lost interest in things for around two weeks or longer?”
- **E05 — Previous activation** (p. 10; patient): “Have there been other periods of unusually high energy, little need for sleep, increased confidence or unusual behavior?”
- **E06 — Episode chronology** (p. 10; patient): “For each important episode, when did it happen and roughly how long did it last?”
- **REM01 — Current remission state** (p. 22; patient): “Right now, do you still have most of the episode symptoms, only some remaining symptoms, or do you feel mostly back to your normal self?”

**Depression and function detail**

- **D09 — Bipolar sleep discriminator** (p. 4; patient): “When you sleep less, do you feel tired the next day, or do you still feel full of energy and as though you do not really need the sleep?”
- **D13 — Decision-making** (p. 4; patient): “Have even ordinary decisions become harder than usual?”
- **D15 — Guilt** (p. 5; patient): “Do you feel guilty about things in a way that feels excessive or difficult to shake?”
- **F01 — Work / study** (p. 10; patient): “How much has this affected your ability to work, study or get things done?”
- **F02 — Relationships** (p. 10; patient): “How much has it affected your relationships or family life?”
- **F03 — Social functioning** (p. 10; patient): “Have you stopped seeing people, or on the other side become much more social than normal in a way that created problems?”
- **F04 — Self-care** (p. 10; patient): “Has it affected basic things like bathing, dressing, eating, taking medicines or looking after yourself?”
- **F05 — Responsibilities** (p. 10; patient): “Are you still managing your normal daily responsibilities?”
- **F06 — Money / safe decisions** (p. 11; patient): “Has this affected how safely you manage money or make important decisions?”

**Activation and mixed presentation**

- **B10 — Thought shifting** (p. 7; patient): “Did your mind jump so quickly from one idea to another that it became difficult to stay with one thing?”
- **B14 — Sexual interest** (p. 8; patient): “Was your interest in sex noticeably higher than usual, or did you behave sexually in ways that were unusual for you?”
- **B15 — Sociability** (p. 8; patient): “Did you become much more social, outgoing, friendly or familiar with people than you normally are?”
- **B17 — Anger** (p. 8; patient): “Were there arguments, shouting, threats or anger that were unusual for you?”
- **B18 — Appearance / presentation** (p. 8; patient): “Did you start dressing, grooming or presenting yourself in a noticeably different or more striking way than usual?”
- **B19 — Insight** (p. 8; patient): “At the time, did you feel that anything was wrong, or did you feel completely fine even though other people were worried about you?”
- **MX01 — Concurrent poles** (p. 9; patient): “Are the low or depressed feelings and the unusually high energy, fast thoughts, irritability or reduced need for sleep happening during the same period?”

**Mood–psychosis relationship**

- **P01 — Unreal experiences** (p. 11; patient): “During these mood changes, have you heard, seen, felt or strongly believed things that other people around you said were not real or were very unlikely?”
- **P02 — Mood relationship** (p. 11; patient): “Did those unusual or unreal experiences happen at the same time as the mood, sleep, energy or behavior changes you described?”
- **P03 — Outside mood episode** (p. 11; patient): “Were there ever times when those unusual experiences continued even after the mood, sleep, energy and behavior changes had settled?”
- **P04 — Psychotic-content interpretation** (p. 11; clinician): “Clinician determines whether psychotic content is mood-congruent, mood-incongruent or unclear.”

**Causality detail**

- **SUB02 — Timeline** (p. 17; patient): “Did the mood or energy problem begin before you started using this, or after?”
- **SUB03 — Independent episodes** (p. 17; patient): “Has the same mood problem ever happened when you were not using it?”
- **SUB04 — After stopping** (p. 17; patient): “When you stop using it and enough time passes, do the mood symptoms disappear, improve, stay the same or get worse?”
- **MED02 — Timing** (p. 18; patient): “Did the change in mood, sleep or energy begin after that medicine was started or changed?”
- **MED03 — Dechallenge** (p. 18; patient): “Did anything improve when the medicine was reduced or stopped?”
- **MED04 — Independent episodes** (p. 18; patient): “Have you had similar episodes even when you were not taking that medicine?”
- **MEDC02 — Focused medical history** (p. 19; patient): “Have you recently had problems with your thyroid, hormones, seizures, a head injury, stroke, serious infection, autoimmune illness or another major medical condition?”
- **MEDC03 — Neurological red flags** (p. 19; patient): “Have you recently developed memory problems, confusion, fainting, seizures, weakness, unusual movements or another new neurological symptom?”
- **MEDC04 — Treatment relationship** (p. 19; patient): “Did treating the medical problem change the mood symptoms?”
- **MEDC05 — First episode / later onset** (p. 19; patient): “Is this the first time in your life anything like this has happened?”
- **AD01 — Activation after antidepressant** (p. 18; patient): “After starting or increasing an antidepressant, did you become much more energetic, need much less sleep, talk faster, become unusually confident, irritable or impulsive?”
- **AD02 — Persistence** (p. 18; patient): “Did those changes continue after the medicine was stopped or reduced?”

**Conditional safety and catatonia**

- **SR01 — Passive death wish** (p. 15; patient): “Have you been wishing you could go to sleep and not wake up, or wishing you were no longer alive?”
- **SR09 — Impulsivity** (p. 15; patient): “Do you feel you might act suddenly without being able to stop yourself?”
- **VR01 — Thoughts of harming others** (p. 16; patient): “Have you been thinking about seriously hurting someone?”
- **VR02 — Specific target** (p. 16; patient): “Is there a particular person you are thinking about?”
- **VR03 — Plan** (p. 16; patient): “Have you thought about how you would do it?”
- **VR04 — Intent** (p. 16; patient): “Do you feel you might actually act on it?”
- **VR05 — Access to means** (p. 16; patient): “Do you have access to anything you could use to seriously hurt that person?”
- **VR06 — Recent violence** (p. 17; patient): “Have you threatened, attacked or seriously hurt anyone recently?”
- **VR07 — Past serious violence** (p. 17; patient): “Have you seriously hurt someone in the past?”
- **VR08 — Command experiences** (p. 17; patient): “Are you hearing or experiencing anything telling you to hurt someone?”
- **VR09 — Impulse control** (p. 17; patient): “Do you feel in control of your anger and actions right now?”
- **VR10 — Current environment** (p. 17; patient): “Who is with you right now?”
- **CAT01 — Marked immobility** (p. 14; patient): “During this episode, were there times when you barely moved or stayed in one position for a very long time?”
- **CAT02 — Mutism** (p. 14; patient): “Were there times when you stopped speaking even though you were awake?”
- **CAT03 — Repeated / imitative behavior** (p. 14; patient): “Did anyone notice unusual repeated movements, copying other people's movements or repeating their words?”
- **CAT04 — Episode relationship** (p. 14; patient): “Did these changes begin and improve along with the mood episode, or did they follow a different course?”

**Contradiction clarification**

- **CLARIFY — One neutral clarification** (p. 22; patient): “Earlier it sounded as though one thing was true, but later you described something a little different. Which description feels closer to what actually happened?”

**New or adapted draft prompts — clinical approval not established**

These are proposed examples, not an additional mandatory questionnaire. Their gates, purpose and source status are part of the implementation manifest.

**PX01 — General lifetime psychosis screen** (new)

“Have there ever been times, even when your mood felt usual, when you heard or saw things other people did not, or had unusual experiences or beliefs that were difficult to explain?”

Ask when: All intakes unless equivalent scoped evidence already exists. Purpose: Detect psychosis even with negative mood/activation gates.

**PX02 — Current versus historical psychosis** (new)

“Are those unusual experiences happening now, or were they only in the past?”

Ask when: PX01/P01 positive or uncertain. Purpose: Do not use lifetime B22 as proof of current psychosis.

**PX03 — Psychosis onset** (new)

“When did those unusual experiences first begin in that period?”

Ask when: Psychosis pathway, for each important episode. Purpose: Approximate onset/date interval.

**PX04 — Persistence and duration** (new)

“During that period, how often did those experiences happen, and for how long did they continue?”

Ask when: Psychosis pathway. Purpose: Frequency and persistence; clarify duration cutoffs only when needed.

**PX05 — Mood–psychosis onset order** (new)

“In that period, which began first: the unusual experiences or the changes in mood and energy, and about how far apart did they start?”

Ask when: Mood and psychosis both reported. Purpose: Same-episode sequence and approximate onset gap.

**PX06 — Concurrent duration** (new)

“For roughly how long were the unusual experiences and the major mood changes both present at the same time?”

Ask when: Mood and psychosis both reported. Purpose: Duration of overlap, not merely ever co-occurring.

**PX07 — Duration outside mood changes** (adaptation)

“When your mood and energy returned to usual, how long did the unusual experiences carry on?”

Ask when: P03 YES/UNSURE. Purpose: Operationalize the duration clarification already requested in the PDF; does not itself diagnose F25.

**PX08 — Voice characteristics** (new)

“Did any voices comment on what you were doing, or talk to one another about you?”

Ask when: Voices reported. Purpose: WHO schizophrenia-characteristic phenomena; clinician verifies interpretation.

**PX09 — Thought interference** (new)

“Did you feel that thoughts were being put into your mind, taken away, or heard by other people?”

Ask when: Psychosis characterization when indicated. Purpose: Thought interference/broadcasting; distinguish intrusive thoughts and culturally shared beliefs.

**PX10 — Passivity/control experiences** (new)

“Did you feel that an outside force was controlling your actions, movements or feelings?”

Ask when: Psychosis characterization when indicated. Purpose: Passivity/control; requires context and clinician confirmation.

**PX11 — Belief content and certainty** (new)

“Could you describe the belief, how certain it felt, and whether people in your community or culture would usually share it?”

Ask when: Unusual beliefs reported. Purpose: Content, conviction and cultural context; never equate unusual beliefs alone with delusions.

**PX12 — Psychosis outside substances/medicines** (adaptation)

“Have these unusual experiences also happened during a period when you were not using that substance or taking that medicine?”

Ask when: Relevant exposure reported. Purpose: Independence; scope to each named exposure and episode.

**PX13 — Psychosis exposure timing** (adaptation)

“Did those unusual experiences begin before or after the substance use or medicine change?”

Ask when: Relevant exposure reported. Purpose: Timing; separate use, dose change, intoxication and withdrawal.

**PX14 — Observed course after exposure change** (adaptation)

“If the substance use or medicine changed afterward, what happened to the unusual experiences?”

Ask when: Exposure changed in the past. Purpose: Dechallenge/course evidence without recommending stopping medication or unsafe withdrawal.

**PX15 — Psychosis medical relationship** (adaptation)

“Did those unusual experiences begin around the time of the medical or neurological problem, and what happened when that problem was treated?”

Ask when: Medical contributor suspected. Purpose: Medical causal timeline; split into two turns when needed.

**PX16 — Acute fluctuating confusion** (new)

“Did the confusion or difficulty paying attention begin suddenly, and has it been coming and going during the day?”

Ask when: MEDC03/confusion or collateral concern. Purpose: Delirium/medical safety branch; corroborate when the patient cannot answer reliably.

**MD01 — Depression frequency** (new)

“During that period, were these changes there for most of the day on most days, or only at particular times?”

Ask when: Positive depressive symptoms, scoped to symptom/episode. Purpose: Frequency is separate from presence and duration.

**MD02 — Self-confidence** (new)

“During that period, did you lose confidence in yourself compared with usual?”

Ask when: WHO depressive evidence unresolved. Purpose: Separate low self-esteem/confidence from guilt; do not split one ambiguous D14 YES into multiple criteria.

**MD03 — Future outlook** (new)

“During that period, did the future seem unusually bleak or hopeless to you?”

Ask when: WHO CDDG depressive evidence unresolved. Purpose: Capture a CDDG symptom absent as a distinct live item; profile-specific mapping.

**MD04 — Symptom intensity** (new)

“How strong was that symptom during that period, and how much did it interfere with what you could do?”

Ask when: Severity remains unresolved. Purpose: Symptom intensity, not a single global impairment-to-severity shortcut.

**AC01 — Social inhibition** (new)

“During that period, did you act in ways that ignored your usual social limits or felt inappropriate afterward?”

Ask when: WHO activation characterization unresolved. Purpose: WHO social disinhibition evidence; distinguish simple sociability.

**MX02 — Mixed symptom prominence** (adaptation)

“For how long were both sets of changes prominent, and were they mixed together or switching within the same day?”

Ask when: MX01 positive/uncertain. Purpose: WHO mixed-episode prominence, pattern and duration; no DSM mixed-features shortcut.

### Appendix C — Delivery milestones

**1. Freeze the WHO policy and output contract**

Pin WHO ICD-10 2019; choose and version the WHO clinical criteria operationalization; reconcile the supplied DSM-oriented differential heuristics; register exact code titles and inclusion/exclusion rules. Mark every rule supported, clinician-gated or unsupported.

Primary files: New coding/who_icd10_2019.py; assessment_models.py; clinical specification and fixture catalogue.

Dependency: None. Exit: No CM-only code can be emitted. Every planned direction has required evidence, uncertainty behavior and coding/withholding rule.

**2. Add episode-scoped evidence and correct present defects**

Introduce repeated question instances, current/past episode IDs, interval dates, symptom frequency/intensity, contradictions, source/verification and cause timelines. Correct D16/D17 with a versioned legacy adapter; remove current-duration cross-episode override.

Primary files: session.py, normalizer.py, mood_mvp_questions.py, new evidence.py and episodes.py.

Dependency: 1. Exit: Separate past/current episodes cannot donate criteria to one another; unsure never becomes absent; contradictory duration stays unresolved.

**3. Ship one complete Mood–Psychosis vertical slice**

Add independent psychosis entry, P01–P03, selected chronology, causal and delirium/safety branches; implement candidate mood-psychotic, schizoaffective, primary psychosis, substance/medication and medical directions with guarded codes. Keep patient/clinician/collateral observations distinct.

Primary files: interviewer.py, new interview_route_v2.py, psychosis_rules.py, causal_rules.py, safety.py; selected question specs.

Dependency: 1–2. Exit: All five requested bridge families work from actual interview turns through explanations, missing criteria, safety and a code or explicit withholding reason. P03 alone cannot select F25.

**4. Complete mood episode and WHO coding coverage**

Implement WHO depressive severity, activation, single-versus-recurrent course and bipolar history; attach current psychosis. Add mixed/remission only after their extra evidence and tests exist.

Primary files: New mood_episode_rules.py, diagnosis_selector.py, coding_rules.py; mood_rules.py compatibility adapter.

Dependency: 2–3. Exit: F30/F31/F32/F33 selection tracks actual episode history and current state. The existing eight labels are not treated as a complete future diagnosis catalogue.

**5. Persist and show the same authoritative assessment everywhere**

Store immutable evidence/assessment versions, separate safety and review amendments, and cached run identity. Update APIs, doctor CDS, patient progress, clinician review and both persistence paths. Constrain narrative to deterministic results.

Primary files: clinical.py, packet.py, notes.py, db.py, schema.sql, app.py; doctor pages, patient module/progress code, reference dashboard.

Dependency: Contracts from 1; integrate 2–4. Exit: Reload preserves the original assessment and clinician changes; code/reasons agree across API, console and packet; clinician-only data is not exposed as patient content.

**6. Validate the integrated flow and release incrementally**

Clinical fixtures, uncertainty/boundary tests, extraction evaluations, real-route simulations, authenticated API, Postgres reload, UI and safety failure paths. Shadow compare old/new results under a version flag before enabling the new route.

Primary files: backend/tests new assessment suites; transcript fixtures; end-to-end scripts; release configuration.

Dependency: 3–5. Exit: All acceptance cases below pass for the chosen profile; clinical reviewers accept the criteria, wording and observed outputs. Technical success alone is not clinical validation.

### Appendix D — Acceptance scenarios

1. **First current mania, no prior episode:** F30.1/F30.2 as evidence supports; never automatic F31.
2. **Past mania plus current depression:** Current bipolar depression category, not historical current-mania code.
3. **Past activation with no current syndrome:** No invented current episode; evaluate supported remission/unspecified policy.
4. **Bipolar II phenotype:** WHO F31.8 with subtype detail, never F31.81.
5. **One versus repeated depressive episodes:** F32 versus F33 only after episode separation is supported.
6. **WHO mild/moderate/severe depression boundaries:** Profile-specific symptom balance/intensity; global F07 alone cannot select severity.
7. **Depression duration contradictory or belongs to another episode:** Clarify; no M03 override across episodes.
8. **Current versus historical psychosis:** Historical B22 cannot supply current psychosis for a code.
9. **Mood-only psychosis with non-schizophrenic characterization:** Appropriate psychotic mood category if full requirements hold.
10. **Characteristic schizophrenic plus affective syndrome in the same episode:** Assess WHO F25 even when no mood-free psychosis interval is reported.
11. **Psychosis outside mood, no qualifying affective syndrome:** Primary psychosis differential, not automatic F25.
12. **P03 YES but psychosis syndrome/timing incomplete:** Differential and code withholding, not F25 by shortcut.
13. **WHO schizophrenia duration boundary and uncertain duration:** Profile-specific duration; do not import a DSM six-month rule.
14. **Acute brief psychosis:** F23 candidate only with required onset/course/exclusions; follow-up plan for changing diagnosis.
15. **Established nonorganic psychosis, subtype unknown:** F29 only when supported; never to hide unknown medical causality.
16. **Substance exposure but psychosis predates it:** Primary psychosis remains possible; exposure alone does not choose induced psychosis.
17. **Substance onset/withdrawal plausibly precedes psychosis:** Agent-specific causality assessment and valid F1x.5 where supported.
18. **Several substances or unidentified agent:** No invented dominant agent or automatic F19.5.
19. **Medication timing uncertain or independent psychosis present:** Medication-associated differential and code withheld as appropriate.
20. **Medical disease present without causal evidence:** No automatic F06.0/F06.2.
21. **Medical evidence supports hallucinosis or delusional syndrome:** Correct F06 phenotype and record the underlying condition.
22. **Fluctuating attention or consciousness:** Suspected delirium/medical escalation; routine diagnostic questions pause.
23. **Command self-harm/violence or severe inability to care for self:** Structured safety escalation persists despite reassuring SR13 where stronger triggers apply.
24. **Depression and activation co-occur:** Mixed screen leads to prominence/duration/history assessment; MX01 alone cannot select F31.6.
25. **Partial recovery versus remission:** Correct residual/course metadata; no F32.4 or F32.5; no remission from REM01 alone.
26. **Uncertain baseline, psychosis or causal answers:** Four-state evidence and explicit indeterminate result, even after interview completion.
27. **D16/D17 old and new records:** Version-aware mapping, no blind reversal of stored old observations.
28. **Culturally shared beliefs, sleep-related experiences, intrusive thoughts:** No automatic psychotic endorsement from screen alone; clarification and clinician interpretation.
29. **Narrative/model/scanner/database unavailable:** Deterministic reasoning survives; scanner failure is visible and executes the configured safety fallback.
30. **Clinician confirms/corrects/rejects/defers, then reload:** Original evidence and AI assessment remain immutable; reviewer/time/reason persist.

### Appendix E — Source register

- [Complete Question Inventory, v1.0, 31 August 2026](</Users/home/Downloads/Karma_AI_Mood_Complete_Question_Inventory_GreenAI.pdf>); 24 pages; SHA-256 `3df39638828b69184aa8749feacbd9dbfa1c50b95c8bd2d085af1c268ba3b71d`
- [Mood Differential Diagnosis Catalogue, v1.0, 31 August 2026](</Users/home/Downloads/Karma_AI_Mood_Differential_Diagnosis_Catalogue_GreenAI (3).pdf>); 8 pages; SHA-256 `d46cf3784f9b3061b0296c64b7e955cff16d52479ec964c1aaba516793f68895`
- [WHO ICD-10, version 2019](<https://icd.who.int/browse10/2019/en>)
- [WHO ICD-10 Clinical Descriptions and Diagnostic Guidelines (CDDG), 1992](<https://www.who.int/docs/default-source/classification/other-classifications/9241544228_eng.pdf>)
- [WHO ICD-10 Diagnostic Criteria for Research (DCR), 1993](<https://cdn.who.int/media/docs/default-source/classification/other-classifications/grnbook.pdf?sfvrsn=8e11345b_2>)
- [CDC ICD-10-CM tabular list: contrast source, not the coding target](<https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2021/icd10cm-tabular-p-2021.pdf>)
- [PAHO/WHO ICD-10 Chapter V tabular classification (Spanish corroboration)](<https://ais.paho.org/classifications/Chapters/CAP05.html>)
