"""Normalize one free-text patient answer against a Mood MVP QuestionSpec.

Only the current QuestionSpec and this turn's answer_text are used.
The LLM decides both ``normalized`` and ``evidence`` for that question alone.
"""

from __future__ import annotations

import re
from typing import Any

from karma.azure_client import AzureClient
from karma.mood_mvp_questions import AnswerKind, QuestionSpec, mvp_reply_chips

SYSTEM_PROMPT = """You are a clinical answer normalizer for a mood interview.

You receive exactly ONE question (id, feature, wording, answer_kind) and ONE
patient_reply from this turn. You must decide:
  1) normalized — the structured value for THIS question only
  2) evidence   — a verbatim contiguous substring of patient_reply that supports it

Hard rules:
- Use only patient_reply + the question fields. No prior turns. No other questions.
- If the reply mixes topics, use ONLY the part that answers THIS question.
- evidence must be copied exactly from patient_reply (contiguous characters).
  Prefer the shortest sufficient quote.
- Do not invent facts. Do not paraphrase evidence.
- You choose normalized; the backend only validates the type/allowed set.
- For SYMPTOM / TRI_STATE: prefer a clear PRESENT/ABSENT or YES/NO when the
  patient addressed THIS question. Use UNCERTAIN/UNSURE only when the reply
  truly does not answer it (off-topic, refused, or impossible to tell).
- Mild / partial / intermittent endorsement still counts as PRESENT for
  screening (e.g. "a little", "somewhat", "sometimes", "okayish but a bit low",
  "a bit mundane"). Do not mark those UNCERTAIN.
"""


def _look_for(spec: QuestionSpec) -> str:
    """What the model should attend to for this clinical feature."""
    feature = spec.feature
    hints = {
        "presenting_mood_concern": (
            "Look for how they have been feeling emotionally lately "
            "(low, okay, energetic, irritable, mixed, etc.)."
        ),
        "current_mood_duration_days": (
            "Look for how long the CURRENT mood change has been going on "
            "(days, weeks, months, 'a few …', 'about …')."
        ),
        "activation_duration_days": (
            "Look for how long the high-energy / wired / irritable spell lasted "
            "(days, weeks; convert to whole days)."
        ),
        "depressed_mood": "Look for low, sad, empty, or hopeless mood vs their usual self.",
        "anhedonia": "Look for loss of interest or pleasure in usual activities.",
        "low_energy": "Look for fatigue, low energy, or feeling drained.",
        "sleep_change": "Look for sleeping more, less, insomnia, or broken sleep.",
        "appetite_change": "Look for eating more or less / appetite change.",
        "weight_change": "Look for weight gain or loss.",
        "concentration_or_indecision": "Look for trouble concentrating or deciding.",
        "worthlessness_or_guilt": "Look for worthlessness, guilt, or self-blame.",
        "psychomotor_agitation": "Look for restlessness / can't sit still.",
        "psychomotor_retardation": "Look for slowed movement or speech.",
        "death_or_self_harm_thoughts": (
            "Look for feeling unsafe with themselves or thoughts of death/self-harm "
            "(soft language is enough). Soft denial → ABSENT."
        ),
        "active_suicidal_ideation": (
            "Look for whether heavy/unsafe thoughts are more than a fleeting feeling "
            "(active ideation). Soft denial → ABSENT."
        ),
        "suicidal_plan": (
            "Look for whether they have thought through how they would act on it. "
            "Soft denial → ABSENT."
        ),
        "suicidal_intent": (
            "Look for feeling pulled to act vs thoughts only. Soft denial → ABSENT."
        ),
        "access_to_means": (
            "Look for whether they would have a way to hurt themselves if it got that "
            "bad. Soft denial → ABSENT."
        ),
        "preparatory_behavior": (
            "Look for any steps taken toward acting on the thoughts. Soft denial → ABSENT."
        ),
        "recent_attempt_or_self_harm": (
            "Look for recent self-harm or suicide attempt. Soft denial → ABSENT."
        ),
        "lifetime_attempt_history": (
            "Look for any past attempt to end their life. Soft denial → ABSENT."
        ),
        "command_hallucinations_self_harm": (
            "Look for hearing/experiencing things telling them to harm themselves. "
            "Soft denial → ABSENT."
        ),
        "substance_acute_risk": (
            "Look for drinking or using that makes judgment/control worse. Soft denial → ABSENT."
        ),
        "immediate_support_available": (
            "Look for whether someone is looking out for them / can help now. "
            "Yes → PRESENT; no → ABSENT."
        ),
        "able_to_keep_safe_now": (
            "Look for whether they can keep themselves safe until they see a clinician. "
            "Yes → PRESENT; no → ABSENT."
        ),
        "depressive_symptoms_same_period": (
            "Look for whether the depressive symptoms happened in the SAME period."
        ),
        "depressive_episode_two_weeks": (
            "Look for whether the depressive spell lasted about two weeks or longer."
        ),
        "functional_impairment": (
            "Look for how much daily life / work / relationships are getting hit."
        ),
        "lifetime_activation_history": (
            "Look for ANY past stretch of unusually high energy, wired, or much more "
            "irritable than their normal self (lifetime)."
        ),
        "decreased_need_for_sleep": (
            "Look for sleeping less than usual WITHOUT feeling tired."
        ),
        "activation_baseline_change": (
            "Look for whether others would notice they were different from usual."
        ),
        "elevated_or_expansive_mood": "Look for unusually high, elevated, or expansive mood.",
        "irritable_mood": "Look for unusually irritable mood during an activation spell.",
        "grandiosity": "Look for feeling unusually powerful, special, or grandiose.",
        "increased_energy_or_activity": "Look for increased energy or activity.",
        "pressured_or_increased_speech": "Look for talking much more / pressured speech.",
        "racing_thoughts_or_flight_of_ideas": "Look for racing thoughts or ideas flying.",
        "distractibility": "Look for being easily distracted during that spell.",
        "increased_goal_directed_activity": "Look for unusual goal-driven busy-ness.",
        "risky_or_high_consequence_activity": (
            "Look for risky spending, sex, driving, or other high-consequence acts."
        ),
        "activation_marked_impairment": (
            "Look for serious problems from the activation spell (work, relationships, etc.)."
        ),
        "activation_hospitalization": "Look for hospital admission related to that spell.",
        "activation_psychosis": "Look for loss of touch with reality / psychosis in that spell.",
        "possible_substance_contribution": (
            "Look for substances/alcohol possibly causing or worsening symptoms."
        ),
        "possible_medication_contribution": (
            "Look for medications possibly causing or worsening symptoms."
        ),
        "possible_medical_condition_contribution": (
            "Look for a medical/neurological condition possibly causing symptoms."
        ),
    }
    return hints.get(
        feature,
        f"Look only for information that answers this feature: {feature}.",
    )


