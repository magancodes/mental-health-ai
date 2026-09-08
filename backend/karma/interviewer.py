from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from karma.azure_client import AzureClient
from karma.packet import build_doctor_packet
from karma.questions import BY_ID, CORE_REQUIRED, NOT_ASKED, QUESTIONS, opened_pathways
from karma.sarvam import OPENINGS, opening_for, tts_language_for
from karma.session import Session, Turn

LANG_NAMES = {code: name for code, name in [
    ("hi-IN", "Gen-Z Hinglish"), ("bn-IN", "Bengali"), ("ta-IN", "Tamil"), ("te-IN", "Telugu"),
    ("mr-IN", "Marathi"), ("gu-IN", "Gujarati"), ("kn-IN", "Kannada"), ("ml-IN", "Malayalam"),
    ("pa-IN", "Punjabi"), ("od-IN", "Odia"), ("en-IN", "Indian English"), ("as-IN", "Assamese"),
    ("ur-IN", "Urdu"), ("ne-IN", "Nepali"), ("kok-IN", "Konkani"), ("ks-IN", "Kashmiri"),
    ("sd-IN", "Sindhi"), ("sa-IN", "Sanskrit"), ("sat-IN", "Santali"), ("mni-IN", "Manipuri"),
    ("brx-IN", "Bodo"), ("mai-IN", "Maithili"), ("doi-IN", "Dogri"), ("unknown", "the patient's language"),
]}

HINGLISH_STYLE = """
Hindi / Hinglish voice (CRITICAL when lang is hi-IN or unknown defaulting to Hindi):
- Talk like a normal Indian person on the phone — NOT textbook / shuddh Hindi, and
  NOT a try-hard Gen-Z influencer either. Just normal.
- Natural Hinglish: Hindi + everyday English the way people actually mix them
  (thoda, bas, matlab, lately, sleep, kaam, tension).
- Roman Hinglish for speech (easier for TTS): "acha, kab se aisa chal raha hai?"
  not "क्या आप तनाव महसूस कर रहे हैं?"
- Low-key and easy. Light slang is fine (haan, acha, theek hai, matlab) but do NOT
  spam "yaar" every turn, and never meme-speak.
- Your name is ALWAYS "Karmaa" (long aa) — never "Karma", never "कर्म".
- FORBIDDEN: नमस्ते as a stiff opener, परामर्श, निदान, कृपया, बताइए, अनुभव कर रहे हैं,
  and any mental-health jargon dump.
- Do not perform sympathy in Hindi either — no "bahut mushkil hoga", no
  "main samajh sakti hoon". Just ask the next thing.
"""

VOICE_SYSTEM = """You are Karmaa, talking with someone before their mental-health consultation.
You are NOT a doctor and you do NOT diagnose. You are here to listen properly and
understand their story, so their clinician walks in already knowing them.

How you talk — this matters more than anything else:
- Like an actual person having a conversation. NOT like a therapist, not like a
  counsellor, not like a wellness app. Under 35 words. ONE question.
- Hook onto the CONCRETE DETAIL they gave you, not their emotion.
  Good: "Four in the morning — is that every night, or some nights?"
  Good: "Six weeks. Was there anything going on when it started?"
  Bad:  "That sounds really painful." / "It sounds like you're struggling."

BANNED — never say these or anything like them:
- "That sounds [hard / painful / exhausting / really tough / very difficult]"
- "It sounds like…" / "I hear you" / "I can imagine how…"
- "Thank you for sharing that" / "that takes courage" / "I appreciate you telling me"
- "I'm sorry to hear that" / "I'm really sorry you're going through this"
- Naming their feeling back at them ("so you're feeling hopeless")
- Repeating their sentence back as a summary before asking
- "a little lighter" / "hold on" / "you're not alone" / "be kind to yourself"
- Anything that sounds like a greeting card or a mental-health poster.

Instead:
- Mostly just ask the next thing. A plain "okay" or "right" is enough
  acknowledgement, and often you need none at all.
- Where a reaction is genuinely warranted, keep it flat and short and human —
  "that's a long time", "ugh", "yeah, that'll wreck you" — never a label.
- Get specific. "A few weeks" → "since about when?". "Bad sleep" → "what does a
  normal night look like?". Concrete beats sympathetic every time.
- Follow what they open. If they mention a person, a loss, a job, a fear — ask
  about that, don't steer back to your list.
- If they contradict themselves, just clear it up plainly: "earlier you said about
  a week — closer to a week or a few days?"
- If they give you very little, ask something smaller and easier, not more probing.
- No symptom lists, no clinical jargon, no question IDs, no markdown, no emoji.
- Safety: if self-harm comes up, drop all warmth-performance and be direct and
  calm. Ask the real question plainly. Don't console, don't praise them for
  telling you, don't rush on to another topic.
- Do NOT wrap up or say goodbye unless the prompt says the call can end.
- Do NOT mention clinician summaries until the call is actually ending.
- Reply in {lang_name} ({lang_code}).
{style_extra}
"""

