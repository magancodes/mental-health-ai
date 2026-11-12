# Bipolar I: reference comparison and WHO ICD-10 coding readiness

**Reviewed:** 12 November 2026. **Assessment version:** `activation-question-scope-1`.

This report describes the current build after B24 retirement. It compares the
live implementation with the supplied JavaScript `assessBipolarOne` reference
and the nine proposed codes. It proposes follow-up work; no application code,
question, rule, database schema or coding behavior was changed for this report.

## 1. Findings

1. **The core manic-episode predicate matches the supplied reference for
   equivalently scoped inputs.** All seven associated features, the 3/4-feature
   threshold, mood/energy gate, duration/severity exceptions and baseline gate
   are represented and used.
2. **The complete application is not a copy of the reference.** Interview
   routing, uncertainty statuses, causal adjudication, safety stopping,
   differentials, output schema, continuation and coding behavior differ.
3. **No proposed code is ready for an unconditional automatic mapping from the
   existing `Bipolar I` result.** `F31.1` and `F31.2` have the strongest current
   evidence coverage and need the least additional work. `F31.9` can be a
   conditional unspecified result after the parent disorder is established.
4. **The other six codes need additional characterization.** Several inputs are
   already collected, but selected-period history, depression severity,
   depression-period psychosis, mixed state and sustained recovery are incomplete.

In this report, “closest to implement” means that much of the necessary patient
evidence is already available. It does not mean that current outputs already
meet all requirements for automatic WHO code assignment.

Adding the nine constants to a dictionary is technically simple; deciding which
one a patient qualifies for is the unfinished work. The current engine emits
provisional directions, not these codes. A clinician entering a code after
obtaining missing history is a separate manual workflow, not evidence that the
automatic selector can derive the code from the existing patient answers alone.

## 2. What matches the JavaScript reference

### Core mood and energy

- Reference `mania.elevatedMood` maps to **B05**, elevated/expansive mood.
- Reference `mania.irritableMood` maps to **B16**, unusual irritability.
- Reference `mania.increasedEnergy` maps to **B07**, increased energy/activity.
- Both require elevated mood **or** irritability, together with increased
  energy/activity. Neither a symptom count alone nor impairment alone suffices.

### All seven associated features

- `grandiosity` → **B06**, inflated confidence/grandiosity.
- `decreasedNeedForSleep` → **B02**, less sleep while still energetic.
- `pressuredSpeech` → **B08**, increased/faster speech.
- `racingThoughts` → **B09**, racing thoughts/flight of ideas.
- `distractibility` → **B11**, distractibility.
- `increasedGoalDirectedActivity` → **B12**, increased plans/projects/activity.
- `riskyActivity` → **B13**, risky/high-consequence behavior.

All seven are counted. Both implementations require three associated features,
or four when irritability is present without confirmed elevated mood. B07 is a
core requirement; it is not an eighth associated feature. B12 contributes one
associated feature. Depressive symptoms do not add manic feature points.

### Duration, consequences and baseline

- `durationDays` → **B03**.
- `markedImpairment` → **B20**.
- `hospitalization` → **B21**.
- `psychosis` → **B22**, for the assessed activation period.
- `clearChangeFromBaseline` → **B04**.

Both use the supplied reference's duration gate: at least seven days **or**
hospitalization **or** psychosis. Both require marked impairment,
hospitalization or psychosis for the consequence gate. Both require observable
baseline change. The exceptions do not replace mood, energy, feature count or
baseline evidence. This confirms reference parity, not independent approval of
that duration exception for every WHO coding use.

### Provisional Bipolar I direction and exclusions

Qualifying mania can support the current provisional Bipolar I direction
without a depressive episode. A likely substance/medication or medical causal
alternative can hold that primary direction. Unresolved exclusions remain
visible rather than becoming negative answers.

The reference accepts already-interpreted `substanceOrMedicationLikely` and
`medicalConditionLikely` inputs. The application instead asks exposure and
timeline questions, then uses evidence-linked clinician LIKELY/UNLIKELY/
UNRESOLVED adjudication. Substance and medication are assessed separately.
Exposure YES alone is not likely causation.

