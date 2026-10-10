# Karma AI

Mood pre-consultation for Good Karma Mental Health. A Next.js patient and clinician UI in the repo root, backed by a FastAPI service in `backend/`. The live interview is a text Mood MVP: one approved question at a time, free text normalized into a structured answer, then a rule-based provisional formulation for the clinician. Nothing here diagnoses.

## Repository

```
app/                     Next.js App Router screens
  api/[...path]/         runtime proxy onto the FastAPI service
  patient/               login, consent, home, clinician pick, chat, safety
  doctor/                login, caseload, per-session record
  auth/callback/         Supabase OAuth return
components/              shells, auth panel, clinician record context
lib/                     API client, Supabase, clinician formatting
backend/karma/           FastAPI app, interview, rules, persistence
backend/schema.sql       profiles, intakes, memory, sign-offs
backend/tests/           unittest suite
restore/clinician-full/  previous console (timeline, evidence, scales, ask dock)
```

## Patient app

1. `/` — role select.
2. `/patient/login` — Supabase email or Google when `NEXT_PUBLIC_SUPABASE_*` is set, plus the demo accounts below.
3. `/patient/consent` — shown once per account, then stored in the browser.
4. `/patient/home` — open and finished intakes. Discarding an open one is available here.
5. `/patient/clinician` — pick the clinician for this intake.
6. `/patient/session` — text chat. Suggested chips and a free-text box, with a coverage bar. When a safety mini-assessment finishes, the app routes to `/patient/safety`.

`/patient/language` and `/patient/journal` only redirect. Language is fixed to `en-IN`, and the journal lives on home. `/patient/done` is the completion screen.

## Clinician console

`/doctor/login`, then `/doctor/caseload`. Rows come from the API and are sorted with safety first. Opening a patient goes to `/doctor/patient/[sessionId]`:

- **Record** — Mood MVP clinical decision support: snapshot, provisional direction, domain findings, and sign-off (confirm, modify, or reject, with a reason required on disagreement).
- **Interview** — the question trail for that session.

Timeline, evidence, scales, and a separate sign-off page still exist under `app/doctor/patient/[id]/`. Ask the record is `components/AskDock.jsx`. The current shell does not link any of those; `restore/clinician-full/` is the previous console that did.

`lib/data.js` is leftover demo copy. The live caseload does not read it. The clinic name on the clinician login screen does.

## How requests move

The browser only calls `/api/*`. `app/api/[...path]/route.js` forwards that to `KARMA_BACKEND_URL`, or to `http://127.0.0.1:8790` when that variable is unset and the app is not on Vercel. Provider keys stay on the backend.

Sign-in is a Supabase access token, synced through `/api/auth/sync`, or a demo token from `/api/auth/login`.

## Run it

API:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then fill in keys
python karma_main.py    # http://127.0.0.1:8790
```

UI:

```bash
npm install
npm run dev             # http://localhost:3000
```

`backend/karma/static` also serves a reference UI at the API root (`/` and `/docs`) for exercising the service without Next.

## Environment

Frontend, in `.env.local` or the host:

| Variable | Use |
| --- | --- |
| `KARMA_BACKEND_URL` | FastAPI origin. Required on Vercel. |
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL. Omit both Supabase vars to hide email and Google sign-in. |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase anon key. |

Backend keys are in `backend/.env.example`. Chat uses OpenRouter when `OPENROUTER_API_KEY` is set, otherwise Azure OpenAI. Intakes persist to Postgres when `DATABASE_URL` is set — apply `backend/schema.sql` first. With no database URL they fall back to `backend/data/notes.json`. ElevenLabs and Sarvam settings are in the example env for speech, but the Mood MVP interview does not call them. `/api/session/voice_stream` returns 410.

The API image is the root `Dockerfile`. Railway uses `railway.toml` and health-checks `/api/health`. The Next app is `npm run build` then `npm start`.

## Routes

| Route | Screen |
| --- | --- |
| `/` | Role select |
| `/patient/login` | Patient sign in |
| `/patient/consent` | How this works |
| `/patient/home` | Intakes |
| `/patient/clinician` | Choose a clinician |
| `/patient/session` | Text interview |
| `/patient/safety` | Safety interrupt |
| `/patient/done` | Session complete |
| `/patient/language` | Redirects onward |
| `/patient/journal` | Redirects home |
| `/auth/callback` | Supabase return |
| `/doctor/login` | Clinician sign in |
| `/doctor/caseload` | Caseload |
| `/doctor/patient/[id]` | Mood MVP record and sign-off |
| `/doctor/patient/[id]/transcript` | Interview trail |

`[id]` is a session id returned by the API.

## Backend

Detail is in `backend/README.md`. The live path is:

| Module | Does |
| --- | --- |
| `app.py` | Routes: auth, session, journal, clinician record, sign-off, health |
| `interviewer.py` | One chat turn: safety scan, normalize the current answer, ask the next approved question |
| `mood_mvp_questions.py` | Mood MVP question specs and block order |
| `normalizer.py` | Free text to a structured value for the current question only |
| `mood_rules.py` | Provisional screening result from those answers |
| `safety_scan.py` | Per-turn self-harm check that can open the safety block |
| `clinical.py` | Clinician record, including the Mood MVP decision-support payload |
| `notes.py`, `db.py` | Intake, memory, and sign-off persistence |
| `auth.py` | Demo users and Supabase token checks |
| `azure_client.py` | Chat client. OpenRouter when configured, otherwise Azure |
| `session.py` | In-memory session for the turn in flight |

`inventory.py` is the full wording bank (Mood MVP specs pull approved text from it). Patient chat and clinician packet route metadata follow `mood_mvp_questions.py`. The older adaptive `routing.py` / `questions.py` modules have been removed.

## Tests

```bash
PYTHONPATH=backend python -m unittest discover -s backend/tests -v
```

## Demo logins

Patients: `patient`/`patient` · `meera`/`meera` · `arjun`/`arjun` · `leela`/`leela` · `kabir`/`kabir`

Staff: `dr.mehta`/`mehta` · `dr.khan`/`khan` · `nurse.ria`/`ria` · `admin`/`admin`

## Design tokens

Defined in `tailwind.config.js`. Lime is the single primary action per screen, purple is depressive data, green is verified, amber means work remains, and red is reserved for safety.