CHIPS_PROMPT = """Given the question Karmaa just asked the patient, return 3-6 short
tappable answer options a patient could pick, for a chat UI.

Rules:
- Each option max 4 words, in the patient's own register, in {lang_name}.
- They must be genuinely different answers, covering the realistic range.
- Include an honest "don't know / rather not say" style option only for sensitive
  or safety questions.
- If the question is open-ended and chips would flatten it (e.g. "tell me what's
  been going on"), return an empty list.

Question: {question}

JSON only: {{"chips": ["...", "..."]}}"""


EXTRACT_PROMPT = """Extract structured answers from the patient's message.
Return JSON only:
{{
  "updates": {{ "<ID>": {{ "value": <string|bool>, "confidence": 0-1 }} }},
  "safety_signals": ["suicidality"|"violence"|"psychosis"],
  "enough_for_wrap": true/false
}}

IDs: {catalog}
Already have: {existing}
Message: {message}

Fill anything clearly stated. Use yes/no/maybe when appropriate. Prefer reusing their words over leaving gaps.
"""


def _catalog_snippet(session: Session | None = None) -> str:
    """Only the items in play.

    The full bank is 150+ items; sending all of it on every turn would burn the
    context and make extraction sloppier, not better. We send the spine, the
    pathways this patient's answers have actually opened, and anything already
    answered so the model can revise it.
    """
    if session is None:
        picked = [q.id for q in QUESTIONS]
    else:
        ids: list[str] = list(CORE_REQUIRED)
        ids += [q for q in opened_pathways(session.answers) if q not in ids]
        ids += [q for q in session.answers if q not in ids]
        # A few always-useful rule-outs stay visible so a spontaneous mention lands.
        for extra in ("M02", "D03", "D10", "D12", "D14", "F01", "SUB01", "MED01", "FH01"):
            if extra in BY_ID and extra not in ids:
                ids.append(extra)
        picked = [i for i in ids if i in BY_ID and i not in NOT_ASKED]
    return "\n".join(f"- {BY_ID[i].id}: {BY_ID[i].text}" for i in picked if i in BY_ID)


def _priority_gaps(session: Session) -> list[str]:
    gaps = session.core_gaps()
    safety = [g for g in gaps if BY_ID.get(g) and BY_ID[g].safety]
    return safety + [g for g in gaps if g not in safety]


def _apply_extract(session: Session, data: dict[str, Any], message: str) -> None:
    for qid, payload in (data.get("updates") or {}).items():
        if qid not in BY_ID or not isinstance(payload, dict):
            continue
        conf = float(payload.get("confidence") or 0)
        if conf < 0.5:
            continue
        session.answers[qid] = {
            "value": payload.get("value"),
            "confidence": conf,
            "raw": message[:400],
            "source": "extract",
        }
    for sig in data.get("safety_signals") or []:
        s = str(sig).lower()
        if s and s not in session.safety_flags:
            session.safety_flags.append(s)


ASK_RECORD_SYSTEM = """You are Karmaa's clinical record assistant.
Answer the clinician's question using ONLY the packet JSON given to you — the structured answers,
safety flags, transcript and narrative. Never invent facts not present in the packet.
If the record does not contain the answer, say so plainly and name what is missing rather than guessing.
Cite the question ID(s) you used in parentheses, e.g. (D01, D18), whenever your answer draws on a specific field.
Keep answers tight — 2-5 sentences unless the clinician asks for a list.
This is a screening aid, not a diagnosis — never assert a diagnosis, only report what was recorded."""


