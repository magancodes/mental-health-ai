# Karma AI — backend

FastAPI service for the mood pre-consult. The live interview is the Mood MVP in `mood_mvp_questions.py`: one approved question per turn, a normalizer that turns the patient's free text into a structured value, and `mood_rules.py` for the provisional clinician result. Language calls go to **OpenRouter** when `OPENROUTER_API_KEY` is set, otherwise **Azure OpenAI**. The chat client is `azure_client.py` either way.

Nothing here diagnoses. Outputs are provisional and keep the question ids they came from.

New interviews use `pmdd_menstrual_exclusions_v1`, retaining the PDD review pathway and
menstrual applicability screening after the existing safety/lifetime-mania priority.
PM00 asks “Have you had menstrual periods within the past year?”; applicability
is not inferred from age, sex or gender. YES or UNSURE opens PM01. No repeated
menstrual relationship skips PM02–PM04; other timing or uncertainty retains them.

The existing PM01–PM04 turns now use the shared form component with detailed
options: final-week onset versus worsening, improvement within a few days versus
later/none, minimal postmenstrual symptoms versus milder but still significant,
and a majority of cycles during the previous year versus half/fewer or uncertainty.
The exact questions/options are supplied by `menstrual_timing.py` only for the
new route. Saved `pmdd_intake_v1` interviews retain their original Yes/No/Not sure
questions, wording and screening meanings; broad historical YES answers never
become exact timing evidence.

Detailed `menstrual_timing` findings, quotes and context hashes survive save/resume.
The report, clinician CDS and packet expose `menstrual_context`, with each timing
finding met/not-met/unresolved/not-assessed. Changed applicability or onset-pattern
evidence makes dependent timing answers stale without erasing them. Uncertainty
counts as answered but never as an established timing criterion. Typed/voice replies
use scoped normalization; vague “soon”, “much milder” or “most months” cannot establish
the stronger timing requirements. The context is retrospective and does not establish
PMDD, PME, symptom thresholds or prospective confirmation. Daily ratings, new safety
policy and clinician-validation changes are not added.

The symptom route adds independent premenstrual fields to D01/D02/D03/D04/D10/D12,
and to B16 or A01_DEP/A01_ACT when those mood branches are asked. Existing episode
and chronic values, directional details and quotes stay separate. The shared form
works without a chronic pattern or a qualifying MDE. An explicit existing quoted
finding with the required menstrual scope and symptom qualifier can be reused;
a bare episode score never supplies menstrual evidence. Otherwise PM_REVIEW asks
only the missing menstrual domains, including irritability/anxiety when their
ordinary mood branches are closed or were already asked before menstrual screening.
It never writes another question's episode answer.

PM05 (marked lability), PM06 (overwhelmed/out of control) and PM07 (physical symptoms)
cover the remaining content. Shared appetite wording includes food cravings.
Each premenstrual field records qualifying final-week presence and whether that
symptom clears, persists or has an unclear postmenstrual course. Options can refer
to the timing pattern already reported. Changed timing makes menstrual evidence
stale while preserving episode/chronic findings; focused clarification replaces
repeating the full episode symptom interview. UNCERTAIN remains distinct from ABSENT.

`menstrual_symptoms` in the report, clinician CDS and packet exposes eleven grouped
domains, total/core confirmed and possible counts, per-source quotes and conflicts.
At least five domains including one of the four core affective domains supports
the symptom threshold only. Multiple physical complaints count once; depressed
mood/hopelessness/self-deprecation form one core domain. Additional MDE domains
such as suicidality, guilt or psychomotor changes never inflate this count.
A clinician panel shows the findings. Symptom counts do not establish PMDD/PME,
impairment, causal exclusions or prospective confirmation. Older intake/timing
routes keep their original forms and question sequence.

F07/F08 now append a menstrual-pattern interference/distress field when attribution
is missing. The original episode and conditional chronic controls stay independent.
Menstrual options distinguish no/minimal impact, noticeable but not significant
interference, significant interference and major disruption; distress distinguishes
significant, mild, absent and uncertain. Existing episode/chronic thresholds are
unchanged. Three-valued OR is reused: either supported finding meets the impact
criterion, both explicitly absent fail it, and remaining combinations are unresolved.

Explicit, symptom-attributed premenstrual impact in already captured quotes can
supply the finding without asking again; unscoped impact, symptom severity alone
and unrelated work difficulties cannot. If only menstrual attribution needs later
clarification, the same F07/F08 turn shows only that field and preserves the original
episode/chronic values, questions and quotes. Changed menstrual context makes the
scoped finding stale and reopens this clarification. Save/resume, the report,
clinician CDS and packet retain `menstrual_impact` and its sources. The clinician
view displays the significant-impact criterion separately from symptom counts.
Older saved symptom routes retain their original F07/F08 forms.

