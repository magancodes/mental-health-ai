# Current-build intake evidence audit — 2026-11-11

Scope: the supplied interview trail and clinician overview, the 67 registered
Mood MVP fields, their routing/normalization, episode rules, exclusion review,
psychosis differential, clinician display, narrative and persistence. The
proposed disorder-switch migration is on hold. This update does not implement
new diagnostic criteria, episode-specific codes or a new safety protocol.

## Findings and corrections

- D16 asks about slowing and now maps to `psychomotor_retardation`; D17 asks
  about restlessness and maps to `psychomotor_agitation`. Both still contribute
  to one psychomotor domain. Canonical reads also fix older misnamed features
  without overwriting saved patient evidence or invalidating its review hash.
- The activation engine already counted seven associated domains correctly,
  but four checklist rows looked up domain labels as feature names. The display
  now reads the same question/feature map as the engine.
- Interview-trail explanations now describe B04 baseline change, B05/B16 mood
  thresholds, B07 core energy, causal follow-ups, and uncertainty explicitly.
  M03 is context; it cannot establish duration for a different episode.
- Mania-level severity no longer displays as a candidate hypomanic episode.
  An internal mania-review pattern remains available to the existing decision
  table, separately from whether hypomania is established.
- Unknown associated domains retain confirmed and possible counts. If unknown
  answers could change the threshold result, the episode remains unresolved.
  Unknown depressive core symptoms, clustering and functional impact remain
  unresolved; interview completion does not force them into a negative result.
  Recognized positive criteria can still establish an episode when unrelated
  unknowns cannot change that conclusion. Numeric thresholds remain unchanged.
- D18 and suicide-risk questions use explicit inventory wording. Persistent
  distress is not itself active suicidal ideation; fleeting active thoughts are
  not a negative; attempt-history questions explicitly ask about acts/attempts.
  Current substance risk and immediate support/safety retain their time windows.
  The normalizer sees, and the trail stores, the actual question asked. Simple
  reassurance about staying safe alone does not deny D18 thoughts.
- Historical activation psychosis produces a review flag, rather than asserting
  current psychosis. Current activation psychosis and command experiences retain
  existing safety flags. Legacy unsourced safety flags are not silently removed.
- Diagnostic leads/headlines use the deterministic result. Model text claiming
  the wrong depressive/activation count, hypomania candidacy despite excluding
  severity, or unsupported current psychosis falls back to the rule explanation.
  Required thresholds are distinguished from observed counts. This is a targeted
  consistency guard, not complete semantic validation of every generated sentence.
- The overview distinguishes depressive symptom criteria from unresolved
  contributors to that depressive period. Activation-period health answers
  cannot clear contributors to a separately assessed depressive period.

## Psychosis questions have different scopes

B22 asks about experiences in the selected activation period and contributes
to its severity and the existing duration exception. P01 asks about lifetime
experiences, including outside that period. A negative B22 cannot answer P01.

Positive B22 already establishes that some lifetime experiences occurred and
that some occurred during a mood period. New interviews therefore skip unasked
P01/P02 in that branch, and show B22 as the supporting evidence. No artificial
P01/P02 answers are stored. Existing answered P01/P02 remain visible so a prior
denial or contradictory timeline can be reviewed.

P02 asks about mood overlap; P03 asks whether experiences also occurred when
mood/energy were usual. Both can be YES. P03 stays necessary after positive B22
and opens P05 duration when positive. Outside-mood findings raise a spectrum
differential for clinical assessment without automatically rejecting Bipolar I
or diagnosing a spectrum disorder from duration alone.

## Where all 67 live fields are used

These disjoint groups cover every registered question. Some fields additionally
serve other purposes, particularly D18 and B22. There are no duplicate feature
keys in the registry. A field can supply context or clinical review evidence
without adding a symptom-count point.

- **Entry/context — 2:** M00 presenting concern and M03 current-change duration
  support intake context, progress and explanation. D20 and B03 supply the
  actual episode-duration gates.
- **Depressive assessment — 15:** D01, D02, D03, D04, D10, D11, D12, D14, D16,
  D17 and D18 populate nine symptom domains; D10/D11 share appetite/weight and
  D16/D17 share psychomotor. D19 clusters symptoms; D20 establishes the assessed
  two-week gate; D21 supplies timing; F07 supplies functional impact. Consumers:
  `mde_gate_criteria`, domain evidence, period context, progress and explanation.
