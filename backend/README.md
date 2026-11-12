# Karma AI — backend

FastAPI service for the mood pre-consult. The live interview is the Mood MVP in `mood_mvp_questions.py`: one approved question per turn, a normalizer that turns the patient's free text into a structured value, and `mood_rules.py` for the provisional clinician result. Language calls go to **OpenRouter** when `OPENROUTER_API_KEY` is set, otherwise **Azure OpenAI**. The chat client is `azure_client.py` either way.

Nothing here diagnoses. Outputs are provisional and keep the question ids they came from.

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