The differentiation route reuses the same symptom forms with two additional mood
options: symptoms confined to the premenstrual/early-menstrual window with minimal
symptoms throughout the rest of the cycle, or clinically important persistent
symptoms with premenstrual worsening. The older postmenstrual-improvement option
keeps its original meaning and never proves whole-cycle remission. Physical
complaints alone cannot establish an underlying mood disorder or mood PME.

PM_COMPARE asks only unresolved outside-window relations for already reported
mood/anxiety domains, plus a catch-all for other clinically important mood/anxiety
symptoms. Options distinguish minimal/absent, persistence with/without extra
premenstrual worsening, unclear worsening, separate outside-window episodes and
uncertainty. PM_DEP_REL, PM_ACT_REL and PM_CHRONIC_REL compare the same already
assessed mood period/pattern with the menstrual window when the relevant findings
exist. No MDD/PDD/bipolar interview restarts. Explicit prior period-specific cycle
relations are reused; historical episode presence or duration never proves cycle
independence. Unavailable menstrual timing and uncertainty remain unresolved.

`menstrual_differentiation` in reports, clinician CDS, packets and the clinician
view preserves symptom sources, period relations and the existing assessments.
Persistent symptoms with explicit worsening support a PME pattern; persistence
alone or separate episodes do not establish PME or identify the underlying disorder.
Cycle-independent activation flags the bipolar pathway. Depressive/chronic findings
retain their existing MDD/PDD assessment and exclusions. Confined or contradictory
period relations require review without discarding the original evidence. Existing
primary labels are preserved; these routes do not create PMDD or a new underlying
diagnosis. Context changes invalidate comparisons while retaining saved quotes.
Older routes retain their previous questions/options. The consolidated PMDD result
and menstrual-specific exclusions are described below. Prospective tracking remains
deferred; no YMRS, QIDS, diagnosis codes or safety/validation policy changes are added.

`pmdd_assessment` now consolidates the existing timing, symptom, impact and
outside-window evidence into independent criterion states, quoted sources,
confirmed/possible symptom counts, missing information and alternative routes.
It uses the complete differentiation route without adding any interview questions
or changing old answer meanings. Final-week worsening alone does not establish
onset of the qualifying syndrome. Contradictory symptom-specific course remains
unresolved even when a broad timing answer is positive. Ordinary or low-impact
premenstrual symptoms do not produce a PMDD pattern label.

A supported retrospective pattern has status
`provisional_pattern_pending_confirmation`; this is distinct from a diagnosis.
Point 6 remains deferred: prospective evidence is `not_assessed`, the confirmed
cycle count is null (not a fabricated zero), and retrospective answers cannot
produce prospective confirmation. On saved pre-exclusion routes, menstrual-specific causal exclusions remain
unresolved; existing episode negatives are supporting evidence only. No PMDD diagnosis is established or confirmed, and
interview completion never clears these outstanding requirements.

`consolidated_formulation` preserves the mood-episode, PDD, adjustment and PMDD
assessments and explains the working review focus and outstanding alternatives.
The existing primary mood label and criteria remain intact. A separate PMDD or
PME pattern can supply the review focus when no primary mood outcome is supported,
or appear alongside the existing mood formulation. Safety retains priority.
Clinician CDS, the record, packets and patient summary reflect the provisional
menstrual finding. Patient summaries omit diagnosis codes. An assessment-version
upgrade refreshes cached reports/narratives on restoration without replacing
answers or clinician corrections. Prospective tracking, YMRS/QIDS and clinician-validation policy changes remain deferred.

The menstrual exclusion route adds `menstrual_pattern` as an explicit causal
scope alongside assessed activation/depression. SUB*/MED*/MEDC* prompts use
menstrual-specific wording and their existing response controls. Unsupported
scope names fail instead of silently selecting depression. On a live exposure
screen, applicable menstrual attribution is added alongside the existing episode
and conditional chronic fields, once per source. When those earlier screens were
already answered before menstrual applicability was known, only the missing
menstrual screen is asked at the end of the same pathway.

Previously recorded exposure/condition details (including names and dates) are
shown verbatim with their source IDs. Patients indicate whether each recorded
item overlapped the menstrual presentation and add only missing/corrected details.
Original episode/chronic answers are preserved. Menstrual-specific onset,
previous cessation/treatment response, persistence and unexposed-cycle evidence
are collected through the existing conditional causal question sequence. Exposure
or chronological overlap never assigns causation. No cessation/recovery follow-up
is asked when the relevant change or recovery did not occur.