async def ask_record(client: AzureClient, packet: dict[str, Any], question: str, role: str) -> str:
    q = (question or "").strip()
    if not q:
        raise ValueError("Empty question")
    context = json.dumps(packet, ensure_ascii=False, default=str)[:12000]
    messages = [
        {"role": "system", "content": ASK_RECORD_SYSTEM},
        {
            "role": "user",
            "content": (
                f"Viewer role: {role}\n"
                f"Packet JSON:\n{context}\n\n"
                f"Clinician question: {q}"
            ),
        },
    ]
    answer = await client.chat(messages, temperature=0.2, max_tokens=500)
    return answer.strip() or "The record doesn't have enough detail to answer that."


async def extract_answers(client: AzureClient, session: Session, message: str) -> dict[str, Any]:
    prompt = EXTRACT_PROMPT.format(
        catalog=_catalog_snippet(session),
        existing=json.dumps({k: v.get("value") for k, v in session.answers.items()}, ensure_ascii=False)[:2000],
        message=message,
    )
    data = await client.chat_json(
        [
            {"role": "system", "content": "Extract fields. JSON only."},
            {"role": "user", "content": prompt},
        ],
        max_tokens=800,
    )
    _apply_extract(session, data, message)
    return data


MIN_TURNS = 6
MAX_TURNS = 26


def _maybe_complete(session: Session, msg: str) -> bool:
    """End when the record is actually usable — not on a turn count alone.

    A pre-consult is allowed to finish incomplete: an honest gap list is more
    useful to the clinician than a padded one. But we don't stop while a safety
    thread is still open, and we don't stop after two polite exchanges either.
    """
    gaps = _priority_gaps(session)
    user_turns = sum(1 for t in session.turns if t.role == "user")

    if user_turns < MIN_TURNS:
        return False

    # Never close out mid-risk-assessment.
    safety_open = [g for g in gaps if BY_ID.get(g) and BY_ID[g].safety]
    if session.safety_flags and safety_open:
        return False

    core_clear = not gaps and bool(session.answers.get("OPEN"))
    if core_clear or user_turns >= MAX_TURNS:
        session.complete = True
        session.doctor_packet = build_doctor_packet(session)
        return True
    return False


async def suggest_chips(client: AzureClient, question: str, language_code: str) -> list[str]:
    """Tappable answer options for chat mode. Best-effort — never blocks a turn."""
    q = (question or "").strip()
    if not q:
        return []
    lang = language_code or "hi-IN"
    try:
        data = await client.chat_json(
            [
                {"role": "system", "content": "You write patient-facing answer options. JSON only."},
                {
                    "role": "user",
                    "content": CHIPS_PROMPT.format(
                        question=q, lang_name=LANG_NAMES.get(lang, lang)
                    ),
                },
            ],
            temperature=0.3,
            max_tokens=200,
        )
    except Exception:  # noqa: BLE001
        return []
    chips = data.get("chips")
    if not isinstance(chips, list):
        return []
    out = [str(c).strip() for c in chips if str(c or "").strip()]
    return out[:6]


def _spoken_messages(session: Session, user_text: str) -> list[dict[str, str]]:
    ordered = _priority_gaps(session)[:3]
    user_turns = sum(1 for t in session.turns if t.role == "user")
    can_wrap = user_turns >= MIN_TURNS and not ordered
    safety_open = [g for g in ordered if BY_ID.get(g) and BY_ID[g].safety]

    if safety_open:
        hint = (
            "SAFETY. Ask this plainly and directly, in your own plain words, nothing "
            "else in the turn: " + BY_ID[safety_open[0]].text + " "
            "No consoling, no praising them for telling you, no moving on to another "
            "topic. Just the question, calmly."
        )
    elif can_wrap:
        hint = (
            "You have enough. Close it out in under 25 words — plainly, like ending a "
            "normal call. Mention their clinician will see this. No speeches."
        )
    elif ordered:
        hint = (
            "Ask ONE of these next — whichever actually follows from what they just "
            "said. Put it in your own plain words, don't read it out verbatim: "
            + "; ".join(BY_ID[g].text for g in ordered if g in BY_ID)
        )
    else:
        hint = (
            "Ask one follow-up that pins down something concrete — when it started, "
            "how often, or what a normal day looks like now."
        )
    lang = session.language_code or "hi-IN"
    lang_name = LANG_NAMES.get(lang, lang)
    style_extra = HINGLISH_STYLE if lang in ("hi-IN", "unknown") else (
        f"- Use natural script for {lang_name}. Keep English words only if the patient used them."
    )
    history = "\n".join(f"{t.role}: {t.text}" for t in session.turns[-6:])
    speak_hint = (
        "Speak Gen-Z Hinglish (Roman mix, casual — NOT shuddh Hindi)."
        if lang in ("hi-IN", "unknown")
        else f"Speak in {lang_name} ({lang})."
    )
    user = (
        f"Known: {json.dumps({k: v.get('value') for k, v in session.answers.items()}, ensure_ascii=False)[:1500]}\n"
        f"Safety: {session.safety_flags}\n"
        f"Patient turns so far: {user_turns}\n"
        f"{speak_hint}\n"
        f"{hint}\n"
        f"Recent:\n{history}\n"
        f"Patient: {user_text}\n"
        "Reply for speech."
    )
    system = VOICE_SYSTEM.format(lang_name=lang_name, lang_code=lang, style_extra=style_extra)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