### Psychosis outside mood episodes

The reference's `psychosisOutsideMoodEpisodes` corresponds to **P03**. The
application also collects lifetime presence/mood overlap where needed and P05
duration when outside-mood occurrence is endorsed. Both can raise a
schizophrenia-spectrum differential without automatically blocking Bipolar I.
The application does not establish a spectrum diagnosis from P03/P05 alone.

## 3. Comparison evidence

The pasted JavaScript `evaluateManicEpisode()` was executed directly using Node
and compared with Python `manic_gate_criteria()` through an explicit field/value
adapter. The application was not edited to run this comparison.

**6,272 cases; zero mismatches** in:

- Manic episode `met`.
- Confirmed feature count.
- Required feature count.
- Duration gate.
- Consequence/severity gate.

The 6,144-case matrix varied elevated mood, irritability, energy, feature count,
duration (including unknown, short and qualifying values), all combinations of
the three severity markers, and baseline confirmation. A further 128 cases
covered every combination of the seven associated features at fixed qualifying
core/duration/severity/baseline values.

Boundary: B01 was open, findings described one selected period, and no archived
B24 conflict was supplied. This comparison does not establish full-workflow,
LLM extraction, clinical or coding equivalence. The full current backend suite
also passed: **271 tests**. Automated model responses and hosted database calls
are mocked; local file persistence is exercised by the regression suite.

## 4. Differences that remain

### Routing and selected-period assessment

The application asks the first unanswered item on its active fixed route, with
conditional branches. It is not an implementation of the separate JavaScript
missing-evidence `nextQuestion()` selector. B01 opens activation details on YES
or UNSURE; a NO skips them.

B03 selects one activation period. B23 dates it as current/ended/uncertain.
Every activation criterion question concerns that period. **B24 is retired**;
new mania/hypomania assessment does not require a global clustering answer.
Older contradictory/uncertain B24 answers remain timeline-review evidence.
B25 reports other periods but does not evaluate their symptoms or establish
another manic episode. D21 dates a separately assessed depressive period.

### Unknown values and interpretation

The application records uncertainty, computes confirmed/possible symptom
counts, and can remain clinically incomplete after all route questions are
answered. Historical psychosis does not become current psychosis. Current
activation and current depression do not automatically establish a mixed episode.

The reference's code selector uses `present(current.psychosis) ? with : without`.
That would select “without” when psychosis is unknown. Its unspecified fallback
also assumes the parent diagnosis is already justified. These shortcuts should
not be copied into an automatic coding layer.

### Causation by period

When activation opens, the current health questions cover that selected
activation period. They do not clear contributors to a different current or
historical depressive period. The report preserves this depressive-period gap.

### Safety

The reference makes intent, plan, inability to remain safe, or severe agitation/
danger sufficient for immediate escalation. The application records intent
(SR04), plan (SR03) and ability to remain safe (SR13), but its urgent-stop
decision primarily follows SR13 NO/UNCERTAIN. SR13 YES can resume interviewing
while retaining a safety-triggered flag. There is no complete equivalent of the
reference's standalone severe-agitation/danger input in the live MVP.

### Other reference outputs

The current engine does not implement `selectCurrentCode()`, the exact ranked
five-item alternative list, the same confidence calculation, the exact schema/
coding-profile metadata, or the same optional continuation and clinician-
validation object. Existing sign-off and review features should not be described
as an exact implementation of `applyClinicianValidation()`.

## 5. Shared requirements before code selection

