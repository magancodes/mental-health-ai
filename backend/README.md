# Karma AI — backend

FastAPI core for the mood pre-consult. Runs the voice interview, extracts
structured answers against the clinical inventory, and builds the clinician
formulation. Two providers: **Azure OpenAI** for language and reasoning,
**Sarvam AI** for Indic speech.

Nothing here diagnoses. Every output is framed as provisional and carries the
question IDs it came from.

## Run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env    # then fill in the two keys
python karma_main.py
```

Serves on `http://127.0.0.1:8790`. The Next.js app proxies `/api/*` here (see
`next.config.mjs`), so run both and use the Next dev server as the entry point.

There is also a reference UI at `/` and `/docs` served straight from
`karma/static` — useful for testing the backend without the Next app.

## Layout

| Module | Does |
| --- | --- |
| `inventory.py` | The clinical bank. 152 items with verbatim IDs from the Mood Question Inventory, 23 gate pathways, 33 differentials, QIDS/YMRS domain maps. |
| `questions.py` | Router over the bank. Holds the short `CORE_REQUIRED` spine; depth comes from gates opening pathways, so a patient with no activation history skips the 22-item bipolar branch. |
| `interviewer.py` | One conversational turn: reply stream, answer extraction, chip suggestions, gate handling, wrap-up decision. |
| `clinical.py` | The formulation — ranked differential with evidence for/against/missing, criterion evidence table, QIDS scaffolding, episode timeline. Model output is validated and defaulted so a bad response degrades instead of breaking the console. |
| `packet.py` | Role-trimmed markdown/JSON handover packet. |
| `session.py` | In-memory session store. **Moves to Supabase** — a restart currently loses the ward. |
| `auth.py` | Demo role tokens (clinician / nurse / admin). Also moving to Supabase Auth. |
| `sarvam.py` | Saaras STT + Bulbul TTS, with language fallbacks for the codes Bulbul doesn't cover. |
| `azure_client.py` | Chat, streaming chat and JSON-mode calls. |

## Design notes worth knowing

**Extraction is parallel to the reply.** A turn kicks off answer extraction and
the spoken reply at once, waiting ~1.2 s for extraction so the reply knows what
is already covered. If extraction is slow the reply still goes out on time.

**Two VAD thresholds.** Speech onset trips at `0.018` RMS; interrupting Karma
mid-sentence needs `0.030`. The gap is what stops the agent hearing its own
voice through the speaker and cutting itself off.

**Gates hold the interview open.** A positive `D18` raises a safety flag and
opens `SR01–SR13`. While a safety item is unanswered the interview will not
wrap up, regardless of turn count.

**Confidence is a first-class field.** Extractions below `0.5` are discarded;
below `0.7` they are shown to the clinician as low-confidence rather than
silently trusted.

**Formulations are cached against turn count.** Listing the ward reuses cached
records so the caseload never fans out into one model call per patient.

## Demo logins

Patients: `patient`/`patient` · `meera`/`meera` · `arjun`/`arjun` · `leela`/`leela` · `kabir`/`kabir`

Staff: `dr.mehta`/`mehta` · `dr.khan`/`khan` · `nurse.ria`/`ria` · `admin`/`admin`