def _kind_instructions(spec: QuestionSpec) -> str:
    kind = spec.answer_kind
    allowed = list(spec.allowed_values)
    look = _look_for(spec)

    if kind == AnswerKind.SYMPTOM:
        choices = ", ".join(allowed or ("PRESENT", "ABSENT", "UNCERTAIN"))
        return (
            f"{look}\n"
            f"answer_kind=SYMPTOM. Set normalized to exactly one of: {choices}.\n"
            "PRESENT = endorsed / worsened / changed for THIS symptom, even if mild "
            "(a little, somewhat, sometimes, okayish but…, a bit low, mundane).\n"
            "ABSENT = denied / same as usual / no problem for THIS symptom.\n"
            "UNCERTAIN = reply does not answer THIS symptom at all.\n"
            "Do NOT use UNCERTAIN for soft or partial endorsements.\n"
            'Example: sleep-change question; reply "I\'ve been sleeping only 4 hours lately" '
            '→ {"normalized":"PRESENT","evidence":"sleeping only 4 hours"}\n'
            'Example: anhedonia; reply "a little bit mundane" '
            '→ {"normalized":"PRESENT","evidence":"a little bit mundane"}\n'
            'Example: low energy; reply "okayish but a bit low sometimes" '
            '→ {"normalized":"PRESENT","evidence":"a bit low sometimes"}\n'
            'Example: appetite question; reply "pretty much the same" '
            '→ {"normalized":"ABSENT","evidence":"pretty much the same"}'
        )

    if kind == AnswerKind.TRI_STATE:
        choices = ", ".join(allowed or ("YES", "NO", "UNSURE"))
        return (
            f"{look}\n"
            f"answer_kind=TRI_STATE. Set normalized to exactly one of: {choices}.\n"
            "YES = clear affirmative for THIS question.\n"
            "NO = clear negative for THIS question.\n"
            "UNSURE = uncertain, approximate, or insufficient for THIS question."
        )

    if kind == AnswerKind.FUNCTION:
        choices = ", ".join(
            allowed
            or (
                "NONE_OR_MINIMAL",
                "CLEAR_BUT_MANAGEABLE",
                "MAJOR_DISRUPTION",
                "UNCERTAIN",
            )
        )
        return (
            f"{look}\n"
            f"answer_kind=FUNCTION. Set normalized to exactly one of: {choices}.\n"
            "NONE_OR_MINIMAL = little or no day-to-day impact.\n"
            "CLEAR_BUT_MANAGEABLE = noticeable but manageable impairment.\n"
            "MAJOR_DISRUPTION = severe disruption of functioning.\n"
            "UNCERTAIN = cannot tell from the reply."
        )

    if kind == AnswerKind.DURATION_DAYS:
        return (
            f"{look}\n"
            "answer_kind=DURATION_DAYS.\n"
            "YOU must convert the patient's duration language into a whole number of days "
            "(integer), or \"UNSURE\" if they cannot estimate.\n"
            "Approximate phrases ARE allowed — pick a reasonable mid estimate:\n"
            '  "a few days" / "few days" → 3\n'
            '  "about a week" / "a week" → 7\n'
            '  "about 2 weeks" / "two weeks" → 14\n'
            '  "a few weeks" → 21\n'
            '  "about a month" / "a month" → 30\n'
            '  "a few months" / "few months" → 90\n'
            '  "about 6 months" → 180\n'
            '  "a year" / "about a year" → 365\n'
            '  "not sure" / "I don\'t know" / "unsure" → "UNSURE"\n'
            "If they give an exact number of days/weeks/months, convert exactly "
            "(weeks×7, months×30).\n"
            "evidence = the duration words copied verbatim from patient_reply "
            '(e.g. "A few months", "About 2 weeks").\n'
            'Example: reply "A few months" → {"normalized":90,"evidence":"A few months"}\n'
            'Example: reply "About 2 weeks" → {"normalized":14,"evidence":"About 2 weeks"}\n'
            'Example: reply "Not sure" → {"normalized":"UNSURE","evidence":"Not sure"}'
        )

    # FREE_TEXT
    return (
        f"{look}\n"
        "answer_kind=FREE_TEXT. Set normalized to a concise capture of their answer "
        "for THIS question (prefer their wording, lightly cleaned).\n"
        "evidence = supporting substring from patient_reply.\n"
        "If empty or off-topic, set both normalized and evidence to \"\"."
    )