`menstrual_exclusions` reuses `evaluate_exclusions()`: scoped negative screens can
clear a source; positive/uncertain exposure requires clinician interpretation.
The existing causality-review endpoint and clinician controls now accept the
menstrual scope, with evidence hashes, audit history and persistence safeguards.
Names/dates, symptom context or menstrual timeline changes invalidate that review.
Menstrual-only causal answers do not invalidate episode/chronic causal reviews.
A clinician-supported causal alternative holds primary PMDD and supplies a secondary
review route without changing the existing mood diagnosis. Negative episode screens
and episode/chronic clinician decisions never clear menstrual exclusions.

PMDD criterion states, consolidated formulation, clinician CDS, packets and patient
summaries read the menstrual-specific result. Older saved routes retain their
previous questions and pending menstrual exclusions. Prospective confirmation
remains deferred, and cleared exclusions alone do not establish PMDD. No YMRS/QIDS,
diagnosis codes, safety policy or general validation-policy changes are added.

Current full mania has priority in episode selection when a separately assessed
depressive period is also current. This requires the existing full mania criteria
and explicit CURRENT activation timing; a lifetime screen, hypomania or uncertain
mania timing does not establish this priority. The depressive findings and their
causal evidence stay independent. Existing activation-scoped anxiety/mixed-feature
questions supply specifier evidence; co-current MDE does not establish mixed features.
The assessment version refreshes cached classifications without changing answers
or clinician audit history. Safety, causal holds and clinician validation retain
priority over the final diagnosis.

PDD01 separately asks whether
mood was low, sad or empty for most of
the day, more days than not throughout a sustained period. Known ages under 18
receive wording that also permits persistent irritability; adult and unknown-age
wording assesses depressed mood only. Both frequency dimensions must be
established; duration alone such as “depressed for years” remains uncertain.
The normalizer records only the current question's answer and quoted evidence.

`chronic_mood` in the report, clinician CDS and packet exposes supported,
absent, uncertain or not-assessed frequency, the question/evidence and age scope
at assessment. These survive save/reload. This finding does not change MDE
counts, establish chronic duration, or diagnose PDD. Existing saved interviews retain their original route;
safety interruptions and urgent stops retain precedence. No QIDS intake is added.

Supported PDD01 frequency
opens one conditional PDD02 duration question unless its own quoted reply
already resolves the timeline. Negative/uncertain frequency skips PDD02.
The duration answer stays verbatim; the model does not turn vague history into
an estimated day count. Explicit durations, numeric ranges, years-and-months
durations and ISO date intervals are interpreted conservatively. Approximate,
conflicting, other-period or unsupported date wording remains unresolved for
clinician review. A supplied range crossing the cutoff remains unresolved.

`chronic_mood.duration` records the original timeline, bounded interpretation,
source question, age, required years and met/below-threshold/unresolved status.
Adults require two years and known ages under 18 one year; missing age never
defaults to adult. Dated intervals use calendar anniversaries. M03 and D20
remain separate and never establish this duration. A reference date in Indian
local time is saved for “since” timelines, so reloading does not change their
duration. Explicit duration in PDD01 is reused; PDD02 becomes stale if the
parent answer changes. UNSURE remains answered, without repeated questioning.
Frequency-only and duration-only saved interviews keep their original routes. These two findings
do not establish the remaining PDD criteria or change episode diagnoses.

Safety (D18 and any indicated
ladder) and the existing lifetime-mania priority run before chronic anchors.
PDD01/PDD02 move ahead of the depressive symptom questions; no question ID is
added for associated chronic features. When chronic frequency and age-adjusted
duration are supported, D03/D04/D10/D12/D14 receive an `answer_form` in the
patient session payload. Otherwise their original episode-focused wording and
chips remain. Existing saved routes retain their original sequence and controls.

The paired controls record the particular depressive period separately from
the chronic low-mood pattern. Episode positives retain nearly-every-day wording;
chronic choices refer to symptoms while feeling low. The D14 turn separately
records episode worthlessness/guilt, chronic low self-esteem and chronic
hopelessness. Neither chronic self-view item supplies the episode symptom.
Sleep/appetite/energy direction details remain episode-specific and use the
existing details machinery. Insomnia patterns do not imply reduced total sleep.
The shared controls include uncertainty; unresolved details stay in clinician
review without another symptom turn. No second PDD symptom interview is introduced.

Exact form replies are deterministic readable labels, with independently quoted
`chronic_features` in each existing question payload. Typed answers use a scoped
schema; ambiguous period attribution remains unknown. `chronic_mood.associated_features`
counts only the six PDD domains, with two required and explicit unknown bounds.
Original single-period answers never become chronic evidence. Changed chronic
anchors invalidate the chronic sidecar while retaining episode findings for
review. Full form evidence, scope hashes and current controls survive reload.
Both patient intake screens render the controls; the clinician view and packet
show the six findings separately.

