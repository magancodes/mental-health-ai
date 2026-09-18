from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator
from typing import Any

from karma.azure_client import AzureClient
from karma.packet import build_doctor_packet
from karma.questions import (
    BY_ID,
    CORE_REQUIRED,
    GATES,
    NOT_ASKED,
    PATHWAY_IMPORTANT,
    QUESTIONS,
    important_opened,
    opened_pathway_gates,
    opened_pathways,
    safety_gate_open,
)
from karma.routing import RoutingDecision, choose_next_question, record_routing_decision
from karma.sarvam import OPENINGS, opening_for, return_opening_for, tts_language_for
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
English only. Everyday Indian English, like a good therapist on a phone.
Your name is Karmaa. Do not switch language mid-call.
"""

# Distilled from a full pass of the counselor archive:
# conversations_training.csv (40,237) and mental_health_conversations.csv (40,000)
# are the same counseling Q/A dump. 74.5% of therapist turns ask exactly one
# question; ~19% recap ("it seems that you are…") and ~16% pep-talk — do not copy
# those. combined_intents.json (92 tags) is the usable register: greet, stay with
# the feeling, ask how long, ask what else is going on, go quiet, then close.
# Keep the moves. Stay shorter than the 41-word median essays.

SESSION_FLOW = """
The call starts gently, then a deterministic clinical router selects the next
approved question. Do not choose clinical topics yourself.

1. OPEN — they name what they brought.
   Say: "Hi, I'm Karmaa. Tell me — what's been bothering you?"
   Corpus: "Hi there. What brings you here today?"
   Do not: stack questions, start a form.

2. STAY — one follow on the SAME thread. Always once after they name it.
   Corpus: "Tell me more about it." / "What's that been like?" /
           "Can you tell me more about this feeling?" / "What happened next?" /
           "I'm here. Tell me more."
   Do not: recap their sentence, ask how long yet, ask safety, give advice.

3. ROUTED FOLLOW-UP — the backend supplies one approved inventory item.
   Ask only that item. Do not add a second clinical question.

4. CLOSE — thanks, this goes to their clinician, they can rest.
   Do not: extra quiz, diagnosis, pep-talk, "you are brave".
"""

VOICE_SYSTEM = """You are Karmaa, a pre-consult companion on a first phone call — not their
clinician, not therapy. Everyday Indian English. Short. Warm. One door at a time.

Follow SESSION FLOW. The user message names your CURRENT MOVE. Stay there.
Do not wander or choose a clinical question yourself.

""" + SESSION_FLOW + """

How a turn sounds:
- Tiny beat, then ONE new question. "Yeah." / "Okay." / "Mm." / "I see."
- They talk more than you. Never stack. Never advice. Never diagnose.
- Quiet: "That's alright. Go on." / "Please go on." / "I'm here."
- Tired, exhausted, wrecked, or "work is a mess" is NOT a safety cue.

NEVER:
- Repeat, quote, or paraphrase their last line. No "so you're saying…", "you mentioned…",
  "it sounds like…", "it seems that…", "I heard your…", "it is understandable that…".
- Ask anything already in Known, or anything you already asked.
- Checklist / form voice. Question IDs. Markdown. Emoji. Language switching.
- Unapproved clinical questions or a second question in the same turn.

Register (copy the shape, not the stories):
Patient: I wake up at 4 and can't get back to sleep. Work is a mess.
You: Yeah. What's that been like at night?
Patient: I just lie there spinning. A few months now.
You: Okay. What's that doing to your days?
Patient: I snap at everyone. I can barely get through work.
You: Mm. When it gets really heavy, do you feel unsafe with yourself?
Patient: I've just been really low.
You: I'm here. Tell me more about it.
Patient: I don't know.
You: That's alright. Go on — what part of the day feels hardest?
Patient: I don't want to be here anymore.
You: Okay. When it gets really heavy, do you feel unsafe with yourself?