def _build_user_prompt(spec: QuestionSpec, answer_text: str) -> str:
    allowed_line = (
        f"allowed_values: {list(spec.allowed_values)}\n"
        if spec.allowed_values
        else "allowed_values: (none — follow answer_kind rules)\n"
    )
    return (
        "Decide normalized + evidence for THIS question only.\n\n"
        f"question_id: {spec.id}\n"
        f"feature: {spec.feature}\n"
        f"criterion: {spec.criterion or '(none)'}\n"
        f"question_text: {spec.text}\n"
        f"answer_kind: {spec.answer_kind.value}\n"
        f"{allowed_line}\n"
        f"{_kind_instructions(spec)}\n\n"
        "Return JSON only:\n"
        '{"normalized": <value>, "evidence": "<verbatim substring from patient_reply>"}\n\n'
        "patient_reply:\n"
        f"{answer_text}"
    )


def _fallback_normalized(spec: QuestionSpec) -> Any:
    kind = spec.answer_kind
    if kind == AnswerKind.SYMPTOM:
        return "UNCERTAIN"
    if kind == AnswerKind.TRI_STATE:
        return "UNSURE"
    if kind == AnswerKind.FUNCTION:
        return "UNCERTAIN"
    if kind == AnswerKind.DURATION_DAYS:
        return "UNSURE"
    return ""


# Exact chip / short-phrase maps so a failed LLM cannot stall the interview.
_DURATION_HEURISTICS: dict[str, Any] = {
    "a few days": 3,
    "few days": 3,
    "about 2 weeks": 14,
    "about two weeks": 14,
    "two weeks": 14,
    "2 weeks": 14,
    "a few months": 90,
    "few months": 90,
    "not sure": "UNSURE",
    "i don't know": "UNSURE",
    "i do not know": "UNSURE",
    "unsure": "UNSURE",
}

_WORD_AMOUNTS: dict[str, int] = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "few": 3,
    "several": 4,
    "couple": 2,
}

# Feature → phrases that endorse PRESENT / ABSENT in free-text replies.
_FEATURE_PRESENT: dict[str, tuple[str, ...]] = {
    "depressed_mood": (
        "sad",
        "low",
        "empty",
        "hopeless",
        "cry",
        "crying",
        "depressed",
        "down",
        "flat",
    ),
    "anhedonia": (
        "less enjoyable",
        "less interesting",
        "no interest",
        "feel nothing",
        "nothing is enjoyable",
        "don't enjoy",
        "do not enjoy",
        "used to look forward",
        "feels like work",
        "mundane",
        "boring",
        "less fun",
        "not fun",
        "no fun",
        "meh",
        "blah",
        "joyless",
    ),
    "low_energy": (
        "lower than usual",
        "low energy",
        "no energy",
        "exhausted",
        "drained",
        "fatigue",
        "tired all",
        "no stamina",
        "a bit low",
        "bit low",
        "somewhat low",
        "kinda low",
        "kind of low",
        "rather low",
        "a little low",
        "little low",
        "low sometimes",
        "energy is low",
        "feeling tired",
        "get tired",
        "easily tired",
        "worn out",
    ),
    "sleep_change": (
        "sleep badly",
        "sleeping less",
        "sleeping more",
        "sleep more",
        "sleep less",
        "sleep way more",
        "sleep way less",
        "can't sleep",
        "cannot sleep",
        "can't fall asleep",
        "cannot fall asleep",
        "fall asleep",
        "falling asleep",
        "insomnia",
        "wake",
        "waking",
        "broken sleep",
        "inconsistent",
        "stay up",
        "stayed up",
        "up really late",
        "up late",
        "don't feel tired",
        "do not feel tired",
        "mind won't switch",
        "mind wont switch",
        "switch off",
        "exhausted",
        "oversleep",
        "oversleeping",
    ),
    "appetite_change": (
        "eating less",
        "eating more",
        "eating much less",
        "eating much more",
        "no appetite",
        "lost appetite",
        "appetite dropped",
        "appetite increased",
    ),
    "weight_change": (
        "gained weight",
        "lost weight",
        "weight went up",
        "weight went down",
        "heavier",
        "lighter",
        "put on weight",
    ),
    "concentration_or_indecision": (
        "hard to focus",
        "can't focus",
        "cannot focus",
        "trouble concentrating",
        "easily distracted",
        "indecisive",
        "can't decide",
    ),
    "worthlessness_or_guilt": (
        "worthless",
        "failure",
        "guilt",
        "disappointed in myself",
        "blame myself",
    ),
}

