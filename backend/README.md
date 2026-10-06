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
| `questions.py` | Approved catalogue plus value-aware gate rules and the sufficient-resolution subset for each pathway. |
| `routing.py` | Deterministic next-question router. Returns an auditable approved `question_id` and reason code with safety-first priority. |
| `interviewer.py` | One conversational turn: extraction, adaptive routing, approved question rendering, reply stream, chips and wrap-up. |
| `clinical.py` | The formulation — ranked differential with evidence for/against/missing, criterion evidence table, QIDS scaffolding, episode timeline. Model output is validated and defaulted so a bad response degrades instead of breaking the console. |
| `packet.py` | Role-trimmed markdown/JSON handover packet. |
| `session.py` | In-memory session store. **Moves to Supabase** — a restart currently loses the ward. |
| `auth.py` | Demo role tokens (clinician / nurse / admin). Also moving to Supabase Auth. |
| `sarvam.py` | Saaras STT + Bulbul TTS, with language fallbacks for the codes Bulbul doesn't cover. |
| `azure_client.py` | Chat, streaming chat and JSON-mode calls. |

## Design notes worth knowing

**Extraction precedes routing.** A finalized patient response is extracted and
applied before the next question is selected. One response can fill several
inventory items, and the router skips all items whose information is already
clear.

**Clinical content is deterministic.** The router chooses an existing approved
inventory ID. The inventory's patient-facing wording is rendered directly, so
the LLM cannot invent or substitute a clinical question. The initial STAY move
and final CLOSE wording remain conversational.

**Two VAD thresholds.** Speech onset trips at `0.018` RMS; interrupting Karma
mid-sentence needs `0.030`. The gap is what stops the agent hearing its own
voice through the speaker and cutting itself off.

**Gates hold the interview open selectively.** A positive gate adds a curated
set of important discriminators rather than every pathway item. Safety expands
dynamically (for example, method/access questions only when active thoughts
make them relevant) and always overrides routine routing.

**Routing is auditable.** Each decision records the selected ID, reason code,
priority, pathway, candidates and unresolved set. The log is saved in the
existing intake metadata and included in the clinician packet.

**Confidence is a first-class field.** Extractions below `0.5` are discarded;
below `0.7` they are shown to the clinician as low-confidence rather than
silently trusted.

**Formulations are cached against turn count.** Listing the ward reuses cached
records so the caseload never fans out into one model call per patient.

## Tests

```bash
PYTHONPATH=backend python -m unittest discover -s backend/tests -v
```

## Demo logins

Patients: `patient`/`patient` · `meera`/`meera` · `arjun`/`arjun` · `leela`/`leela` · `kabir`/`kabir`

Staff: `dr.mehta`/`mehta` · `dr.khan`/`khan` · `nurse.ria`/`ria` · `admin`/`admin`