- **Activation assessment — 19:** B01 gates the block; B23/B24/B25 supply selected
  period timing, clustering and other-history gaps. B03 supplies duration; B04
  baseline change; B05/B16 mood; B07 core energy. B02/B06/B08/B09/B11/B12/B13
  supply seven associated domains. B20/B21/B22 supply severity. Consumers:
  manic/hypomanic criteria, lifetime-mania review, routing, period context and
  clinical evidence. B22 also supplies psychosis timing evidence and review.
- **Suicide-risk assessment — 11:** SR02/SR03/SR04/SR05/SR06/SR07/SR08/SR10/
  SR11/SR12/SR13 record ideation, plan, intent, access, preparation, recent acts,
  attempt history, commands, acute substance risk, support and immediate safety.
  These feed the existing safety route, flags/disposition and clinician evidence;
  SR03/SR04 gate additional questions. They do not add manic symptom points.
  D18 opens this route independently of the diagnostic conclusion.
- **Causal review — 16:** SUB01/SUB05/SUB02/SUB03/SUB04, MED01/MED05/MED02/MED03/
  MED04, and MEDC01/MEDC06/MEDC02/MEDC03/MEDC04/MEDC05. Screens open follow-ups;
  details, onset, independent episodes, cessation response, medical/neurological
  history and treatment response populate `evaluate_exclusions` review evidence.
  Timelines can support association or independence. They do not automatically
  establish causation; validated clinician attribution controls a causal hold.
- **Psychosis scope — 4:** P01/P02/P03/P05 feed psychosis presence, overlap,
  outside-mood occurrence/duration, missing/contradictory evidence and the
  schizophrenia-spectrum differential via `evaluate_psychosis_timing`.

Intentional similar questions remain: D04 sleep disturbance differs from B02
decreased need for sleep; D03 low energy differs from B07 activation energy;
F07 depressive impact differs from B20 activation severity. B07 is a core gate,
while B12 is an associated activity symptom. They are not counted twice as the
same associated domain.

## Supplied intake after correction

- Eight of nine depressive domains, not the narrative's seven. Appetite/weight
  and psychomotor are each counted once.
- Seven of seven activation-associated domains; every positive displays positive.
- Assessed historical activation meets manic screening criteria and supports
  provisional Bipolar I. Depression is not required to establish that direction.
- Current depressive symptom criteria are met, with depressive-period causation
  still unresolved. Historical activation psychosis does not establish current
  psychosis. Severity excludes hypomania for the assessed activation period.
- P03 NO provides no reported outside-mood occurrence. This does not create a
  spectrum diagnosis or infer a specific current-episode code.
- The analogous new interview has 40 questions instead of 42 because unasked
  P01/P02 are unnecessary after positive B22. The original 42 answered questions
  remain visible when reviewing the saved intake.

## Verification and limits

`backend/tests/test_intake_evidence_alignment.py` covers the supplied pattern,
each activation symptom's contribution, canonical legacy reads and review hash,
all-field trail contributions, conditional psychosis routes and contradictions,
uncertain count/gate outcomes, actual question wording, safety chips, narrative
contradictions, and a full new-route replay through save/reload and packet output.

The backend regression suite also covers prior assessed-period, causality,
psychosis, safety, routing, uncertainty and persistence behavior. Frontend
evidence-presentation tests and the production Next build are checked separately.
Model responses and hosted database access are mocked in automated tests; local
file-store persistence is exercised. No production patient record was edited and
no live hosted-model or database integration was exercised for this update.

Saved derived assessments/rationales refresh under the new assessment version
and rationale schema. Raw historical answers remain original; where old wording
was ambiguous, this update does not invent a more specific patient response.

## Follow-up: summary and prompt alignment

Patient cards now compose clinical statements deterministically; an optional AI
opening can paraphrase only M00. Topic, timing, psychosis scope, outstanding
contributors, safety-screen wording, impression and closing cannot be replaced
by a model's full-summary response. They take priority over optional symptom
detail in the card budget. Negative D18 is described as a recorded screen, not
proof of safety or a new interpretation of an ambiguous legacy reply.

Clinician rationale schema 9 and patient-journal metadata track their source
evidence/review/safety fingerprint. Old or changed narratives refresh on read;
the packet hides stale rationale. Metadata uses existing JSON storage. Clinical
Q&A keeps complete structured JSON and bounded source quotations/transcript.
The medical screen in that packet uses MEDC01, matching the live registry.

Prompts now explicitly distinguish confirmed and possible counts, D16/D17,
skipped P01/P02 with B22 provenance, psychosis scopes, causal review by period,
and screen/disposition evidence versus a global safety conclusion. Known prose
contradictions fall back to the deterministic explanation. These remain targeted
checks, not complete semantic validation of every model sentence. Diagnostic
criteria and thresholds were not changed in this follow-up.