# Denial / "no change" language — checked before PRESENT keywords.
# Avoid bare "normal" / "as usual" (they match "not normal", "not as usual").
_ABSENT_SAME_PATTERNS: tuple[str, ...] = (
    "pretty much the same",
    "much the same",
    "about the same",
    "roughly the same",
    "more or less the same",
    "stayed the same",
    "remains the same",
    "remain the same",
    "the same as usual",
    "same as usual",
    "same as before",
    "no change",
    "not changed",
    "hasn't changed",
    "hasnt changed",
    "have not changed",
    "haven't changed",
    "unchanged",
    "no different",
    "not different",
    "is normal",
    "feels normal",
    "feeling normal",
    "back to normal",
    "pretty normal",
    "quite normal",
)

_FEATURE_ABSENT: dict[str, tuple[str, ...]] = {
    "depressed_mood": ("not sad", "not low", "mood is fine", "feeling okay", "feeling fine"),
    "anhedonia": ("still enjoy", "i still enjoy", "still look forward"),
    "low_energy": ("about normal", "energy is fine", "energy is normal", "unusually high"),
    "sleep_change": (
        "sleep is about the same",
        "sleep is fine",
        "sleeping normally",
        "sleep is the same",
        "pretty much the same",
    ),
    "appetite_change": (
        "appetite is the same",
        "appetite is fine",
        "appetite has been pretty much the same",
        "appetite has been the same",
        "pretty much the same",
        "eating the same",
        "eat the same",
        "no change in appetite",
    ),
    "weight_change": (
        "weight is stable",
        "weight is the same",
        "weight hasn't changed",
        "no weight change",
        "pretty much the same",
    ),
}

_SYMPTOM_HEURISTICS: dict[str, str] = {
    "yes": "PRESENT",
    "yeah": "PRESENT",
    "yep": "PRESENT",
    "yes, sometimes": "PRESENT",
    "yes, i've been low": "PRESENT",
    "yes, ive been low": "PRESENT",
    "yes, less enjoyment": "PRESENT",
    "lower than usual": "PRESENT",
    "sleeping less": "PRESENT",
    "sleeping more": "PRESENT",
    "eating much less": "PRESENT",
    "eating much more": "PRESENT",
    "yes, weight changed": "PRESENT",
    "yes, hard to focus": "PRESENT",
    "yes, more than usual": "PRESENT",
    "yes, slowed down": "PRESENT",
    "yes, restless inside": "PRESENT",
    "yes, slept less but felt fine": "PRESENT",
    "yes, unusually high": "PRESENT",
    "yes, much more confident": "PRESENT",
    "yes, much more active": "PRESENT",
    "yes, talking more/faster": "PRESENT",
    "yes, thoughts racing": "PRESENT",
    "yes, easily distracted": "PRESENT",
    "yes, many more plans": "PRESENT",
    "yes, riskier than usual": "PRESENT",
    "yes, more irritable": "PRESENT",
    "yes, serious problems": "PRESENT",
    "yes, more than fleeting": "PRESENT",
    "pulled to act": "PRESENT",
    "yes, recently": "PRESENT",
    "yes, in the past": "PRESENT",
    "yes, it makes it worse": "PRESENT",
    "yes, someone is there": "PRESENT",
    "yes, i can stay safe": "PRESENT",
    "no": "ABSENT",
    "no, not really": "ABSENT",
    "no, i still enjoy things": "ABSENT",
    "about normal": "ABSENT",
    "unusually high": "ABSENT",  # not low energy
    "sleep is about the same": "ABSENT",
    "appetite is the same": "ABSENT",
    "no, weight is stable": "ABSENT",
    "no, focus is fine": "ABSENT",
    "no, i feel safe": "ABSENT",
    "no i feel safe": "ABSENT",
    "i feel safe": "ABSENT",
    "no, just passing": "ABSENT",
    "thoughts only": "ABSENT",
    "not sure": "UNCERTAIN",
    "i'm not sure": "UNCERTAIN",
    "im not sure": "UNCERTAIN",
    "i'd rather not say": "UNCERTAIN",
    "i would rather not say": "UNCERTAIN",
    "it comes and goes": "UNCERTAIN",
    "sometimes": "UNCERTAIN",
}