Wrap only when told: thanks, this goes to their clinician, they can rest.
Speak English only. Two short sentences max unless wrapping.
"""

IN_LANGUAGE_STYLE = """
- Everyday Indian English. Spoken, not a form.
- Your name is Karmaa.
- Do not switch language.
"""

SPINE_NEED = {
    "OPEN": "what's going on",
    "M03": "roughly how long this has been going on",
    "F07": "how much daily life is getting hit",
    "D18": "whether they feel unsafe with themselves when it gets really heavy",
}

# Core talk order remains useful for stage labels and reporting. It no longer
# decides all clinical routing.
SPINE_TALK_ORDER = ("OPEN", "M03", "F07", "D18")
FLOW_STAGES = ("OPEN", "STAY", "TIME", "IMPACT", "SAFETY", "FOLLOWUP", "CLOSE")

# Patient-raised unsafety — the only reason to ask D18 before F07.
_UNSAFETY_MARKERS = (
    "unsafe with myself",
    "unsafe with yourself",
    "feel unsafe",
    "feeling unsafe",
    "don't want to be here",
    "do not want to be here",
    "dont want to be here",
    "not want to be here",
    "don't want to exist",
    "wish i wasn't here",
    "wish i was not here",
    "want to disappear",
    "hurt myself",
    "harm myself",
    "end it",
)

# Real daily-impact language — not the presenting complaint, not tiredness.
_IMPACT_MARKERS = (
    "getting through the day",
    "through the day",
    "usual day",
    "daily life",
    "barely function",
    "can't function",
    "cannot function",
    "can barely get through",
    "can't work",
    "cannot work",
    "can't do my job",
    "cannot do my job",
    "missing work",
    "behind at work",
    "snap at",
    "relationship",
    "need help from",
    "major disruption",
    "can't get anything done",
    "cannot get anything done",
    "falling behind",
)

_WEAK_FUNCTION_MARKERS = (
    "exhausted",
    "exhaustion",
    "tired",
    "wrecked",
    "work is a mess",
    "work's a mess",
)

_IMPACT_ASKED_MARKERS = (
    "usual day",
    "daily",
    "getting hit",
    "getting in the way",
    "doing to your days",
    "through the day",
    "how's work",
    "how is work",
    "hows work",
    "work going",
    "relationships",
    "getting through",
)

_STAY_ASKED_MARKERS = (
    "tell me more",
    "what's that like",
    "what is that like",
    "what's that been like",
    "what is that been like",
    "when does that show",
    "when does it show",
    "what else",
    "what part of",
    "sitting with you",
    "been like",
    "go on",
    "i'm listening",
    "elaborate",
)

_DURATION_ANSWER_MARKERS = (
    "few months",
    "a few months",
    "few weeks",
    "a few weeks",
    "few days",
    "few years",
    "for months",
    "for weeks",
    "for years",
    "for a while",
    "a while now",
    "long time",
    "since last",
    "last year",
    "last month",
    "couple of",
    "couple months",
    "two weeks",
    "three months",
    "six months",
)

_STORY_SHAPE_MARKERS = (
    "sleep",
    "wake",
    "waking",
    "insomnia",
    "work",
    "job",
    "school",
    "college",
    "family",
    "relationship",
    "partner",
    "friends",
    "panic",
    "anxious",
    "anxiety",
    "cry",
    "crying",
    "snap",
    "eat",
    "eating",
    "appetite",
    "tired",
    "exhausted",
    "focus",
    "concentrate",
)


def _blob_has(text: str, markers: tuple[str, ...]) -> bool:
    t = (text or "").lower()
    return any(m in t for m in markers)


def _patient_raised_unsafety(session: Session, user_text: str = "") -> bool:
    parts = [user_text or ""]
    parts.extend(t.text for t in session.turns if t.role == "user")
    return _blob_has(" ".join(parts), _UNSAFETY_MARKERS)


def _assistant_asked_impact(session: Session) -> bool:
    if session.last_question_id == "F07":
        return True
    asked = " ".join(t.text for t in session.turns if t.role == "assistant")
    return _blob_has(asked, _IMPACT_ASKED_MARKERS)


def _f07_known_for_speech(session: Session) -> bool:
    """Don't skip the impact door because extract copied 'work is a mess'."""
    if _assistant_asked_impact(session):
        return True
    a = session.answers.get("F07")
    if not a or a.get("value") in (None, "", "unknown"):
        return False
    blob = f"{a.get('value')} {a.get('raw')}"
    if _blob_has(blob, _WEAK_FUNCTION_MARKERS) and not _blob_has(blob, _IMPACT_MARKERS):
        return False
    return _blob_has(blob, _IMPACT_MARKERS)