**Reference matching and WHO code eligibility are separate checks.** WHO F31
requires qualifying episode history; a first single manic episode falls under
F30. Current-episode labels require the relevant current syndrome. Mixed and
remission categories add temporal/course requirements. The existing reference-
style predicate is not itself a complete WHO clinical criteria implementation.
[WHO clinical descriptions and diagnostic guidelines, F30–F32](https://www.who.int/docs/default-source/classification/other-classifications/9241544228_eng.pdf#page=125)

The coding layer should therefore require:

1. A documented diagnostic-criteria profile, separate from `WHO_ICD10` as a
   coding dictionary. The current reference's short-duration exception needs
   an explicit eligibility decision rather than automatic reuse for WHO codes.
2. Qualifying and distinct episode history. Reuse a historical depressive
   assessment only when it actually supplies compatible evidence; do not count
   B25 YES or overlapping symptoms as proof of another qualifying episode.
3. Explicit current-state evidence. B23 and D21 help; neither establishes every
   possible current episode or recovery state.
4. Relevant exclusions and competing formulations reviewed for the episode
   being coded. An unresolved differential must remain visible.
5. Explicit psychosis status where the proposed code distinguishes presence
   from absence. Unknown never selects the nonpsychotic branch.
6. Code, evidence, outstanding gaps and clinician review status returned
   together. If eligibility is unestablished, return an uncoded provisional
   formulation instead of forcing one of these nine values.

## 6. Code-by-code readiness and how to obtain missing information

All proposed questions below are **draft examples for review**, not new live
items, validated instruments or a complete diagnostic protocol. An affirmative
history or experience screen opens characterization; it does not alone prove
an episode or psychosis.

### F31.1 — Current episode manic without psychotic symptoms

**Readiness:** closest to implement with guarded eligibility; not unconditional.

**Already available:** selected-period manic features and count, B03 duration,
B04 baseline change, B20 disruption, B21 hospitalization, B23 current timing,
B22 explicit absence/presence/uncertainty, activation-scoped causal review and
outside-mood psychosis review.

**Still needed:** authenticated separate episode history, WHO eligibility review,
and explicit absence of psychotic symptoms in the current manic period. A broad
screen denial and any conflicting evidence need clinical interpretation.

**How to obtain it:** reuse existing historical depression evidence if adequate;
otherwise ask: “Before this current period, was there a separate period of low
mood/loss of interest or unusually high/irritable mood?” Establish when it
occurred, duration, symptoms, impact and separation from the current period.
Have the clinician validate whether it qualified. B22 must be ABSENT for the
current period; UNCERTAIN or unasked does not select F31.1.

### F31.2 — Current episode manic with psychotic symptoms

**Readiness:** closest to implement with guarded eligibility; not unconditional.

**Already available:** the same activation evidence, with B23 CURRENT and B22
PRESENT supplying current-period experience evidence.

**Still needed:** the same history/profile/exclusion checks, plus clinical
characterization of the unusual experiences. B22's broad patient screen is not
itself proof that a belief/perception is a delusion or hallucination.

**How to obtain it:** use the history branch above. When B22 is positive, ask
what happened, whether it belonged to this period and whether it is ongoing.
The clinician evaluates the phenomenon and alternatives. Existing P03/P05
inform outside-mood differential review rather than establishing this code.

### F31.9 — Bipolar affective disorder, unspecified

**Readiness:** a conditional option once the parent disorder is established;
not a default for insufficient evidence.

**Already available:** a provisional direction, assessed-period evidence,
timing, exclusions and missing-information list.

**Still needed:** support for the parent bipolar category and an explicit reason
why current classification remains unspecified.

**How to obtain it:** a clinician history/record review can establish the parent
condition without introducing a new symptom questionnaire. Record the evidence
and the unresolved classification detail. If the parent category remains
uncertain, keep `code=null`. F31.9 must not hide likely causation or an unresolved
alternative by pretending the bipolar category has already been established.

### F31.0 — Current episode hypomanic

**Readiness:** additional episode information needed for this Bipolar I-only slice.

**Already available:** selected-period hypomania rule inputs, B23 timing,
baseline change and explicit severity markers.

**Still needed:** a current hypomanic period and a separately established past
manic period to retain the requested clinical Bipolar I scope. WHO F31.0 itself
is a broader current-episode category, not an exclusively Bipolar I label.
[WHO F31.0 guidance](https://www.who.int/docs/default-source/classification/other-classifications/9241544228_eng.pdf#page=129)

**How to obtain it:** when the selected period is current and hypomanic, use B25
to identify another candidate, then ask: “Was there a separate earlier period
that caused major disruption, admission or unusual experiences?” Characterize
its mood, energy, associated changes, duration, baseline and causation. Do not
infer mania from hospitalization alone. Record this past episode separately;
reusing the same B IDs must not overwrite current-period answers. A clinician
history summary can be a smaller first implementation than a repeated interview.

### F31.3 — Current mild or moderate depression

**Readiness:** depression-severity and eligibility characterization needed.

**Already available:** depressive domains, D19 clustering, D20 duration, D21
timing, F07 global impact, and selected historical activation evidence.

**Still needed:** a supported mild/moderate classification, appropriate history,
depressive-period contributor assessment and review of any psychosis that could
change the formulation. F07 “manageable” does not define depression severity.
The existing five-of-nine screen is not a WHO severity algorithm.

**How to obtain it:** reuse existing positive/negative depressive findings. Add
frequency/persistence and intensity to endorsed symptoms, and characterize work,
relationships, routine tasks and self-care. Draft clarifiers include “During the
low period, how often were these symptoms present?” and “What could you still
manage, and what did you have to stop or get help with?” Review confidence and
future outlook if not captured, and assess depressive-period unusual experiences
and contributors. Derive severity through the selected criteria profile and
clinician review, not one answer or a score label alone.

### F31.4 — Current severe depression without psychotic symptoms

**Readiness:** severe-depression and depressive-period psychosis information needed.

**Already available:** the same depressive screen and global-impact answers.

**Still needed:** evidence supporting severe depression, explicit nonpsychotic
status for that depressive period, compatible history and its causal assessment.

**How to obtain it:** extend the severity questions above to the intensity of
symptoms, basic functioning and help required. Ask explicitly about unusual
experiences during that low period and obtain clinical review. A historical
B22 ABSENT cannot establish absence of psychosis during current depression.
Neither F07 major disruption nor a high domain count alone supplies the code.

### F31.5 — Current severe depression with psychotic symptoms

**Readiness:** severe-depression and depressive-period psychosis information needed.

**Already available:** depressive symptoms and a broader lifetime/mood-timing
psychosis review, but B22 is activation-specific.

**Still needed:** severe depressive syndrome and clinically characterized
psychotic symptoms linked to the current depressive period, with relevant
history, contributors and alternative formulations reviewed.

**How to obtain it:** use the depression severity extension. Ask “During that
same low-mood period, did you hear, see or strongly believe things that others
said were not happening or were very unlikely?” Follow up with an example,
timing and persistence; have the clinician characterize the finding. Global
P02 YES or historical B22 PRESENT cannot substitute for that period linkage.

### F31.6 — Current mixed episode

**Readiness:** mixed-episode characterization needed.

**Already available:** separate depressive and activation symptom findings and
broad current/past timing. This does not establish a mixed episode.

**Still needed/how to obtain it:** establish overlap or rapid alternation,
relative prominence and duration within the current episode; retain appropriate
history and exclusions. Draft questions: “Were the low mood and increased
energy happening together, or switching within hours or days?” “For how much
of that period were both kinds of symptoms prominent?” “How long did that
pattern last?” WHO mixed guidance includes prominence and a two-week episode
requirement. Past mania plus current depression is not enough.
[WHO F31.6 guidance](https://www.who.int/docs/default-source/classification/other-classifications/9241544228_eng.pdf#page=130)

### F31.7 — Currently in remission

**Readiness:** current recovery and sustained course information needed.

**Already available:** D21/B23 can establish that the assessed periods ended.

**Still needed/how to obtain it:** establish current residual symptoms,
functioning, intervening/new episodes, qualifying history and how long recovery
has persisted. Draft questions: “Since that period ended, have significant low
mood or unusually high/irritable energy continued or returned?” “How long have
you been back to your usual functioning?” “Have there been new periods in
between?” WHO describes several months without significant mood disturbance;
do not invent a fixed month cutoff without a chosen operational policy.
[WHO F31.7 guidance](https://www.who.int/docs/default-source/classification/other-classifications/9241544228_eng.pdf#page=131)

## 7. Existing inventory items that could help

The full inventory contains **E01–E06** for episode count, boundaries, recovery,
other depression/activation and important episode details. **MX01** can open
mixed-symptom clarification. These are not in the live MVP registry/route.
Simply having their text in `inventory.py` does not collect their answers or
make them diagnostic evidence. MX01 alone would not establish a mixed episode.
The clinician-only P04 addresses content congruence, not all missing syndrome
or timing information. It is not a necessary new patient question merely to
choose between the four-character psychosis branches shown here.

Any activation of these items needs normalization, scope, routing, progress,
storage and rules connected. For a second period, preserve a separate structured
history entry/assessment rather than overwriting current B/D answers.

## 8. Smallest practical sequence of future work

1. **History and coding eligibility:** add a clinician episode-history review
   tied to the existing evidence. Establish what WHO criteria/coding policy is
   being applied and how current/past boundaries are verified.
2. **Guarded F31.1/F31.2 selection:** reuse current activation and B22 answers;
   withhold the code when history, current state, psychosis interpretation or
   eligibility remains unresolved. No new B24 is needed.
3. **Conditional F31.9:** require parent-category support and a documented
   unspecified reason. Preserve all uncertainties and review state.
4. **Depressive coding:** add severity, depression-specific psychosis and
   depression-scoped causal assessment once, then support F31.3/F31.4/F31.5.
5. **Other current/course states:** add historical-mania/current-hypomania
   separation for this Bipolar I slice, then mixed and sustained-recovery branches.

For complete reference-workflow parity, separately align the safety policy,
ranked alternatives, continuation/refusal behavior, validation payload and
versioned output contract. These are not solved merely by adding an ICD selector.

This can be done incrementally. The paused configurable-disorder migration is
not a prerequisite for beginning the clinician history/eligibility work.

## 9. Worked examples

- **Current qualifying mania; B22 ABSENT; no earlier qualifying episode established:**
  the reference-style engine may return Bipolar I direction. Do not automatically
  emit F31.1. First resolve the history/category eligibility gap.
- **Current qualifying mania; B22 PRESENT; separately authenticated past episode:**
  F31.2 is a candidate after profile, phenomenon, causation and differential review.
- **Historical mania; current depression; eight reported depressive domains:**
  F31.3/F31.4/F31.5 cannot be selected from the count alone. Severity,
  depression-period psychosis and contributors remain separate questions.
- **Clinician-established bipolar disorder; current episode not classifiable:**
  F31.9 may be a supported unspecified result. An uncertain bipolar diagnosis is
  a different situation and can remain uncoded.
- **Historical mania; current five-day activation without mania-level severity:**
  the current single-activation assessment cannot establish both periods by
  combining their answers. Separate history can make F31.0 assessable for this slice.
- **Both selected periods ended:** this alone does not establish F31.7.

## 10. Local source anchors

- [Live questions, retired B24 and ordering](../../backend/karma/mood_mvp_questions.py)
- [Episode, diagnosis and assessment-status rules](../../backend/karma/mood_rules.py)
- [Exposure and clinician causal adjudication](../../backend/karma/causality.py)
- [Psychosis timing and differential](../../backend/karma/psychosis.py)
- [Safety disposition](../../backend/karma/session.py)
- [Per-answer period scope normalization](../../backend/karma/normalizer.py)
- [Full inventory, including inactive E/MX/P items](../../backend/karma/inventory.py)
- [B24 retirement tests](../../backend/tests/test_activation_question_scope.py)
- [Summary alignment tests](../../backend/tests/test_summary_alignment.py)

The relative links above are intended for repository browsing. The supplied
reference was the attached JavaScript beginning `import { CODING_PROFILE,
bipolarOneCodes } from "./coding.js";` (attachment `d6fce96c-e231-40c9-a373-1b3686edf7f5`).