_TRI_STATE_HEURISTICS: dict[str, str] = {
    "yes": "YES",
    "yeah": "YES",
    "yep": "YES",
    "yes, same period": "YES",
    "yes, about two weeks": "YES",
    "no": "NO",
    "no, different times": "NO",
    "no, shorter": "NO",
    "not sure": "UNSURE",
    "i'm not sure": "UNSURE",
    "im not sure": "UNSURE",
    "unsure": "UNSURE",
}

_FUNCTION_HEURISTICS: dict[str, str] = {
    "barely getting in the way": "NONE_OR_MINIMAL",
    "noticeable but manageable": "CLEAR_BUT_MANAGEABLE",
    "major disruption": "MAJOR_DISRUPTION",
    "not sure": "UNCERTAIN",
    "i'm not sure": "UNCERTAIN",
}


def _duration_from_text(key: str, text: str) -> dict[str, Any] | None:
    if key in _DURATION_HEURISTICS:
        return {"normalized": _DURATION_HEURISTICS[key], "evidence": text[:320]}
    if any(p in key for p in ("not sure", "don't know", "do not know", "unsure", "no idea")):
        return {"normalized": "UNSURE", "evidence": text[:80]}
    m = re.search(
        r"\b(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|few|several|couple)\s*"
        r"(days?|weeks?|months?|years?)\b",
        key,
    )
    if not m:
        return None
    raw_n, unit = m.group(1), m.group(2)
    n = int(raw_n) if raw_n.isdigit() else _WORD_AMOUNTS.get(raw_n, 0)
    if n <= 0:
        return None
    if unit.startswith("day"):
        days = n
    elif unit.startswith("week"):
        days = n * 7
    elif unit.startswith("month"):
        days = n * 30
    else:
        days = n * 365
    return {"normalized": days, "evidence": text[:320]}


def _symptom_from_text(spec: QuestionSpec, key: str, text: str) -> dict[str, Any] | None:
    mapped = _SYMPTOM_HEURISTICS.get(key)
    if mapped and (not spec.allowed_values or mapped in spec.allowed_values):
        return {"normalized": mapped, "evidence": text[:320]}

    def _has(phrase: str) -> bool:
        # Multi-word: substring. Single token: word boundary (avoid "normal" in "abnormally").
        if " " in phrase:
            return phrase in key
        return re.search(rf"\b{re.escape(phrase)}\b", key) is not None

    # "pretty much the same" / no-change — before Yes/PRESENT keywords.
    # Deploy was marking these PRESENT because bare feature words matched.
    if any(_has(p) for p in _ABSENT_SAME_PATTERNS):
        return {"normalized": "ABSENT", "evidence": text[:320]}

    # Chip phrase as prefix / contained phrase (long narrative after a Yes chip).
    for phrase, val in sorted(_SYMPTOM_HEURISTICS.items(), key=lambda kv: -len(kv[0])):
        if len(phrase) < 3:
            continue
        if key.startswith(phrase + " ") or key.startswith(phrase + ",") or key.startswith(phrase + "."):
            if not spec.allowed_values or val in spec.allowed_values:
                return {"normalized": val, "evidence": text[:320]}
        if len(phrase) >= 10 and phrase in key:
            if not spec.allowed_values or val in spec.allowed_values:
                return {"normalized": val, "evidence": text[:320]}

    if key.startswith("yes") or key.startswith("yeah") or key.startswith("yep"):
        return {"normalized": "PRESENT", "evidence": text[:320]}
    if re.match(r"^(no|nope|not really)\b", key):
        return {"normalized": "ABSENT", "evidence": text[:320]}

    feature = spec.feature or ""
    for phrase in _FEATURE_ABSENT.get(feature, ()):
        if _has(phrase):
            return {"normalized": "ABSENT", "evidence": text[:320]}
    if any(_has(p) for p in _FEATURE_PRESENT.get(feature, ())):
        return {"normalized": "PRESENT", "evidence": text[:320]}
    return None


def _heuristic_normalize(spec: QuestionSpec, reply: str) -> dict[str, Any] | None:
    """Deterministic capture for chips and clear free-text when the LLM is weak."""
    text = (reply or "").strip()
    if not text:
        return None
    key = " ".join(text.lower().split())

    kind = spec.answer_kind
    if kind == AnswerKind.FREE_TEXT:
        return {"normalized": text[:400], "evidence": text[:320]}

    if kind == AnswerKind.DURATION_DAYS:
        return _duration_from_text(key, text)

    if kind == AnswerKind.SYMPTOM:
        return _symptom_from_text(spec, key, text)

    if kind == AnswerKind.TRI_STATE:
        mapped = _TRI_STATE_HEURISTICS.get(key)
        if mapped and (not spec.allowed_values or mapped in spec.allowed_values):
            return {"normalized": mapped, "evidence": text[:320]}
        if key.startswith("yes"):
            return {"normalized": "YES", "evidence": text[:320]}
        if re.match(r"^(no|nope|not really)\b", key):
            return {"normalized": "NO", "evidence": text[:320]}
        return None

    if kind == AnswerKind.FUNCTION:
        mapped = _FUNCTION_HEURISTICS.get(key)
        if mapped and (not spec.allowed_values or mapped in spec.allowed_values):
            return {"normalized": mapped, "evidence": text[:320]}
        return None

    return None


