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

# Mandatory mood gates. Depth comes from PATHWAYS once a gate is positive.
CORE_REQUIRED: list[str] = [
    qid
    for qid in ("OPEN", "M03", "D01", "B01", "F07", "D18")
    if qid in BY_ID
]

# Deterministic ask order. Opened-gate items not listed here still get asked
# after this list, in inventory order.
ASK_PRIORITY: list[str] = [
    "OPEN", "M01", "M02", "M03",
    "D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08", "D09",
    "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D19", "D20",
    "MEL01", "MEL02", "AT01",
    "B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B09",
    "B10", "B11", "B12", "B13", "B14", "B15", "B16", "B17", "B18",
    "B19", "B20", "B21", "B22",
    "MX01", "F07",
    "D18",
    "SR01", "SR02", "SR03", "SR04", "SR05", "SR06", "SR07", "SR08",
    "SR09", "SR10", "SR11", "SR12", "SR13",
    "VR01", "VR02", "VR03", "VR04", "VR05", "VR06", "VR07", "VR08", "VR09", "VR10",
    "P01", "P02", "P03",
    "SUB01", "SUB02", "SUB03", "SUB04",
    "MED01", "MED02", "MED03", "MED04",
    "FH01", "FH02", "FH03", "FH04", "FH05", "FH06", "FH07", "FH08", "FH09",
]

# Patient-facing wording for safety items — never graphic. Doctor still sees bank text.
SOFT_ASK: dict[str, str] = {
    "D18": "When it gets really heavy, do you feel unsafe with yourself?",
    "SR01": "On the bad days, do you feel unsafe with yourself?",
    "SR02": "Have those heavy thoughts been more than a passing feeling?",
    "SR03": "Have you thought through how you would act on that?",
    "SR04": "Do you feel pulled to act on it, or is it more a thought?",
    "SR05": "Would you have a way to hurt yourself if it got that bad?",
    "SR06": "Have you taken any steps toward it?",
    "SR07": "Has anything like this happened recently?",
    "SR08": "Has anything like this happened before in your life?",
    "SR09": "When it hits, does it come on suddenly?",
    "SR10": "Have you been hearing things telling you to harm yourself?",
    "SR11": "Does drinking or using make this worse?",
    "SR12": "Is there someone looking out for you on the bad days?",
    "SR13": "Can you keep yourself safe until you see your clinician?",
}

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
    if not s:
        return False
    if s in NEGATIVE or s.startswith("no ") or s.startswith("no,") or s.startswith("never"):
        return False
    if any(p in s for p in POSITIVE):
        return True
    # A filled narrative that is not a denial still opens the pathway.
    return True


def _empty(answers: dict, qid: str) -> bool:
    a = answers.get(qid)
    return not a or a.get("value") in (None, "", "unknown")


def _answer_blob(answers: dict, qid: str) -> str:
    """Lowercased value+raw+evidence text for pathway branch heuristics."""
    a = answers.get(qid)
    if not isinstance(a, dict):
        return str(a or "").strip().lower()
    parts = [a.get("value"), a.get("raw"), a.get("evidence")]
    return " ".join(str(p) for p in parts if p not in (None, "")).strip().lower()


def pathway_is_open(gate: str, answers: dict) -> bool:
    """True when a gate (or OPEN→M00) has a positive / filled answer."""
    if gate == "M00":
        if not _empty(answers, "OPEN"):
            return True
        a = answers.get("M00")
        return bool(a) and is_positive(a.get("value"))
    a = answers.get(gate)
    return bool(a) and is_positive(a.get("value"))


def opened_pathway_gates(answers: dict) -> list[str]:
    """Gate IDs whose pathways are currently open (for routing / packets)."""
    out: list[str] = []
    if pathway_is_open("M00", answers) and "M00" in GATES:
        out.append("M00")
    for gate in GATES:
        if gate == "M00":
            continue
        if pathway_is_open(gate, answers) and gate not in out:
            out.append(gate)
    return out


def opened_pathways(answers: dict) -> list[str]:
    """Items pulled in by a positive gate. A filled OPEN counts as the M00 entry."""
    out: list[str] = []
    if not _empty(answers, "OPEN"):
        out.extend(GATES.get("M00") or [])
    for gate, ids in GATES.items():
        a = answers.get(gate)
        if not a:
            continue
        if is_positive(a.get("value")):
            out.extend(ids)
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
    """Spine plus every askable item on a gate that actually opened."""
    seen: set[str] = set()
    out: list[str] = []
    for qid in CORE_REQUIRED + askable_opened(answers):
        if qid in seen or qid not in BY_ID or qid in NOT_ASKED:
            continue
        seen.add(qid)
        out.append(qid)
    return out


def safety_gate_open(answers: dict, safety_flags: list | None = None) -> bool:
    """D18 unanswered, or D18 positive with unanswered SR items."""
    flags = {str(s).lower() for s in (safety_flags or [])}
    if "suicidality" in flags and _empty(answers, "D18"):
        return True
    if _empty(answers, "D18"):
        return True
    if is_positive((answers.get("D18") or {}).get("value")):
        for qid in GATES.get("D18") or []:
            if qid not in NOT_ASKED and _empty(answers, qid):
                return True
    return False