After the shared symptom turns, supported chronic mood and duration open one
PDD03 question about the LONGEST interval entirely free of the chronic mood
and associated symptoms within the assessed span. Negative/uncertain chronic
mood, insufficient/uncertain duration and older saved routes skip this branch.
Explicit longest fully symptom-free evidence in PDD01/PDD02 is reused with its
original source instead of inventing an answer to PDD03. A labeled gap clause
is separated from total chronic duration while the complete original timeline
is preserved. E03 keeps its shortest-MDE-recovery wording, scope and boundary.

`chronic_mood.persistence` exposes the reported interval, bounded interpretation,
evidence, conflicts and met/not-met/unresolved state. Exactly two months is
allowed; a longer interval does not meet persistence for that assessed span.
This calls for clinician timeline review rather than automatically excluding
all lifetime PDD or rerouting to MDD. Improvement, residual symptoms and lack
of a full MDE do not establish a fully symptom-free interval. Near-cutoff day
counts without dates remain unresolved because two calendar months vary in
length. ISO date intervals use calendar month boundaries. Ranges, open bounds
and uncertainty are retained; a valid narrower range can clarify earlier
uncertainty, while conflicting evidence stays visible for review.

PDD03 uses verbatim text and approved chip labels without a model estimating
its duration. Its reference date and evidence hash survive reload. Changed
chronic anchors or associated findings invalidate the interval; changes to an
unrelated episode-only answer do not. An uncertain gap answer is not repeatedly
asked. The clinician view and packet display persistence alongside the earlier
criteria.

F07/F08 reuse the paired controls to collect impact in both periods when chronic
mood and age-adjusted duration are established. Without that context, their
original episode wording and chips remain. No extra question ID or interview
turn is added. F07 retains minimal/clear-but-manageable/major/uncertain function
levels; F08 retains significant-distress yes/no/unsure. Each row explicitly ties
impact to that period's mood and related symptoms. These impact findings have
no nearly-every-day frequency requirement and never increase symptom counts.

`chronic_mood.impact` exposes separate, quoted chronic functioning and distress
findings plus the three-valued OR shared with the existing MDE impact gate.
Either positive resolves the criterion; both explicit negatives are required
for a negative result. Unknown or unasked findings stay distinct. Episode
answers never fill the chronic sidecar, nor does chronic impact satisfy an MDE
gate. Typed replies require period-specific mood/symptom attribution; generic
or unrelated problems alone remain unresolved. Exact form labels are handled
deterministically through the existing normalizer and patient controls.

Impact is stored in `chronic_impact` sidecars with their own context hash, kept
separate from the six associated domains. Chronic-anchor or associated-symptom
changes invalidate these sidecars while retaining episode answers for review.
Changing impact alone does not invalidate the earlier gap finding. Full quotes,
scope, current controls and criterion state survive save/reload. Older saved
routes retain their original F07/F08 controls. The clinician view and packet
show chronic impact separately.

The `pdd_mde_course_v1` route adds one conditional PDD04 course question
after existing episode-history questions, when chronic mood and age-adjusted
duration are established. It also runs when no full MDE qualifies and alongside
an established MDE. Earlier saved routes retain their original questions.
Existing current-period MDE criteria constrain the choices; lifetime episode
counts and recovery answers are preserved as supporting history without being
mistaken for evidence about the course window.