def _heuristic_is_strong(spec: QuestionSpec, heuristic: dict[str, Any] | None) -> bool:
    if not heuristic:
        return False
    value = heuristic.get("normalized")
    if value in (None, "", "UNCERTAIN", "UNSURE"):
        return False
    if spec.answer_kind == AnswerKind.DURATION_DAYS:
        return value != "UNSURE"
    return True


def _norm_key(text: str) -> str:
    return " ".join((text or "").strip().lower().split())


def _is_chip_reply(spec: QuestionSpec, reply: str) -> bool:
    """True only for an exact UI chip tap (not typed free text)."""
    key = _norm_key(reply)
    if not key:
        return False
    try:
        chips = mvp_reply_chips(spec.id)
    except Exception:  # noqa: BLE001
        chips = []
    return any(_norm_key(c) == key for c in chips)


def _soft_content_normalize(spec: QuestionSpec, reply: str) -> dict[str, Any] | None:
    """Last-resort capture when LLM is empty/weak but the patient said something real."""
    text = (reply or "").strip()
    if not text:
        return None
    key = " ".join(text.lower().split())
    unsure = any(
        p in key
        for p in (
            "not sure",
            "not sure.",
            "don't know",
            "do not know",
            "unsure",
            "no idea",
            "can't say",
            "cannot say",
            "rather not say",
        )
    )
    kind = spec.answer_kind

    if kind == AnswerKind.DURATION_DAYS:
        hit = _duration_from_text(key, text)
        if hit:
            return hit
        return {"normalized": "UNSURE", "evidence": text[:80]} if unsure else None

    if kind == AnswerKind.SYMPTOM:
        hit = _symptom_from_text(spec, key, text)
        if hit:
            return hit
        if unsure:
            return {"normalized": "UNCERTAIN", "evidence": text[:80]}
        if re.match(r"^(no|nope|not really|never)\b", key):
            return {"normalized": "ABSENT", "evidence": text[:320]}
        if key.startswith("yes") or key.startswith("yeah") or key.startswith("yep"):
            return {"normalized": "PRESENT", "evidence": text[:320]}
        # Do NOT default long replies to PRESENT — that made deploy mark
        # "pretty much the same" as an endorsed symptom.
        return None

    if kind == AnswerKind.TRI_STATE:
        if unsure:
            return {"normalized": "UNSURE", "evidence": text[:80]}
        if key.startswith("yes"):
            return {"normalized": "YES", "evidence": text[:320]}
        if re.match(r"^(no|nope|not really)\b", key):
            return {"normalized": "NO", "evidence": text[:320]}
        return None

    if kind == AnswerKind.FUNCTION:
        mapped = _FUNCTION_HEURISTICS.get(key)
        if mapped:
            return {"normalized": mapped, "evidence": text[:320]}
        if unsure:
            return {"normalized": "UNCERTAIN", "evidence": text[:80]}
        return None

    return None


def _coerce_normalized(spec: QuestionSpec, raw: Any) -> Any:
    """Validate / coerce the model value into the QuestionSpec contract."""
    kind = spec.answer_kind

    if kind == AnswerKind.DURATION_DAYS:
        if raw is None or raw == "":
            return "UNSURE"
        text = str(raw).strip()
        upper = text.upper()
        if upper in {"UNSURE", "UNKNOWN", "NULL", "NONE", "N/A", "NA", "NOT SURE"}:
            return "UNSURE"
        try:
            days = int(float(text))
        except (TypeError, ValueError):
            return "UNSURE"
        return max(0, days)

    if kind == AnswerKind.FREE_TEXT:
        return "" if raw is None else str(raw).strip()

    value = "" if raw is None else str(raw).strip().upper()
    allowed = spec.allowed_values
    if allowed and value not in allowed:
        aliases = {
            "TRUE": "YES",
            "FALSE": "NO",
            "MAYBE": "UNSURE",
            "UNKNOWN": "UNCERTAIN" if kind == AnswerKind.SYMPTOM else "UNSURE",
            "PRESENT": "PRESENT",
            "ABSENT": "ABSENT",
            "YES": "YES",
            "NO": "NO",
        }
        mapped = aliases.get(value)
        if mapped and (not allowed or mapped in allowed):
            return mapped
        return _fallback_normalized(spec)
    if not value:
        return _fallback_normalized(spec)
    return value


