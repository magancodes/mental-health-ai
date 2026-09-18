"""Approved question catalogue and pathway rules.

The full item bank lives in `inventory.py`, extracted from the Karma AI Mood
Complete Question Inventory. This module describes which pathways a gate opens
and the small, clinically important subset that must be resolved before an
intake can close. The turn-by-turn selection algorithm lives in `routing.py`.

Design notes:
- A pre-consult is NOT the whole inventory. `CORE_REQUIRED` is a short spine.
  Everything else is pulled in only when a gate actually opens, so a patient with
  no activation history never gets dragged through the 22-item bipolar pathway.
- Three inventory IDs (MEL04, AT02, AT03) plus P04 are reuse/clinician rules
  rather than questions. They stay addressable by ID but are never asked aloud.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

try:
    from karma.inventory import INVENTORY, PATHWAYS, QIDS_DOMAINS, YMRS_DOMAINS

    _HAS_INVENTORY = True
except Exception:  # noqa: BLE001
    INVENTORY = []
    PATHWAYS = {}
    QIDS_DOMAINS = {}
    YMRS_DOMAINS = {}
    _HAS_INVENTORY = False


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    section: str
    required_for: tuple[str, ...] = ()
    safety: bool = False
    options: tuple[str, ...] = ()
    gate: bool = False
    criterion: str = ""
    scale: str = ""
    scale_domain: str = ""


def _askable(text: str) -> bool:
    """Reuse rules and clinician-completed items are never spoken to a patient."""
    return not text.strip().startswith("[No question")


# The free-narrative opener. Not an inventory ID — it is how the call starts,
# before any structured item is reached for.
OPEN = Question(
    id="OPEN",
    text="What has been going on with how you've been feeling lately?",
    section="entry",
    required_for=("intake",),
)

_FALLBACK: list[Question] = [
    OPEN,
    Question("M03", "Roughly how long has this been going on?", "mood_gate", ("gate",)),
    Question("D01", "Have you been feeling unusually low, sad, or empty?", "depression", ("depression",)),
    Question("D02", "Have you lost interest in things you usually enjoy?", "depression", ("depression",)),
    Question(
        "D18",
        "When it gets really heavy, do you feel unsafe with yourself?",
        "safety",
        ("safety",),
        safety=True,
        gate=True,
    ),
    Question(
        "B01",
        "Have you ever had a stretch where you felt unusually high-energy, wired, or much more irritable than your normal self?",
        "bipolar",
        ("bipolar",),
        gate=True,
    ),
    Question("F07", "Overall, how much is this getting in the way of daily life?", "function", ("function",)),
]


def _build() -> list[Question]:
    if not _HAS_INVENTORY:
        return list(_FALLBACK)
    out = [OPEN]
    for it in INVENTORY:
        out.append(
            Question(
                id=it.id,
                text=it.text,
                section=it.section,
                safety=bool(getattr(it, "safety", False)),
                options=tuple(getattr(it, "options", ()) or ()),
                gate=bool(getattr(it, "gate", False)),
                criterion=str(getattr(it, "criterion", "") or ""),
                scale=str(getattr(it, "scale", "") or ""),
                scale_domain=str(getattr(it, "scale_domain", "") or ""),
            )
        )
    return out


QUESTIONS: list[Question] = _build()
BY_ID: dict[str, Question] = {q.id: q for q in QUESTIONS}

# Items that exist as IDs but are derived / clinician-rated, never asked.
NOT_ASKED: set[str] = {q.id for q in QUESTIONS if not _askable(q.text)} | {"P04"}

ASKABLE: list[Question] = [q for q in QUESTIONS if q.id not in NOT_ASKED]

# The spine of a pre-consult. Short on purpose — depth comes from gates.
CORE_REQUIRED: list[str] = [
    qid
    for qid in ("OPEN", "M03", "D18", "F07")
    if qid in BY_ID
]

# Gate id -> items that gate opens. Real branching logic from the inventory.
GATES: dict[str, list[str]] = {
    gate: [qid for qid in ids if qid in BY_ID and qid not in NOT_ASKED]
    for gate, ids in (PATHWAYS or {}).items()
}

# A positive gate does not make every question in its pathway mandatory. These
# are the minimum discriminators needed for a useful pre-consult. Some pathways
# (sleep, suicide/violence risk) are refined dynamically below.
PATHWAY_IMPORTANT: dict[str, tuple[str, ...]] = {
    "M00": ("M02", "D01", "D02", "D03", "B01"),
    "D01": ("D02", "D03", "D04", "D12", "D14", "D19", "D20"),
    "D02": ("D19", "D20"),
    "D03": ("B01",),
    "D04": ("D09",),
    "D09": ("B01", "B02"),
    "D18": (),  # dynamic risk escalation in _important_for_gate()
    "SR10": ("P01",),
    "B01": ("B02", "B03", "B04", "B07", "B09", "B20", "B21", "B22"),
    "B17": (),  # dynamic violence escalation in _important_for_gate()
    "VR01": (),  # dynamic violence escalation in _important_for_gate()
    "B22": ("P01",),
    "P01": ("P02", "P03"),
    "MX01": ("B01", "B02", "B07", "B09", "B16"),
    "SEA01": ("SEA02", "SEA03"),
    "PM01": ("PM02", "PM03", "PM04"),
    "CAT01": ("CAT02", "CAT03", "CAT04"),
    "SUB01": ("SUB02", "SUB03", "SUB04"),
    "MED01": ("MED02", "MED04", "AD01"),
    "AD01": ("AD02", "B03", "B04", "B20"),
    "MEDC01": ("MEDC02", "MEDC03", "MEDC05"),
    "TR01": ("D04", "B17", "A01"),
    "FH01": ("FH03", "FH05", "FH07", "FH08", "FH09"),
}

# At most a small sample of these non-blocking details is asked. They are kept
# separate from the sufficient-resolution set so completion never depends on
# walking a whole pathway.
PATHWAY_OPTIONAL: dict[str, tuple[str, ...]] = {
    "M00": ("M01",),
    "D01": ("D10", "D16", "D17"),
    "D02": ("MEL01", "AT01"),
    "D04": ("SL01",),
    "D18": ("SR08",),
    "B01": ("B08", "B13", "B16"),
    "SUB01": ("SUB04",),
    "MED01": ("MED03",),
    "FH01": ("FH02",),
}

POSITIVE = {"yes", "true", "y", "positive", "maybe", "unsure", "not sure", "sometimes", "possibly"}
NEGATIVE = {"no", "false", "n", "negative", "unknown", "never", "none", "not at all"}


def is_positive(value: object) -> bool:
    """A gate opens on yes, and also on maybe/unsure — uncertainty is not a no."""
    if value is True:
        return True
    if value is None or value is False:
        return False
    s = str(value).strip().lower()
    if not s or s in NEGATIVE:
        return False
    if re.search(r"\b(no|never|none|false|negative)\b", s) or "not at all" in s:
        return False
    return True


def _answer_value(answers: dict, qid: str) -> object:
    answer = answers.get(qid)
    return answer.get("value") if isinstance(answer, dict) else answer


def _answer_blob(answers: dict, qid: str) -> str:
    answer = answers.get(qid)
    if isinstance(answer, dict):
        return f"{answer.get('value') or ''} {answer.get('raw') or ''}".strip().lower()
    return str(answer or "").strip().lower()


def pathway_is_open(gate: str, answers: dict) -> bool:
    """Interpret a gate using its clinical options instead of generic truthiness.

    This prevents values such as ``lower than usual`` energy or ``sleep
    unchanged`` from accidentally opening an activation/sleep pathway merely
    because they are non-empty strings.
    """
    value = _answer_value(answers, gate)
    if value in (None, "", "unknown"):
        return False
    blob = _answer_blob(answers, gate)
    if gate == "M00":
        return not any(x in blob for x in ("mostly okay", "normal", "no change"))
    if gate == "D03":
        return any(x in blob for x in ("unusually high", "high energy", "more energy", "energised", "energized", "wired"))
    if gate == "D04":
        return not any(x in blob for x in ("sleep unchanged", "no change", "normal sleep"))
    if gate == "D09":
        return any(x in blob for x in ("full of energy", "not tired", "don't need", "do not need", "less need", "still energetic", "rested"))
    return is_positive(value)


def opened_pathway_gates(answers: dict) -> list[str]:
    """Gate IDs whose recorded value actually opens their pathway."""
    return [gate for gate in GATES if pathway_is_open(gate, answers)]


def opened_pathways(answers: dict) -> list[str]:
    """Every item id pulled in by a gate the patient actually answered positively."""
    out: list[str] = []
    for gate in opened_pathway_gates(answers):
        out.extend(GATES[gate])
    return out


def askable_opened(answers: dict) -> list[str]:
    """Opened pathway items the patient can actually be asked."""
    seen: set[str] = set()
    out: list[str] = []
    for qid in opened_pathways(answers):
        if qid in NOT_ASKED or qid in seen:
            continue
        seen.add(qid)
        out.append(qid)
    return out


def _important_for_gate(gate: str, answers: dict) -> tuple[str, ...]:
    """Return the sufficient-resolution subset for one opened pathway."""
    if gate == "D04":
        sleep = _answer_blob(answers, "D04")
        branch: list[str] = []
        if any(x in sleep for x in ("fall asleep", "sleep onset")):
            branch.append("D05")
        if any(x in sleep for x in ("waking repeatedly", "wake repeatedly", "during the night")):
            branch.append("D06")
        if any(x in sleep for x in ("too early", "early morning")):
            branch.append("D07")
        if any(x in sleep for x in ("much longer", "sleeping more", "extra sleep", "naps")):
            branch.append("D08")
        if any(x in sleep for x in ("less", "only", "three hour", "3 hour", "hardly sleep", "not sleeping")) or not branch:
            branch.append("D09")
        return tuple(branch)

    if gate == "D18":
        # Establish passive vs active thoughts, current intent and immediate
        # protection first. Method/access/preparation are conditional.
        ids: list[str] = ["SR01", "SR02", "SR12", "SR13"]
        if pathway_is_open("SR02", answers):
            ids[2:2] = ["SR03", "SR04", "SR07", "SR09", "SR10", "SR11"]
        if pathway_is_open("SR03", answers):
            insert_at = ids.index("SR04") + 1 if "SR04" in ids else 2
            ids[insert_at:insert_at] = ["SR05", "SR06"]
        return tuple(ids)

    if gate in ("B17", "VR01"):
        ids = ["VR01"] if gate == "B17" else []
        if pathway_is_open("VR01", answers):
            ids += ["VR02", "VR04", "VR09", "VR10"]
            if pathway_is_open("VR02", answers):
                ids += ["VR03", "VR05"]
        return tuple(ids)

    return PATHWAY_IMPORTANT.get(gate, ())


def important_opened(answers: dict) -> list[str]:
    """Important unresolved-capable items across active pathways, in bank order."""
    seen: set[str] = set()
    out: list[str] = []
    for gate in opened_pathway_gates(answers):
        allowed = set(GATES.get(gate, ()))
        for qid in _important_for_gate(gate, answers):
            if qid not in allowed or qid in NOT_ASKED or qid in seen:
                continue
            seen.add(qid)
            out.append(qid)
    return out


def optional_opened(answers: dict) -> list[str]:
    """Non-blocking questions from active pathways; the router samples, not scans."""
    important = set(important_opened(answers))
    askable = set(askable_opened(answers))
    seen: set[str] = set()
    out: list[str] = []
    for gate in opened_pathway_gates(answers):
        for qid in PATHWAY_OPTIONAL.get(gate, ()):
            if qid in askable and qid not in important and qid not in seen:
                seen.add(qid)
                out.append(qid)
    return out


def required_now(answers: dict) -> list[str]:
    """Core spine plus the important subset of pathways opened by known answers."""
    out = list(CORE_REQUIRED)
    out.extend(qid for qid in important_opened(answers) if qid not in out)
    return out


def _empty(answers: dict, qid: str) -> bool:
    a = answers.get(qid)
    return not a or a.get("value") in (None, "", "unknown")


def safety_gate_open(answers: dict, safety_flags: list | None = None) -> bool:
    """Whether routine safety or an escalated safety requirement remains open."""
    if _empty(answers, "D18"):
        return True
    for qid in safety_required_now(answers, safety_flags):
        if _empty(answers, qid):
            return True
    return False


def safety_required_now(answers: dict, safety_flags: list | None = None) -> list[str]:
    """Dynamic safety requirements; avoids blindly asking the full risk batteries."""
    out: list[str] = []
    flags = {str(flag).lower() for flag in (safety_flags or [])}
    flag_entry = {
        "suicidality": ("D18", "SR01"),
        "violence": ("VR01",),
        "psychosis": ("P01",),
    }
    for flag, ids in flag_entry.items():
        if flag not in flags:
            continue
        # One unresolved entry item is enough to enter the corresponding
        # safety pathway; subsequent requirements expand from its answer.
        qid = next((candidate for candidate in ids if _empty(answers, candidate)), None)
        if qid and qid not in out:
            out.append(qid)
    safety_pathways = {"D18", "B17", "VR01", "B22", "P01", "SR10"}
    for gate in opened_pathway_gates(answers):
        for qid in _important_for_gate(gate, answers):
            q = BY_ID.get(qid)
            if q and (q.safety or gate in safety_pathways) and qid not in out:
                out.append(qid)
    return out


def scale_items(scale: str) -> list[str]:
    src = QIDS_DOMAINS if scale.upper() == "QIDS" else YMRS_DOMAINS
    out: list[str] = []
    for ids in (src or {}).values():
        out.extend(i for i in ids if i in BY_ID)
    return out
