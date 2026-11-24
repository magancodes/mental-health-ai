# Karma AI

Mood pre-consultation for Good Karma Mental Health. A Next.js patient and clinician UI in the repo root, backed by a FastAPI service in `backend/`. The live interview is a modular text Mood MVP: Demy (a guide owl) walks one approved question at a time, a chip or free text is normalized into a structured answer, then a rule-based provisional formulation goes to the clinician. The result tracks the assessed period, psychosis timing, and substance or medical exclusions. It assigns no ICD code and does not diagnose.

The web app is [https://mental-health-ai-henna.vercel.app](https://mental-health-ai-henna.vercel.app). The API image deploys on Railway.

## Repository

```
app/                     Next.js App Router screens
  api/[...path]/         runtime proxy onto the FastAPI service
  patient/               login, consent, home, clinician pick, module chat, intake overview, safety
  doctor/                login, caseload, per-session record
  evaluation/            B.Tech system brief
  auth/callback/         Supabase OAuth return
components/              shells, Demy, intake overview, auth panel, clinician record
lib/                     API client, Supabase, clinician formatting, Demy copy
backend/karma/           FastAPI app, interview, rules, psychosis, causality, persistence
backend/schema.sql       profiles, intakes, memory, sign-offs
backend/tests/           unittest suite
docs/                    assessment plans and review notes
question_flow_diagnosis_export/  verified question, route, and decision export
restore/clinician-full/  previous console (timeline, evidence, scales, ask dock)
```

## Patient app

1. `/` — role select, plus a link to the evaluation brief.
2. `/patient/login` — Supabase email or Google when `NEXT_PUBLIC_SUPABASE_*` is set, plus the demo accounts below.
3. `/patient/consent` — shown once per account, then stored in the browser.
4. `/patient/home` — dashboard. An open intake shows coverage, the current module, and Continue. Discard sits beside that card. Finished intakes live under History; each one expands its summary and can open the overview. With nothing open, the only action is starting a new intake with Demy.
5. `/patient/clinician` — pick the clinician before a new intake, or when an open one has no assignee yet.
6. `/patient/module` — the interview. One question, tappable answers, and a free-text box. Demy introduces a module only when it actually starts, not when you resume. A dashboard link returns home. An answers drawer shows what was already said. When a safety mini-assessment finishes, the app routes to `/patient/safety`, then back into the module.
7. `/patient/intake/[id]` — overview of that intake: module path, why a module opened, and the answers saved so far. An open intake can continue from here. `/patient/intake/[id]/module/[moduleId]` redirects to this page.

Modules, in interview order: Getting started, Mood and thoughts, Physical wellbeing. Safety and support, Daily life, Past changes, Mood and energy, Behaviour and experiences, and Health background appear once the route reaches them. The live bank has 66 questions. B24 is retired from the route; an old B24 answer stays in the saved trail and is not asked again. Activation questions stay on the period chosen at B03. Psychosis timing is asked after that block, and health follow-ups open only after a yes or unsure screen.

`/patient/session` is the older chat screen. The home dashboard does not link to it. `/patient/language` and `/patient/journal` only redirect. Language is fixed to `en-IN`, and the journal lives on home. `/patient/done` is the completion screen.

## Clinician console

`/doctor/login`, then `/doctor/caseload`. Rows come from the API and are sorted with safety first. Opening a patient goes to `/doctor/patient/[sessionId]`:

- **Record** — Mood MVP clinical decision support. Findings show present, absent, uncertain, or not assessed. The page includes the assessed activation period, psychosis timing, a rule-out review, and sign-off (confirm, modify, or reject, with a reason required on disagreement). In rule-out review the assigned clinician saves likely, unlikely, or unresolved for each substance or medical source, with a rationale. A changed evidence hash makes an earlier decision stale.
- **Interview** — the question trail for that session.

Timeline, evidence, scales, and a separate sign-off page still exist under `app/doctor/patient/[id]/`. Ask the record is `components/AskDock.jsx`. The current shell does not link any of those; `restore/clinician-full/` is the previous console that did.

`lib/data.js` is leftover demo copy. The live caseload does not read it. The clinic name on the clinician login screen does.

## How requests move

The browser only calls `/api/*`. `app/api/[...path]/route.js` forwards that to `KARMA_BACKEND_URL`, or to `http://127.0.0.1:8790` when that variable is unset and the app is not on Vercel. Provider keys stay on the backend.

Sign-in is a Supabase access token, synced through `/api/auth/sync`. Optional local demo login via `/api/auth/login` is off unless configured in the backend environment.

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

The API image is the root `Dockerfile`. Railway uses `railway.toml` and health-checks `/api/health`. The Next app is `npm run build` then `npm start`, hosted on Vercel from `main`. Pushing `main` is what ships the web app.

## Routes

| Route | Screen |
| --- | --- |
| `/` | Role select |
| `/patient/login` | Patient sign in |
| `/patient/consent` | How this works |
| `/patient/home` | Open intake and previous intakes |
| `/patient/clinician` | Choose a clinician |
| `/patient/module` | Current text interview |
| `/patient/intake/[id]` | Intake overview and saved answers |
| `/patient/intake/[id]/module/[moduleId]` | Redirects to the intake overview |
| `/patient/session` | Older chat screen, not linked from home |
| `/patient/safety` | Safety interrupt |
| `/patient/done` | Session complete |
| `/patient/language` | Redirects onward |
| `/patient/journal` | Redirects home |
| `/evaluation` | System brief |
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
| `psychosis.py` | Lifetime and activation-period psychosis timing |
| `causality.py` | Substance and medical exclusion review state |
| `safety_scan.py` | Per-turn self-harm check that can open the safety block |
| `clinical.py` | Clinician record, including the Mood MVP decision-support payload |
| `notes.py`, `db.py` | Intake, memory, and sign-off persistence |
| `auth.py` | Demo users and Supabase token checks |
| `azure_client.py` | Chat client. OpenRouter when configured, otherwise Azure |
| `session.py` | In-memory session for the turn in flight |

`inventory.py`, `questions.py`, and `routing.py` are the larger question bank and the older adaptive router. They remain in the package. Patient chat follows the Mood MVP specs. `question_flow_diagnosis_export/` is a code-checked snapshot of that live route. Review notes are in `docs/reviews/`, including the B24 retirement and the intake-evidence audit. Detail on period scope, psychosis timing, and exclusion review is in `backend/README.md`.

## Tests

```bash
PYTHONPATH=backend python -m unittest discover -s backend/tests -v
```

## Demo logins

Username/password demo accounts are **off by default**. Passwords are never shipped in the app.

To enable local demo login only, set in `backend/.env`:

```bash
KARMA_DEMO_LOGIN=true
KARMA_DEMO_PASSWORDS={"patient":"…","dr.mehta":"…","admin":"…"}
```

Use long unique secrets. Staff roles for Supabase users are granted in the database by an operator, not by the sign-in screen.

## Design tokens

Defined in `tailwind.config.js` and `app/globals.css`. The canvas is warm cream (`ink`), cards are `panel`, and clay is the single primary action (`pill-lime` is clay). Green marks a finished module or a sent summary, amber means work remains, and red is reserved for safety. On the clinician record, uncertain evidence is a question mark and unassessed evidence is a dash. Headings use Tobias (Cormorant Garamond is the fallback). Body text uses Gilroy when it is installed, and Poppins otherwise. Licensed webfonts belong in `public/fonts/` and are referenced from `globals.css`.