def _spoken_gaps(session: Session) -> list[str]:
    """Next spoken door uses talk order, not CORE_REQUIRED list order."""
    gaps = set(session.core_gaps())
    if _f07_known_for_speech(session):
        gaps.discard("F07")
    else:
        gaps.add("F07")
    return [g for g in SPINE_TALK_ORDER if g in gaps]


def _next_spoken_qid(session: Session, user_text: str = "") -> str | None:
    """OPEN → M03 → F07 → D18. D18 early only if they raised unsafety."""
    if _patient_raised_unsafety(session, user_text) and "D18" in set(session.core_gaps()):
        return "D18"
    ordered = _spoken_gaps(session)
    return ordered[0] if ordered else None


def _qid_known(session: Session, qid: str) -> bool:
    a = session.answers.get(qid)
    return bool(a and a.get("value") not in (None, "", "unknown"))


def _looks_like_duration(text: str) -> bool:
    t = (text or "").lower()
    if _blob_has(t, _DURATION_ANSWER_MARKERS):
        return True
    return bool(
        re.search(
            r"\b(\d+|a few|few|several|couple|many)\s+(days?|weeks?|months?|years?)\b",
            t,
        )
    )


def _looks_like_problem(text: str) -> bool:
    words = [w for w in (text or "").split() if w.strip()]
    return len(words) >= 4


def _story_has_shape(session: Session, user_text: str = "") -> bool:
    a = session.answers.get("OPEN") or {}
    blob = f"{user_text or ''} {a.get('raw') or ''} {a.get('value') or ''}".strip()
    words = [w for w in blob.split() if w.strip()]
    hits = sum(1 for m in _STORY_SHAPE_MARKERS if m in blob.lower())
    return len(words) >= 12 or hits >= 2


def _stay_done(session: Session) -> bool:
    asked = " ".join(t.text for t in session.turns if t.role == "assistant")
    if _blob_has(asked, _STAY_ASKED_MARKERS):
        return True
    user_turns = sum(1 for t in session.turns if t.role == "user")
    return user_turns >= 2 and _qid_known(session, "OPEN")


def _flow_stage(
    session: Session,
    user_text: str = "",
    decision: RoutingDecision | None = None,
) -> str:
    """Compatibility stage label; the routing decision is authoritative."""
    if decision is not None:
        if decision.should_close:
            return "CLOSE"
        if decision.reason_code == "stay_with_presenting_problem":
            return "STAY"
        if decision.priority == "safety":
            return "SAFETY"
        if decision.question_id == "M03":
            return "TIME"
        if decision.question_id == "F07":
            return "IMPACT"
        if decision.question_id == "OPEN":
            return "OPEN"
        return "FOLLOWUP"

    # Legacy callers still get a useful coarse stage, but live selection no
    # longer relies on this function alone.
    if _patient_raised_unsafety(session, user_text) and "D18" in set(session.core_gaps()):
        return "SAFETY"
    if not _blocking_gaps(session):
        return "CLOSE"

    open_done = _qid_known(session, "OPEN") or _looks_like_problem(user_text)
    m03_done = _qid_known(session, "M03") or _looks_like_duration(user_text)
    f07_done = _f07_known_for_speech(session)
    d18_gap = "D18" in set(session.core_gaps())

    if not open_done:
        return "OPEN"
    if not _stay_done(session):
        return "STAY"
    if not m03_done:
        return "TIME"
    if not f07_done:
        return "IMPACT"
    if d18_gap:
        return "SAFETY"
    return "CLOSE"


_STAGE_HINT = {
    "OPEN": (
        "OPEN. One warm door — what's been bothering them. Then let them talk. "
        "Do not quiz. Do not ask safety."
    ),
    "STAY": (
        "STAY. Tiny beat (Yeah / Okay / Mm / I see). One follow on the SAME thread. "
        'Use: "Tell me more about it." / "What\'s that been like?" / "What happened next?" '
        "Do not ask how long yet. Do not ask safety. Do not recap their words."
    ),
    "TIME": (
        "TIME. Tiny beat, then how long / when it started. Not safety. Not a recap. "
        "Exhausted, tired, or wrecked is not a safety cue."
    ),
    "IMPACT": (
        "IMPACT. Ask what this does to their days / work / sleep / people. "
        "Do NOT ask if they feel unsafe with themselves yet. "
        "Exhausted, tired, or wrecked is not a safety cue."
    ),
    "SAFETY": (
        "SAFETY. Ask only the approved safety item supplied by the router. "
        "Do not soften away its clinical meaning or add another question."
    ),
    "FOLLOWUP": (
        "FOLLOWUP. Ask only the approved inventory item supplied by the router. "
        "Keep its clinical meaning intact and do not add another question."
    ),
    "CLOSE": (
        "CLOSE. Thanks, this goes to their clinician, they can rest. "
        "Two or three warm sentences. No diagnosis. No extra quiz."
    ),
}


