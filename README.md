# Karma AI

Karma AI mood pre-consultation app: a Next.js patient/clinician UI backed by a
FastAPI service in `backend/`.

- **Patient app** at `/` — role select, language, consent, then a session screen with a Call and Chat toggle at the top. Includes the safety interrupt, session complete and journal screens.
- **Clinician console** at `/doctor/login` — caseload sorted by safety, then a per patient record with Summary, Timeline, Evidence, Scales, Transcript and Sign off, plus a persistent Ask the record panel.

The backend handles authentication, voice-provider integration, structured
clinical extraction, adaptive approved-question routing, persistence and the
provisional clinician formulation. `lib/data.js` remains fallback/demo data for
parts of the UI.

## Run it

```bash
npm install
npm run dev      # http://localhost:3000
```

## Build and deploy

```bash
npm run build
npm start
```

Deploys to Vercel with no configuration. Push the folder to a repo and import it, or run `npx vercel`.

## Routes

| Route | Screen |
| --- | --- |
| `/` | Role select |
| `/patient/language` | Language |
| `/patient/consent` | How this works |
| `/patient/session` | Session, call and chat modes |
| `/patient/safety` | Safety interrupt |
| `/patient/done` | Session complete |
| `/patient/journal` | Journal |
| `/doctor/login` | Clinician sign in |
| `/doctor/caseload` | Caseload |
| `/doctor/patient/[id]` | Summary |
| `/doctor/patient/[id]/timeline` | Episode timeline |
| `/doctor/patient/[id]/evidence` | Criterion evidence |
| `/doctor/patient/[id]/scales` | QIDS and YMRS |
| `/doctor/patient/[id]/transcript` | Full transcript |
| `/doctor/patient/[id]/sign-off` | Clinician decision |

Patient ids: `meera-sen`, `priya-nath`, `arjun-das`, `sohail-rahman`, `kavya-iyer`, `rohit-banerjee`, `nusrat-jahan`. Meera Sen carries the full record, the others share it for now.

## What is interactive

- Call and chat toggle, with chips that advance the interview and a free text input
- Answering the death thoughts gate routes to the safety screen
- Ask the record panel: type a question, keyword matches return a cited answer, anything else returns the amber not in the record state
- Sign off: confirm, modify or reject, with a required reason on disagreement
- Responsive throughout. The console rail becomes a drawer and the ask panel becomes a bottom sheet under 1280px.

## Design tokens

In `tailwind.config.js`. Colour rules that matter: lime is the single primary action per screen, purple is depressive data, green is verified, amber means work remains, and red is reserved for safety gates and nothing else.