`chronic_mood.course_assessment` distinguishes pure dysthymic, persistent full
MDE, and intermittent MDE with or without a current episode. The review window
is the preceding two years, separate from the age-adjusted minimum chronic
duration. Intermittent course with a current episode requires a reported stretch
of at least eight weeks below full MDE threshold; residual chronic symptoms can
remain. This is different from PDD03's completely symptom-free intervals.
Historical windows, short or unclear breaks and uncertainty stay unresolved.
The definitions follow the [government-hosted SCID instrument](https://www.reginfo.gov/public/do/DownloadDocument?objectID=163084301).

The existing MDE evaluator independently establishes current status only when
the assessed period is current. A past episode never establishes current absence
or presence. Without that independent finding, course remains patient-reported
and requires targeted clinician validation. Contradictions retain both findings
and leave course unresolved. Exact form choices use readable labels without a
model; vague chronic-duration language cannot establish a course pattern.
The complete question, evidence, saved review window and context hash survive
reload; changed episode or chronic anchors reopen the course assessment.
Clinician CDS, the doctor view and packet expose the course separately from
single/recurrent MDD. This overlay does not assign a PDD diagnosis/code or alter
the primary episode diagnosis. Bipolar/psychosis/causality exclusions and
clinician validation remain required before a PDD conclusion.

The `pdd_result_adjustment_v1` route adds a consolidated
`pdd_assessment` with criterion states, original timeline evidence, course,
missing information, alternative pathways and explicit pending clinician review.
Core support produces a PDD candidate, not a confirmed diagnosis/code. Failure
of an assessed core criterion is separate from missing or uncertain evidence.
Lifetime mania/hypomania, psychosis outside mood and causal alternatives retain
their existing pathways. Episode-specific negative exclusions cannot clear the
full chronic period. `diagnostic_completion` distinguishes finished interview
answers from diagnostic validation. Onset, severity, remission and PDD-specific
specifiers remain explicitly deferred/not assessed (point 7).

ST01 asks whether the low-mood symptoms developed in response to an identifiable
stressor. No/unsure skips follow-ups, with uncertainty preserved. Yes opens ST02
(event, onset dates/wording, prior symptoms and explicit attribution to previously
assessed periods/impact) and ST03 (whether the stressor OR its consequences
continue). ST04 appears only if both have ended, collecting the end timeline and
post-stressor symptom persistence. This adds one gate and at most three
follow-up turns, with no repeated depression symptom inventory. Earlier saved
routes keep their original question set.

Stressor forms use readable text/select fields in the existing patient control.
Exact form replies normalize deterministically; natural replies retain quoted
evidence without invented dates or timing categories. Explicit dates are checked
against selected onset/persistence categories using calendar boundaries; conflicts,
future dates, approximate wording and uncertainty stay visible. Full form text,
typed fields, reference dates and dependency hashes survive reload. Changed
stressor/period anchors reopen dependent turns and retain earlier evidence.

`adjustment_assessment` checks DSM-based reported onset within three months and
the six-month boundary after BOTH stressor and consequences end. Ongoing
consequences are handled separately. These boundaries follow the
[Veterans Affairs Canada DSM-based guideline](https://www.veterans.gc.ca/en/mental-and-physical-health/mental-health-and-wellness/compensation-illness-or-injury/disability-benefits/entitlement-eligibility-guidelines/az-index/adjustment-disorder).
Existing functional impairment is reused only after explicit same-reaction
attribution. Generic significant distress is not automatically disproportionate
distress. A stressor alone never creates an adjustment diagnosis/differential;
supported timing, continuing/ended course and attributed impairment can produce
a consideration for clinician review. Current mood criteria, exacerbation of
pre-existing symptoms, culturally/contextually disproportionate distress,
normal bereavement/prolonged grief and relevant trauma explanations still need
clinician adjudication. A chronic reaction is recorded separately; an adjustment
route is never marked ready before competing explanations are resolved. No
automatic adjustment diagnosis/code or replacement of MDD/PDD evidence occurs.
Clinician CDS, doctor view and packet expose both assessments; patient completion
text makes pending review clear and does not expose a PDD/adjustment code.

The current `pdd_chronic_review_v1` route completes the requested age, chronic
exclusion and adjustment review integration. Existing saved route versions keep
their earlier questions and controls. AGE01 collects completed age only when it
is unavailable; the start endpoint also accepts validated demographic age and
can derive it from a recorded profile birth date. Invalid ages are rejected,
unknown ages never default to adult, and the recorded age survives reload before
PDD01 so adolescent wording remains correct.

SUB01_DEP/MED01_DEP/MEDC01_DEP reuse their existing interview turns with separate
episode and chronic exposure rows plus a verbatim chronic timing field. Each
episode value continues to drive only its own causal follow-ups. Chronic-only
exposure never becomes an episode exposure or a causal conclusion. P03 clarifies
that outside-mood experiences means outside the longer-term mood pattern too.
Clinicians use the existing causality-review controls with `chronic_pattern`
scope for substance, medication, medical and competing psychotic explanations.
Those findings resolve the corresponding PDD exclusion states. Episode-only
causality cannot automatically exclude the entire chronic pattern, and episode
reviews cannot clear it. Reviews require a clinician, ownership, a rationale,
matching evidence hash and confirmed persistence; changed evidence invalidates
them. Patient evidence and clinician findings remain separate in CDS and packets.

The adjustment panel supports SUPPORTED/NOT_SUPPORTED/DEFER determinations.
Supporting adjustment requires explicit onset/continuation findings, identified
stressor, reaction duration, clinical significance, no better explanation,
non-exacerbation and grief/trauma review. Existing full mood criteria attributed
to the same reaction must be reconciled first. Clinician timing corrections are
kept alongside original patient findings. The reaction's own duration and
clinician chronicity determination are separate from PDD's age-adjusted minimum.
A supported chronic reaction enables the adjustment alternative route. Reviews
survive reload and go stale after changes in patient evidence or relevant
competing-explanation reviews. This does not confirm PDD or alter the existing
primary episode diagnosis; the separate PDD confirmation workflow remains out
of scope by request.

PDD04 typed interval checking compares bounded durations with the existing
eight-week requirement: twelve weeks, 56 days and clearly sufficient ranges can
support the interval, while short, negated, approximate, crossing-cutoff or
unattributed durations remain unresolved. Separate shorter intervals are never
summed. Chronic symptom and impact labels for children/adolescents explicitly
include persistent irritability, with episode rows remaining separately scoped.
Safety-policy changes, point 7 and QIDS intake remain outside this update.

The Bipolar I mania duration gate follows the supplied reference: at least seven
days **or** hospitalization **or** psychosis during the assessed activation period.
The severity exceptions can satisfy duration when it is short or unknown; mood
and energy, the associated-symptom threshold, and explicit baseline change (B04
YES) are still required. This is reference parity, not independent clinical
validation. Reports expose `duration_gate` and the applied `duration_exceptions`;
the older `duration_or_hospitalization` field retains its narrower meaning for
compatibility. No ICD code is assigned by this change.

The minimal assessed-period extension keeps the existing question-ID answer
storage. B03 anchors the bipolar block to one selected period; B23 records
current/past/unsure timing, and
B25 flags other unassessed activation periods. D21 records depressive-period
timing when depressive symptoms are endorsed (a safety-only D18 endorsement
does not trigger it). Only explicit CURRENT timing supports a current-period
description. Missing timing on older records remains not assessed.
B24 has been retired from the live registry, routes and required answers.
Each activation question supplies evidence only for the period selected at B03;
B04 and B21 explicitly repeat that scope as well. Normalization retains uncertain
period attribution as unknown, with conservative guards for explicit mixed/other
period replies. No synthetic B24 YES or replacement global confirmation is added.
Historical B24 answers remain in the saved evidence and audit trail; explicit
historical NO/UNSURE answers remain timeline-review gaps without re-asking B24.
If the selected period does not establish
mania and other periods are reported, uncertain or unassessed, the result stays
Complete bipolar assessment rather than excluding lifetime mania. The generic
M03 duration cannot supply depressive duration; D20 must establish that period's
two-week threshold. B22 stays scoped to the selected activation period and
does not assess psychosis during another depressive period. This extension
does not establish remission, a mixed episode, or a second activation episode.
The live registry has 66 questions. The supplied positive-activation-psychosis
example now takes 39 questions; its archived answers remain intact. A session
paused at B24 resumes at its next live question, or closes when the route is done.
See `tests/test_activation_question_scope.py` for retirement and scoping checks.

Exclusion screens record exposure or an associated condition, not causation.
SUB01/MED01/MEDC01 YES or UNSURE opens that source's details and existing
timing/cessation/independence follow-ups. These refer to the selected activation
period when the bipolar block is open, otherwise the assessed depressive period.
Patient timelines remain evidence for clinical review; they do not automatically
establish or clear likely causation, and the interview never recommends stopping
a medicine or substance.

Reports, CDS and packets expose `assessment_status` and `missing_information`.
Established mania with unasked, uncertain or exposed-but-unadjudicated causes
retains Bipolar I with `PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS`. Negative screens
or a valid clinician UNLIKELY decision clear that source. A clinician LIKELY
decision blocks the primary mood conclusion and produces Causality hold; this
does not itself diagnose a substance-induced or medical-condition disorder.

Exclusions remain scoped to the period the health questions actually covered.
When activation was selected, its negative screens and clinician decisions do
not clear or exclude the separate depressive period. Depression's criteria/CDS
include their own exclusion status and any gap appears in `missing_information`.
The primary Bipolar I status still reflects the assessed activation; a failed
activation assessment cannot yield MDD using activation-only negative screens.
That completed interview instead retains Causality hold for depression-specific
clinical review. This does not add another episode interview or storage model.

Assigned clinicians can record LIKELY/UNLIKELY/UNRESOLVED per source with a
rationale in the Rule-out review section. The authenticated causality-review API
stores reviewer identity, time and an evidence hash in existing intake JSON.
Changed evidence makes prior adjudication stale; reload/review is required.
Saving failures are surfaced and staged changes are not applied in memory.
Record generation recovers evidence only from an unambiguous question-linked
turn, before diagnosis is computed. It never changes reviewed evidence on read
or assigns an unlinked/truncated transcript quote to a different question.
Annotation actions are limited to note/accept/rerate/ymrs at both the API and
storage helper, protecting clinical metadata from annotation-key collisions.
Existing legacy exposure holds are recomputed under the new policy. This is
the active review state, not an append-only clinical validation/audit system.

Psychosis timing is assessed after the bipolar gate/detail block and before
causal screens. B22 covers the selected activation period, while P01 covers
lifetime unusual experiences. A negative/uncertain B22 does not skip P01.
P01 PRESENT/UNCERTAIN, positive/uncertain B22, command-experience evidence,
or retained positive timing evidence opens timing assessment. When B22 is
PRESENT, its existing evidence establishes lifetime presence and mood overlap:
unasked P01/P02 are skipped, with B22 identified as the evidence source. P03
(outside mood changes) remains required. Otherwise P02 asks about mood overlap.
Previously answered P01/P02 stay visible, including contradictions. No skipped
answer is invented. P03 YES opens P05 for reported duration in days. P04 remains
clinician-completed and is not routed to patients.

The versioned policy follows the supplied reference: outside-mood experiences
raise a priority-one schizoaffective/other schizophrenia-spectrum consideration
for clinician assessment, without automatically blocking Bipolar I. No duration
threshold establishes a spectrum diagnosis. Unknown duration remains unknown;
conflicting timing answers are flagged. A fully characterized positive finding
uses `PROVISIONAL_WITH_PSYCHOSIS_DIFFERENTIAL`; unresolved timing/duration uses
`PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS` when a provisional mood label is present.
Causal holds retain precedence and the alternative remains visible. New lifetime
findings never populate B22 or imply current psychosis. Legacy unasked findings
remain not assessed. Review-only psychosis flags do not introduce an acute safety
stop; the existing acute safety protocol remains separate.

Patient summaries distinguish current, ended and uncertain/unassessed periods.
They do not use M03 to date a separate assessed episode. Summary prompts retain
complete, bounded fact rows, including timing and psychosis answers; JSON is
never cut mid-record to satisfy a character limit. Older derived cards and
rationales are invalidated when their assessment version changes.

Hypomania requires explicit negative impairment, hospitalization and psychosis
markers. Uncertain/unasked severity cannot clear lifetime mania or establish
hypomania; confirmed mania still uses sufficient positive criteria. Depressive
domain displays distinguish present, absent, uncertain and not assessed. A
grouped domain requires every member negative before displaying absent.
Mania/hypomania criteria and the activation CDS expose `severity_state` and
`severity_findings` for B20/B21/B22 as present/absent/uncertain/not_assessed.
Legacy boolean flags describe confirmed presence only; use the explicit states
before selecting episode-specific codes. Checklists show a question mark for
uncertain evidence and a dash for unassessed evidence rather than a negative
cross. Unknown findings survive packet/rationale generation and save/reload.
Older assessment/rationale versions are refreshed under this policy.

The intake evidence alignment update corrects D16 to psychomotor slowing and
D17 to agitation. Known question IDs supply canonical feature names when reading
legacy answers; the original saved payload and its review hash remain intact.
All seven activation checklist items use the same question/feature mapping as
the episode count. Uncertain associated symptoms retain possible-count bounds
and cannot turn a clinically unresolved completed interview into a negative.
Known mania-level severity excludes hypomania for that assessed period.

Patient safety questions use explicit inventory wording, including D18 thoughts,
SR02 active ideation, SR07/SR08 acts/attempt history, and SR11/SR12/SR13 current
risk/support. Normalization and the trail use the question actually asked.
Historical B22 findings create an activation review flag; they do not assert
current psychosis. Current B22 and SR10 retain existing safety flags. Pure
reassurance about staying safe does not establish a negative D18 finding.

Clinician rationale headlines/leads come from the deterministic result. A
consistency guard rejects contradictory symptom counts, a hypomania-candidate
claim when severity excludes it, or an unsupported current-psychosis assertion,
and uses the deterministic explanation. This guard targets those concrete
claims, rather than comprehensively validating all model prose. The overview
identifies whether an AI paraphrase or the rule explanation was used.
See `../docs/reviews/2026-11-11-intake-evidence-usage.md` for the live-field audit
and supplied-intake regression scope.

Patient journal summaries now keep the topic, episode timing, psychosis scope,
unresolved depressive contributors, safety-screen statement and provisional
impression in deterministic prose. AI may paraphrase only a short, grounded
opening about M00. Invalid/unsupported openings use the template. The screen is
reported as recorded rather than claiming the earlier patient wording proved
safety. Optional symptom detail yields space to clinical qualifiers and the
closing; clinical statements are never cut to meet the 900-character card limit.

Patient journal metadata and clinician rationale schema 9 use an evidence/review/
safety fingerprint. Old cards and stale rationale refresh independently of rule
versions, including through the file store and existing clinician-meta JSON.
No database schema migration is required. A model lead alone is not labeled an
AI explanation when all displayed prose came from the rules. Record Q&A keeps
complete structured JSON with bounded source text and the corrected scoping
instructions, rather than slicing JSON before late findings. Regression scope
is in `tests/test_summary_alignment.py`; hosted-model responses are mocked.

Speech clients (`elevenlabs.py`, `sarvam.py`) are in the package. The Mood MVP path does not use them. `POST /api/session/voice_stream` returns 410, and `POST /api/session/message` ignores audio fields.

## Run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then fill in keys
python karma_main.py
```

Serves on `http://127.0.0.1:8790` unless `PORT` or `KARMA_PORT` says otherwise. The Next.js app proxies `/api/*` through `app/api/[...path]/route.js`, so run both and use the Next dev server as the entry point.

`karma/static` is a reference UI at `/` and `/docs` on this process, for hitting the API without Next.

## Persistence

`notes.py` writes intakes, per-patient memory, and sign-offs. With `DATABASE_URL` (and optional `DATABASE_POOLER_URL`) that goes to Postgres — apply `schema.sql` first (`profiles`, `intakes`, `patient_memory`, `sign_offs`). With no database URL it writes `backend/data/notes.json` instead. `session.py` only holds the live session while a turn is in flight.

`auth.py` accepts the demo users below and Supabase access tokens. Profiles are the `profiles` table; the Next app syncs a Supabase session through `POST /api/auth/sync`.

## Layout

| Module | Does |
| --- | --- |
| `app.py` | HTTP API: health, auth, voice stubs, patient journal and session, clinician caseload, record, ask, sign-off. |
| `config.py` | Settings from `.env`. OpenRouter vs Azure, database URLs, unused speech keys. |
| `karma_main.py` | Uvicorn entry (`python karma_main.py` from this directory). |
| `mood_mvp_questions.py` | Mood MVP catalogue: blocks, answer kinds, wording, and which question is next. |
| `normalizer.py` | One question plus one reply. Returns a typed value and a verbatim evidence span. |
| `interviewer.py` | One conversational turn: safety scan, normalize, advance, chips, wrap-up. |
| `safety_scan.py` | Classifies a patient reply for self-harm and can open the safety block. |
| `mood_rules.py` | Provisional screening result from normalized answers. |
| `psychosis.py` | Lifetime and selected-period psychosis timing. P04 stays clinician-only. |
| `causality.py` | Substance and medical exclusion state, evidence hash, and clinician review decisions. |
| `clinical.py` | Record the console renders, including the Mood MVP decision-support payload. Model output is validated so a bad response degrades instead of breaking the page. |
| `packet.py` | Role-trimmed markdown and JSON handover. |
| `notes.py` | Intake rows, journal cards, clinician rationale text, sign-off. |
| `db.py` | Postgres access used by `notes.py` and staff lookup. |
| `session.py` | In-memory `Session` and the process-local store. |
| `auth.py` | Demo role tokens and Supabase user resolution. |
| `azure_client.py` | Chat, streaming chat, and JSON-mode calls. |
| `inventory.py` | Full clinical bank (item ids, gates, differentials, QIDS/YMRS maps). Not the list every patient is asked. |
| `questions.py` | Pathway rules and the sufficient subset for each gate, over that bank. |
| `routing.py` | Older deterministic router. Returns an approved `question_id` and a reason code. The Mood MVP turn uses `mood_mvp_questions.py` instead. |
| `elevenlabs.py`, `sarvam.py` | TTS/STT clients. Present, not called by the text interview. |

## Design notes

**The current question is normalized before the next one is chosen.** `handle_patient_message` sends only the active question spec and this reply to the normalizer. One turn fills that item; the router then skips anything already answered.

**The model does not invent the question.** Wording comes from the Mood MVP spec. The model classifies the reply and writes the conversational bridge around the approved next item.

**Safety can interrupt.** `safety_scan.py` looks at the reply alone. A positive scan opens the safety block, which takes priority over the depression and bipolar route.

**A formulation is cached on turn count.** `RECORD_CACHE` in `app.py` rebuilds the clinician record only after the conversation moves, so listing the caseload does not fan out into one model call per patient.

**Low-confidence legacy extracts are dropped.** The older multi-item extractor in `interviewer.py` discards updates below `0.5` confidence. The Mood MVP normalizer validates type and allowed values instead of that threshold.

## Tests

From the repo root:

```bash
PYTHONPATH=backend python -m unittest discover -s backend/tests -v
```

## Demo logins

Patients: `patient`/`patient` · `meera`/`meera` · `arjun`/`arjun` · `leela`/`leela` · `kabir`/`kabir`

Staff: `dr.mehta`/`mehta` · `dr.khan`/`khan` · `nurse.ria`/`ria` · `admin`/`admin`