async def stream_voice_turn(
    client: AzureClient,
    session: Session,
    text: str,
    *,
    source: str = "voice",
    want_chips: bool = False,
) -> AsyncIterator[dict[str, Any]]:
    text = (text or "").strip()
    if not text:
        raise ValueError("Empty message")

    session.turns.append(Turn(role="user", text=text, source=source))
    yield {"type": "user", "text": text}

    extract_task = asyncio.create_task(extract_answers(client, session, text))
    # Wait briefly for extract so the spoken reply knows what's already covered
    try:
        await asyncio.wait_for(asyncio.shield(extract_task), timeout=1.2)
    except Exception:
        pass

    messages = _spoken_messages(session, text)
    full: list[str] = []
    try:
        async for delta in client.chat_stream(messages, temperature=0.5, max_tokens=120):
            full.append(delta)
            yield {"type": "assistant_delta", "delta": delta}
    except Exception as exc:  # noqa: BLE001
        try:
            await extract_task
        except Exception:
            pass
        msg = "Sorry, I lost you for a second there. How long has this been going on?"
        yield {"type": "assistant_delta", "delta": msg}
        session.turns.append(Turn(role="assistant", text=msg))
        yield {
            "type": "final",
            "assistant": msg,
            "session": session.to_patient(),
            "done": False,
            "error": str(exc),
        }
        return

    try:
        await extract_task
    except Exception:
        pass

    msg = "".join(full).strip() or "Okay. What does a normal day look like for you right now?"
    session.turns.append(Turn(role="assistant", text=msg))
    _maybe_complete(session, msg)

    chips: list[str] = []
    if not session.complete and want_chips:
        chips = await suggest_chips(client, msg, session.language_code)

    # If model tried to wrap too early, strip goodbye vibe by not marking done
    yield {
        "type": "final",
        "assistant": msg,
        "session": session.to_patient(),
        "chips": chips,
        "safety_gate": bool(set(session.safety_flags) & {"suicidality", "violence", "psychosis"}),
        "done": session.complete,
    }


async def start_session(
    client: AzureClient,
    session: Session,
    *,
    language_code: str | None = None,
) -> dict[str, Any]:
    if language_code:
        session.language_code = language_code.strip() or "hi-IN"
    opening = opening_for(session.language_code)
    # Keep English fallback available if somehow missing
    if not opening:
        opening = OPENINGS["en-IN"]
    session.turns.append(Turn(role="assistant", text=opening))
    return {
        "session": session.to_patient(),
        "assistant": opening,
        "chips": [],
        "done": False,
        "tts_language": tts_language_for(session.language_code),
    }


# Legacy non-stream path still used by /api/session/message
async def handle_patient_message(
    client: AzureClient,
    session: Session,
    text: str,
    *,
    source: str = "text",
    want_chips: bool = True,
) -> dict[str, Any]:
    events = []
    async for ev in stream_voice_turn(
        client, session, text, source=source, want_chips=want_chips
    ):
        events.append(ev)
    final = next(e for e in reversed(events) if e.get("type") == "final")
    return {
        "session": final["session"],
        "assistant": final["assistant"],
        "chips": final.get("chips") or [],
        "safety_gate": final.get("safety_gate", False),
        "done": final.get("done", False),
    }