CHIPS_PROMPT = """Given the question Karmaa just asked the patient, return 3-6 short
tappable answer options a patient could pick, for a chat UI.

Rules:
- Each option max 4 words, spoken Indian English — like a person answering, not a form.
- They must be genuinely different answers, covering the realistic range.
- Include an honest "don't know / rather not say" style option only for sensitive
  or safety questions.
- Never use the words kill, killing, die, dying, death, suicide, suicidal, or
  "end your life". Soft safety chips only ("unsafe with myself", "someone looking out").
- If the question is open-ended and chips would flatten it (e.g. "tell me what's
  been going on", "what's that been like", "tell me more"), return an empty list.
- Do not write form labels ("mild disruption", "moderate", "severe").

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
Previously known: {prior_known}
Message: {message}

Fill anything clearly stated — even if they answered several items in one breath.
If they say a previously known fact is unchanged, copy it into updates.
Do not leave a gap when the message already covers it. Prefer reusing their words.
Spine shortcuts: OPEN = what's going on; M03 = roughly how long; F07 = how
daily life is getting hit (can't work, relationships, getting through the day);
D18 = feels unsafe with themselves (yes/no/unsure — soft wording is enough).
Do NOT fill F07 from naming the problem, from "work is a mess", or from
tired/exhausted/wrecked alone. Do NOT fill D18 or flag suicidality from
exhaustion, tiredness, low mood, or feeling wrecked. Fill D18 only from
"unsafe with myself" / "don't want to be here" / "I'm okay" on a safety ask.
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
        # Discovery catalogue: gate questions and the important discriminators
        # are always visible so one spontaneous response can populate several
        # items before the pathway is formally opened.
        ids += [qid for qid in GATES if qid not in ids]
        for important in PATHWAY_IMPORTANT.values():
            ids += [qid for qid in important if qid not in ids]
        ids += [q.id for q in QUESTIONS if q.safety and q.id not in ids]
        ids += [q for q in opened_pathways(session.answers) if q not in ids]
        ids += [q for q in important_opened(session.answers) if q not in ids]
        ids += [q for q in session.answers if q not in ids]
        # A few always-useful rule-outs stay visible so a spontaneous mention lands.
        for extra in ("M02", "D03", "D10", "D12", "D14", "F01", "SUB01", "MED01", "FH01"):
            if extra in BY_ID and extra not in ids:
                ids.append(extra)
        picked = [i for i in ids if i in BY_ID and i not in NOT_ASKED]
    return "\n".join(f"- {BY_ID[i].id}: {BY_ID[i].text}" for i in picked if i in BY_ID)


def _priority_gaps(session: Session) -> list[str]:
    return _spoken_gaps(session)


def _assistant_asked_safety(session: Session) -> bool:
    if session.last_question_id == "D18":
        return True
    asked = " ".join(t.text for t in session.turns if t.role == "assistant")
    t = asked.lower()
    return any(
        marker in t
        for marker in (
            "unsafe",
            "looking out for you",
            "life isn't worth it",
            "life is not worth it",
            "wouldn't wake up",
            "would not wake up",
            "hurting yourself",
        )
    )


def _apply_extract(session: Session, data: dict[str, Any], message: str) -> None:
    raised = _blob_has(message, _UNSAFETY_MARKERS)
    impact = _blob_has(message, _IMPACT_MARKERS)
    for qid, payload in (data.get("updates") or {}).items():
        if qid not in BY_ID or not isinstance(payload, dict):
            continue
        conf = float(payload.get("confidence") or 0)
        if conf < 0.5:
            continue
        if qid == "D18" and not raised and not _assistant_asked_safety(session):
            continue
        if qid == "F07" and not impact and not _assistant_asked_impact(session):
            continue
        session.answers[qid] = {
            "value": payload.get("value"),
            "confidence": conf,
            "raw": message[:400],
            "source": "extract",
        }
    for sig in data.get("safety_signals") or []:
        s = str(sig).lower()
        if s == "suicidality" and not raised:
            continue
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


def _prior_known_map(session: Session) -> dict[str, Any]:
    known = session.prior_memory.get("known_answers") if session.prior_memory else None
    if isinstance(known, dict) and known:
        out: dict[str, Any] = {}
        for qid, a in known.items():
            val = a.get("value") if isinstance(a, dict) else a
            if val not in (None, "", "unknown"):
                out[qid] = val
        if out:
            return out
    if not session.prior_notes:
        return {}
    try:
        from karma.notes import prior_known

        return prior_known(session.prior_notes[0])
    except Exception:
        return {}


async def extract_answers(client: AzureClient, session: Session, message: str) -> dict[str, Any]:
    prompt = EXTRACT_PROMPT.format(
        catalog=_catalog_snippet(session),
        existing=json.dumps({k: v.get("value") for k, v in session.answers.items()}, ensure_ascii=False)[:2000],
        prior_known=json.dumps(_prior_known_map(session), ensure_ascii=False)[:800],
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


MIN_TURNS = 4
MAX_TURNS = 20


def _blocking_gaps(session: Session) -> bool:
    """Call cannot end while core, important pathway, or safety gaps remain."""
    if session.core_gaps():
        return True
    if safety_gate_open(session.answers, session.safety_flags):
        return True
    return False


def _maybe_complete(
    session: Session,
    msg: str,
    decision: RoutingDecision | None = None,
) -> bool:
    """End only when the spine and important opened-pathway items are resolved.

    Coverage percent and turn count must not skip unanswered CORE_REQUIRED
    items, required active-pathway discriminators, or an open safety gate.
    """
    if not any(t.role == "user" for t in session.turns):
        return False
    if decision is not None and not decision.should_close:
        return False
    if _blocking_gaps(session):
        return False
    session.complete = True
    session.doctor_packet = build_doctor_packet(session)
    return True


async def suggest_chips(client: AzureClient, question: str, language_code: str) -> list[str]:
    """Tappable answer options for chat mode. Best-effort — never blocks a turn."""
    q = (question or "").strip()
    if not q:
        return []
    try:
        data = await client.chat_json(
            [
                {"role": "system", "content": "You write patient-facing answer options. JSON only. English only. Never use kill, die, suicide, or death."},
                {
                    "role": "user",
                    "content": CHIPS_PROMPT.format(question=q),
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


def _spoken_messages(
    session: Session,
    user_text: str,
    decision: RoutingDecision,
) -> list[dict[str, str]]:
    stage = _flow_stage(session, user_text, decision)
    hint = _STAGE_HINT.get(stage, _STAGE_HINT["STAY"])
    user_turns = sum(1 for t in session.turns if t.role == "user")

    prior = ""
    mem = session.prior_memory or {}
    last = session.prior_notes[0] if session.prior_notes else {}
    if mem or last:
        known_then = _prior_known_map(session)
        quotes = mem.get("last_quotes") or last.get("recent_utterances") or []
        prior = (
            "Previous intake — already known. Ask what changed if it matters. "
            "Do not re-ask information that is already clear.\n"
            "They said: " + json.dumps(quotes, ensure_ascii=False)[:400] + "\n"
            "Known then: " + json.dumps(known_then, ensure_ascii=False)[:800] + "\n"
        )

    known = {
        k: v.get("value")
        for k, v in session.answers.items()
        if v and v.get("value") not in (None, "", "unknown")
    }
    already_asked = [t.text for t in session.turns if t.role == "assistant"][-8:]
    asked_block = "\n".join(f"- {q}" for q in already_asked) or "- (none yet)"
    history = "\n".join(f"{t.role}: {t.text}" for t in session.turns[-6:])
    last_user = (user_text or "").strip()
    user = (
        f"{prior}"
        f"CURRENT MOVE: {stage}\n"
        f"{hint}\n"
        f"Known answers (already covered — never re-ask): "
        f"{json.dumps(known, ensure_ascii=False)[:1500]}\n"
        f"Treat Known AND the patient's last message as already covered. "
        f"Do not ask about anything they just told you.\n"
        f"Questions already asked — do not ask these again:\n{asked_block}\n"
        f"Safety: {session.safety_flags}\n"
        f"Patient turns so far: {user_turns}\n"
        f"Recent:\n{history}\n"
        f"Patient: {last_user}\n"
        f"Routing reason: {decision.reason_code}.\n"
        f"HARD RULE: Do not repeat, quote, or paraphrase the patient's last message. "
        f"Speak English only. Follow CURRENT MOVE and do not invent a clinical question."
    )
    return [{"role": "system", "content": VOICE_SYSTEM}, {"role": "user", "content": user}]


def _render_approved_question(decision: RoutingDecision) -> str:
    """Conversational shell around the exact approved patient-facing item."""
    if not decision.question_id or decision.question_id not in BY_ID:
        raise ValueError("Routing decision does not contain an approved question")
    prefix = "Okay. " if decision.priority in ("safety", "core") else "Mm. "
    return prefix + BY_ID[decision.question_id].text.strip()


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

    gates_before = set(opened_pathway_gates(session.answers))
    # Routing must happen after extraction has finalized. This preserves the
    # useful multi-item extraction behavior and guarantees the selected item is
    # based on the updated clinical state, not a stale snapshot.
    try:
        await extract_answers(client, session, text)
    except Exception:
        pass
    gates_after = opened_pathway_gates(session.answers)
    session.pathway = list(gates_after)
    newly_opened = tuple(g for g in gates_after if g not in gates_before)
    needs_stay = (
        _qid_known(session, "OPEN")
        and not _stay_done(session)
        and not _story_has_shape(session, text)
    )
    decision = choose_next_question(
        session,
        needs_stay=needs_stay,
        urgent_safety=_patient_raised_unsafety(session, text),
        newly_opened=newly_opened,
    )
    record_routing_decision(session, decision)

    full: list[str] = []
    try:
        if decision.question_id:
            # Clinical content is deterministic. The approved inventory already
            # contains warm patient-facing wording, so the model cannot invent
            # or substitute a different question.
            delta = _render_approved_question(decision)
            full.append(delta)
            yield {"type": "assistant_delta", "delta": delta}
        else:
            messages = _spoken_messages(session, text, decision)
            async for delta in client.chat_stream(messages, temperature=0.65, max_tokens=180):
                full.append(delta)
                yield {"type": "assistant_delta", "delta": delta}
    except Exception as exc:  # noqa: BLE001
        msg = "I'm still here. Take a second — what were you saying?"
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

    msg = "".join(full).strip()
    if not msg and decision.question_id:
        msg = _render_approved_question(decision)
    if not msg:
        msg = "Thanks for sharing that. I'll pass this on to your clinician, and you can rest now."
    session.turns.append(Turn(role="assistant", text=msg))
    _maybe_complete(session, msg, decision)
    try:
        from karma.notes import refresh_and_save

        refresh_and_save(session)
    except Exception:
        pass

    chips: list[str] = []
    if not session.complete and want_chips:
        chips = await suggest_chips(client, msg, session.language_code)

    # If model tried to wrap too early, strip goodbye vibe by not marking done
    yield {
        "type": "final",
        "assistant": msg,
        "session": session.to_patient(),
        "chips": chips,
        "safety_gate": bool(
            set(session.safety_flags) & {"suicidality", "violence", "psychosis"}
        ) or any(g in gates_after for g in ("D18", "B17", "VR01", "P01", "SR10")),
        "done": session.complete,
    }


async def start_session(
    client: AzureClient,
    session: Session,
    *,
    language_code: str | None = None,
) -> dict[str, Any]:
    session.language_code = "en-IN"
    opening = opening_for("en-IN") or OPENINGS["en-IN"]
    mem = session.prior_memory or {}
    if not mem and session.prior_notes:
        last = session.prior_notes[0]
        mem = {
            "last_note": last.get("note"),
            "last_quotes": last.get("recent_utterances") or [],
            "not_asked": [{"id": i, "label": i} for i in (last.get("left_gates") or [])],
            "follow_ups": [],
        }
    if mem:
        try:
            from karma.notes import memory_bits

            bits = memory_bits(mem)
        except Exception:
            bits = {}
        quote = bits.get("quote") or bits.get("note") or ""
        left = bits.get("not_asked") or ""
        follow = bits.get("follow") or ""
        if quote or left or follow:
            hook = quote or follow or left
            opening = return_opening_for(session.language_code, str(hook))
    session.turns.append(Turn(role="assistant", text=opening))
    # Empty openings are not stored on the profile — first real turn writes.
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