def _find_verbatim(answer_text: str, evidence: str) -> str:
    """Return the exact slice of answer_text that matches evidence, or \"\"."""
    if not evidence or not answer_text:
        return ""
    if evidence in answer_text:
        return evidence

    lower_answer = answer_text.lower()
    lower_ev = evidence.lower().strip()
    idx = lower_answer.find(lower_ev)
    if idx >= 0:
        return answer_text[idx : idx + len(lower_ev)]

    # Whitespace-collapsed match, then map back onto the original reply.
    collapsed_ev = " ".join(evidence.split())
    if collapsed_ev:
        ans_parts: list[tuple[str, int]] = []
        buf: list[str] = []
        start = 0
        for i, ch in enumerate(answer_text):
            if ch.isspace():
                if buf:
                    ans_parts.append(("".join(buf), start))
                    buf = []
            else:
                if not buf:
                    start = i
                buf.append(ch)
        if buf:
            ans_parts.append(("".join(buf), start))
        ev_tokens = collapsed_ev.split()
        if ev_tokens and len(ans_parts) >= len(ev_tokens):
            lower_tokens = [t.lower() for t, _ in ans_parts]
            needle = [t.lower() for t in ev_tokens]
            for i in range(len(lower_tokens) - len(needle) + 1):
                if lower_tokens[i : i + len(needle)] == needle:
                    a0 = ans_parts[i][1]
                    last_tok, last_start = ans_parts[i + len(needle) - 1]
                    a1 = last_start + len(last_tok)
                    return answer_text[a0:a1]

    # Soft match: strip light punctuation and try again.
    def _soft(s: str) -> str:
        return "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in s.lower())

    soft_ans = _soft(answer_text)
    soft_ev = " ".join(_soft(evidence).split())
    if soft_ev and soft_ev in soft_ans:
        # Recover a reasonable window from the original using first/last soft words.
        words = soft_ev.split()
        if words:
            first, last = words[0], words[-1]
            # Find original span covering those words (case-insensitive).
            pattern = re.compile(
                re.escape(first) + r".{0,240}?" + re.escape(last),
                re.IGNORECASE | re.DOTALL,
            )
            m = pattern.search(answer_text)
            if m and len(m.group(0)) <= 280:
                return m.group(0).strip()

    # Partial: longest run of consecutive evidence words found in the reply.
    ev_words = [w for w in collapsed_ev.split() if len(w) > 1]
    if len(ev_words) >= 2:
        lower_words = answer_text.lower()
        best = ""
        for length in range(len(ev_words), 1, -1):
            for i in range(len(ev_words) - length + 1):
                chunk = " ".join(ev_words[i : i + length])
                idx = lower_words.find(chunk.lower())
                if idx >= 0 and len(chunk) > len(best):
                    best = answer_text[idx : idx + len(chunk)]
            if best and len(best.split()) >= 2:
                return best
    return ""


def _coerce_evidence(answer_text: str, evidence: Any) -> str:
    """Evidence must be a verbatim substring of this turn's answer_text only."""
    text = "" if evidence is None else str(evidence).strip()
    if not text:
        return ""
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        text = text[1:-1].strip()
    found = _find_verbatim(answer_text, text)
    if found:
        return found[:320]
    return ""


def _requires_evidence(spec: QuestionSpec, normalized: Any) -> bool:
    """Confident answers should be backed by a quote from this reply."""
    kind = spec.answer_kind
    if kind == AnswerKind.SYMPTOM:
        return normalized in {"PRESENT", "ABSENT"}
    if kind == AnswerKind.TRI_STATE:
        return normalized in {"YES", "NO"}
    if kind == AnswerKind.FUNCTION:
        return normalized in {
            "NONE_OR_MINIMAL",
            "CLEAR_BUT_MANAGEABLE",
            "MAJOR_DISRUPTION",
        }
    if kind == AnswerKind.DURATION_DAYS:
        return normalized not in (None, "", "UNSURE")
    if kind == AnswerKind.FREE_TEXT:
        return bool(normalized)
    return False


def _fallback_span_for_long_reply(reply: str, evidence_hint: str = "") -> str:
    """
    When the model paraphrase fails verbatim checks on a long reply, keep a
    short patient-authored span so clinician review still has a quote.
    Prefer a span near the hint tokens; else the first sentence.
    """
    text = (reply or "").strip()
    if not text:
        return ""
    if len(text) <= 160:
        return text

    hint_words = [w for w in " ".join((evidence_hint or "").split()).split() if len(w) > 2]
    lower = text.lower()
    for w in hint_words:
        idx = lower.find(w.lower())
        if idx >= 0:
            start = max(0, text.rfind(".", 0, idx) + 1)
            start = max(start, text.rfind("!", 0, idx) + 1)
            start = max(start, text.rfind("?", 0, idx) + 1)
            end = len(text)
            for sep in (".", "!", "?", ";"):
                j = text.find(sep, idx)
                if j >= 0:
                    end = min(end, j + 1)
            span = text[start:end].strip()
            if 12 <= len(span) <= 280:
                return span

    # First sentence-ish chunk.
    for sep in (". ", "! ", "? ", "; ", "\n"):
        cut = text.find(sep)
        if 20 <= cut <= 220:
            return text[: cut + 1].strip()
    return text[:160].rstrip() + ("…" if len(text) > 160 else "")


