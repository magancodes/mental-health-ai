"""Question router.

The full item bank lives in `inventory.py`, extracted from the Karma AI Mood
Complete Question Inventory. This module is the router on top of it: which item
to reach for next, which pathways a gate opens, and what counts as "enough" for
a pre-consult that is allowed to finish incomplete.

Design notes:
- A pre-consult is NOT the whole inventory. `CORE_REQUIRED` is a short spine.
  Everything else is pulled in only when a gate actually opens, so a patient with
  no activation history never gets dragged through the 22-item bipolar pathway.
- Three inventory IDs (MEL04, AT02, AT03) plus P04 are reuse/clinician rules
  rather than questions. They stay addressable by ID but are never asked aloud.
"""

from __future__ import annotations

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
    return any(p in s for p in POSITIVE) or s not in NEGATIVE


def opened_pathways(answers: dict) -> list[str]:
    """Every item id pulled in by a gate the patient actually answered positively."""
    out: list[str] = []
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


def required_now(answers: dict) -> list[str]:
    """Short spoken spine only. Extra inventory can still be extracted if they say it."""
    return [qid for qid in CORE_REQUIRED]


def _empty(answers: dict, qid: str) -> bool:
    a = answers.get(qid)
    return not a or a.get("value") in (None, "", "unknown")


def safety_gate_open(answers: dict, safety_flags: list | None = None) -> bool:
    """One safety check. Do not drag a 13-item risk battery into the call."""
    return _empty(answers, "D18")


def scale_items(scale: str) -> list[str]:
    src = QIDS_DOMAINS if scale.upper() == "QIDS" else YMRS_DOMAINS
    out: list[str] = []
    for ids in (src or {}).values():
        out.extend(i for i in ids if i in BY_ID)
    return out