def safety_required_now(answers: dict, safety_flags: list | None = None) -> list[str]:
    """Safety ladder IDs that must resolve before routine routing continues."""
    flags = {str(s).lower() for s in (safety_flags or [])}
    out: list[str] = []
    if _empty(answers, "D18") or "suicidality" in flags:
        if "D18" in BY_ID and "D18" not in NOT_ASKED:
            out.append("D18")
    d18_positive = (not _empty(answers, "D18")) and is_positive(
        (answers.get("D18") or {}).get("value")
    )
    if d18_positive or ("suicidality" in flags and not _empty(answers, "D18")):
        for qid in _important_for_gate("D18", answers):
            if qid in BY_ID and qid not in NOT_ASKED and qid not in out:
                out.append(qid)
    # Violence flag opens the VR entry even when D18 was already cleared.
    if "violence" in flags:
        for qid in ("VR01", "B17"):
            if qid in BY_ID and qid not in NOT_ASKED and qid not in out and _empty(answers, qid):
                out.append(qid)
                break
        if pathway_is_open("VR01", answers) or pathway_is_open("B17", answers):
            for qid in _important_for_gate("VR01", answers) or _important_for_gate(
                "B17", answers
            ):
                if qid in BY_ID and qid not in NOT_ASKED and qid not in out:
                    out.append(qid)
    return out


def bank_text(qid: str) -> str:
    q = BY_ID.get(qid)
    return q.text if q else qid


def spoken_text(qid: str) -> str:
    """What the patient hears. Safety items stay non-graphic."""
    return SOFT_ASK.get(qid) or bank_text(qid)


_CHIP_LABEL = {
    "yes": "Yes",
    "no": "No",
    "not sure": "Not sure",
    "maybe": "Maybe",
    "unsure": "Unsure",
}

# Spoken tappable replies. Bank options stay the source of truth when present.
_REPLY_CHIPS: dict[str, tuple[str, ...]] = {
    "OPEN": (
        "I've been feeling low",
        "I can't sleep well",
        "I'm restless and wired",
        "I'm distant from people",
        "I don't enjoy things",
    ),
    "M00": (
        "I've been feeling low",
        "I can't sleep well",
        "I'm restless and wired",
        "I'm distant from people",
        "I don't enjoy things",
    ),
    "D01": ("Yes, I've been low", "No, not really", "It comes and goes", "Not sure"),
    "D02": ("Yes, I lost interest", "No, I still enjoy things", "It comes and goes", "Not sure"),
    "D18": ("Yes, sometimes", "No, I feel safe", "I'm not sure", "I'd rather not say"),
    "B01": ("Yes", "Maybe", "No", "Not sure"),
}


def reply_chips(qid: str | None) -> list[str]:
    """Pills the patient can tap instead of typing. Never invented IDs."""
    if not qid:
        return []
    if qid in _REPLY_CHIPS:
        return list(_REPLY_CHIPS[qid])
    q = BY_ID.get(qid)
    opts = list((q.options if q else ()) or ())
    if not opts:
        return ["Yes", "No", "Not sure"]
    out: list[str] = []
    for raw in opts:
        label = _CHIP_LABEL.get(str(raw).strip().lower(), str(raw).strip())
        if label and label[0].islower():
            label = label[0].upper() + label[1:]
        if label and label not in out:
            out.append(label)
    return out[:6]


def next_question(answers: dict, safety_flags: list | None = None) -> str | None:
    """Exactly one bank ID. Never invented. None means the required set is done."""
    flags = {str(s).lower() for s in (safety_flags or [])}
    if "suicidality" in flags and _empty(answers, "D18"):
        return "D18"
    if not _empty(answers, "D18") and is_positive((answers.get("D18") or {}).get("value")):
        for qid in GATES.get("D18") or []:
            if qid not in NOT_ASKED and _empty(answers, qid):
                return qid
    gaps = [qid for qid in required_now(answers) if _empty(answers, qid)]
    if not gaps:
        return None
    rank = {qid: i for i, qid in enumerate(ASK_PRIORITY)}
    gaps.sort(key=lambda q: (rank.get(q, 10_000), q))
    return gaps[0]


def qa_schedule(answers: dict) -> list[str]:
    """Ordered IDs the clinician should see for this patient's condition."""
    need = required_now(answers)
    extra = [qid for qid in answers if qid in BY_ID and qid not in need]
    rank = {qid: i for i, qid in enumerate(ASK_PRIORITY)}
    return sorted(need + extra, key=lambda q: (rank.get(q, 10_000), q))


def scale_items(scale: str) -> list[str]:
    src = QIDS_DOMAINS if scale.upper() == "QIDS" else YMRS_DOMAINS
    out: list[str] = []
    for ids in (src or {}).values():
        out.extend(i for i in ids if i in BY_ID)
    return out
