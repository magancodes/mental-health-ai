# Karma AI — backend

FastAPI service for the mood pre-consult. The live interview is the Mood MVP in `mood_mvp_questions.py`: one approved question per turn, a normalizer that turns the patient's free text into a structured value, and `mood_rules.py` for the provisional clinician result. Language calls go to **OpenRouter** when `OPENROUTER_API_KEY` is set, otherwise **Azure OpenAI**. The chat client is `azure_client.py` either way.

Nothing here diagnoses. Outputs are provisional and keep the question ids they came from.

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