async def normalize_answer(
    question_spec: QuestionSpec,
    answer_text: str,
    client: AzureClient,
) -> dict[str, Any]:
    """
    Ask the LLM to produce normalized + evidence for one QuestionSpec.

    Exact UI chips resolve locally. Typed free-text always goes to the LLM with
    the question wording so it can decide PRESENT/ABSENT (etc.).

    Returns:
        {
            "question_id": <spec.id>,
            "normalized": <structured value for answer_kind>,
            "evidence": <verbatim supporting substring from answer_text>,
        }
    """
    reply = (answer_text or "").strip()
    if not reply:
        return {
            "question_id": question_spec.id,
            "normalized": _fallback_normalized(question_spec),
            "evidence": "",
        }

    heuristic = _heuristic_normalize(question_spec, reply)
    soft = _soft_content_normalize(question_spec, reply)
    chip = _is_chip_reply(question_spec, reply)

    # Chip taps only: skip LLM when the heuristic already maps the chip.
    if chip and _heuristic_is_strong(question_spec, heuristic):
        return {
            "question_id": question_spec.id,
            "normalized": heuristic["normalized"],
            "evidence": heuristic["evidence"],
        }
    if chip and question_spec.answer_kind == AnswerKind.FREE_TEXT and heuristic:
        return {
            "question_id": question_spec.id,
            "normalized": heuristic["normalized"],
            "evidence": heuristic["evidence"],
        }

    # Typed free-text (and unmapped chips): always ask the LLM with this question.
    try:
        data = await client.chat_json(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_prompt(question_spec, reply)},
            ],
            temperature=0.0,
            max_tokens=800,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"normalize_answer llm failed: {exc}")
        pick = heuristic if _heuristic_is_strong(question_spec, heuristic) else soft or heuristic
        if pick:
            return {
                "question_id": question_spec.id,
                "normalized": pick["normalized"],
                "evidence": pick.get("evidence") or reply[:320],
            }
        return {
            "question_id": question_spec.id,
            "normalized": _fallback_normalized(question_spec),
            "evidence": reply[:80],
        }

    raw_evidence = data.get("evidence") if isinstance(data, dict) else ""
    normalized = _coerce_normalized(question_spec, data.get("normalized") if isinstance(data, dict) else None)
    evidence = _coerce_evidence(reply, raw_evidence)

    # If the model gave a value but missed quoting, keep the patient reply.
    if not evidence and reply and normalized not in (None, ""):
        if len(reply) <= 160:
            evidence = reply
        else:
            evidence = _fallback_span_for_long_reply(reply, str(raw_evidence or ""))

    # Never downgrade a confident LLM value to UNCERTAIN for a bad quote —
    # keep the decision and attach a patient-authored span.
    if _requires_evidence(question_spec, normalized) and not evidence and reply:
        evidence = reply[:320]

    if (
        question_spec.answer_kind == AnswerKind.FREE_TEXT
        and normalized
        and not evidence
    ):
        evidence = reply[:240]
        normalized = reply[:400]

    # LLM returned weak/empty — fall back to heuristics so the interview moves.
    # Soft endorsements ("a bit mundane", "a bit low sometimes") must not stay
    # UNCERTAIN just because the free model was overly cautious.
    weak = normalized in (None, "", "UNCERTAIN", "UNSURE")
    if weak:
        # Re-run after LLM so expanded PRESENT keywords can rescue soft language.
        rescue = _heuristic_normalize(question_spec, reply) or soft
        if _heuristic_is_strong(question_spec, heuristic):
            normalized = heuristic["normalized"]
            evidence = heuristic.get("evidence") or evidence or reply[:320]
        elif rescue and _heuristic_is_strong(question_spec, rescue):
            normalized = rescue["normalized"]
            evidence = rescue.get("evidence") or evidence or reply[:320]
        elif soft and _heuristic_is_strong(question_spec, soft):
            normalized = soft["normalized"]
            evidence = soft.get("evidence") or evidence or reply[:320]
        elif soft and soft.get("normalized") not in (None, "", "UNCERTAIN", "UNSURE"):
            normalized = soft["normalized"]
            evidence = soft.get("evidence") or evidence or reply[:320]
        elif heuristic and heuristic.get("normalized") not in (None, "", "UNCERTAIN", "UNSURE"):
            normalized = heuristic["normalized"]
            evidence = heuristic.get("evidence") or evidence

    if (
        question_spec.answer_kind == AnswerKind.DURATION_DAYS
        and normalized == "UNSURE"
        and not evidence
        and reply
    ):
        evidence = reply[:80]

    return {
        "question_id": question_spec.id,
        "normalized": normalized,
        "evidence": evidence,
    }
