from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .inventory import INVENTORY


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class QuestionBlock(str, Enum):
    ENTRY = "entry"
    DEPRESSION = "depression"
    BIPOLAR_GATE = "bipolar_gate"
    BIPOLAR = "bipolar"
    RULE_OUT = "rule_out"
    PSYCHOSIS = "psychosis"
    SAFETY = "safety"
    GAD = "gad"
    PANIC = "panic"
    PTSD = "ptsd"
    BPD = "bpd"


class AnswerKind(str, Enum):
    """
    Describes how the patient's free-text response should be normalized.

    The patient NEVER needs to answer using these values directly.
    The LLM normalizer converts natural language into this structure.
    """

    FREE_TEXT = "free_text"

    # PRESENT / ABSENT / UNCERTAIN
    SYMPTOM = "symptom"

    # YES / NO / UNSURE
    TRI_STATE = "tri_state"

    EPISODE_TIMING = "episode_timing"
    CAUSAL_SEQUENCE = "causal_sequence"
    EXPOSURE_RESPONSE = "exposure_response"

    # Integer number of days where possible
    DURATION_DAYS = "duration_days"

    # Functional impairment category
    FUNCTION = "function"


# ---------------------------------------------------------------------------
# Shared normalized values
# ---------------------------------------------------------------------------


SYMPTOM_VALUES = (
    "PRESENT",
    "ABSENT",
    "UNCERTAIN",
)

TRI_STATE_VALUES = (
    "YES",
    "NO",
    "UNSURE",
)

EPISODE_TIMING_VALUES = ("CURRENT", "PAST", "UNSURE")

FUNCTION_VALUES = (
    "NONE_OR_MINIMAL",
    "CLEAR_BUT_MANAGEABLE",
    "MAJOR_DISRUPTION",
    "UNCERTAIN",
)


# ---------------------------------------------------------------------------
# Structured question definition
# ---------------------------------------------------------------------------


class QuestionSpec(BaseModel):
    """
    Immutable definition of one approved Mood MVP question.

    Important:
    - One QuestionSpec corresponds to exactly one question_id.
    - One patient response may resolve only the CURRENT QuestionSpec.
    - Information about future questions must not be credited here.
    - Safety detection is handled separately and may run on every turn.
    """

    model_config = ConfigDict(frozen=True)

    id: str

    # Exact approved patient-facing wording from inventory.py.
    text: str

    block: QuestionBlock
    answer_kind: AnswerKind

    # Clinical feature produced by this question.
    feature: str

    # Optional DSM / inventory criterion metadata.
    criterion: str = ""

    # Bounded values for categorical answers.
    # Empty means the value has another type, e.g. duration integer or text.
    allowed_values: tuple[str, ...] = ()

    # Whether this question controls deterministic routing.
    gate: bool = False

    # Whether this question is part of the always-important safety domain.
    safety_relevant: bool = False

    # Used by the future normalizer/validator.
    clarification_allowed: bool = True

    metadata: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Inventory lookup
# ---------------------------------------------------------------------------


INVENTORY_BY_ID = {item.id: item for item in INVENTORY}


def _inventory_item(qid: str):
    try:
        return INVENTORY_BY_ID[qid]
    except KeyError as exc:
        raise RuntimeError(
            f"Mood MVP question {qid!r} does not exist in inventory.py"
        ) from exc


def _make_spec(
    qid: str,
    *,
    block: QuestionBlock,
    answer_kind: AnswerKind,
    feature: str,
    allowed_values: tuple[str, ...] = (),
    gate: bool = False,
    safety_relevant: bool = False,
    clarification_allowed: bool = True,
    metadata: dict[str, Any] | None = None,
) -> QuestionSpec:
    """
    Build an MVP QuestionSpec while preserving the approved wording and
    criterion from inventory.py.
    """

    item = _inventory_item(qid)

    return QuestionSpec(
        id=qid,
        text=item.text,
        block=block,
        answer_kind=answer_kind,
        feature=feature,
        criterion=getattr(item, "criterion", "") or "",
        allowed_values=allowed_values,
        gate=gate,
        safety_relevant=safety_relevant,
        clarification_allowed=clarification_allowed,
        metadata=metadata or {},
    )


# ---------------------------------------------------------------------------
# Entry / episode framing
# ---------------------------------------------------------------------------


ENTRY_QUESTIONS: dict[str, QuestionSpec] = {
    "M00": _make_spec(
        "M00",
        block=QuestionBlock.ENTRY,
        answer_kind=AnswerKind.FREE_TEXT,
        feature="presenting_mood_concern",
    ),
    "M03": _make_spec(
        "M03",
        block=QuestionBlock.ENTRY,
        answer_kind=AnswerKind.DURATION_DAYS,
        feature="current_mood_duration_days",
        metadata={
            "value_type": "integer_days",
            "minimum": 0,
        },
    ),
}


# ---------------------------------------------------------------------------
# Depression block
# ---------------------------------------------------------------------------


DEPRESSION_QUESTIONS: dict[str, QuestionSpec] = {
    "D21": _make_spec(
        "D21", block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.EPISODE_TIMING,
        allowed_values=EPISODE_TIMING_VALUES, feature="depressive_period_timing",
    ),
    "D01": _make_spec(
        "D01",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="depressed_mood",
        metadata={
            "mde_domain": "depressed_mood",
        },
    ),
    "D02": _make_spec(
        "D02",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="anhedonia",
        metadata={
            "mde_domain": "anhedonia",
        },
    ),
    "D03": _make_spec(
        "D03",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="low_energy",
        metadata={
            "mde_domain": "energy",
        },
    ),
    "D04": _make_spec(
        "D04",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="sleep_change",
        metadata={
            "mde_domain": "sleep",
        },
    ),
    "D10": _make_spec(
        "D10",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="appetite_change",
        metadata={
            # D10 + D11 contribute to ONE MDE domain.
            "mde_domain": "appetite_or_weight",
        },
    ),
    "D11": _make_spec(
        "D11",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="weight_change",
        metadata={
            # D10 + D11 contribute to ONE MDE domain.
            "mde_domain": "appetite_or_weight",
        },
    ),
    "D12": _make_spec(
        "D12",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="concentration_or_indecision",
        metadata={
            "mde_domain": "concentration",
        },
    ),
    "D14": _make_spec(
        "D14",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="worthlessness_or_guilt",
        metadata={
            "mde_domain": "worthlessness_or_guilt",
        },
    ),
    "D16": _make_spec(
        "D16",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="psychomotor_retardation",
        metadata={
            # D16 + D17 contribute to ONE MDE domain.
            "mde_domain": "psychomotor",
        },
    ),
    "D17": _make_spec(
        "D17",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="psychomotor_agitation",
        metadata={
            # D16 + D17 contribute to ONE MDE domain.
            "mde_domain": "psychomotor",
        },
    ),
    "D18": _make_spec(
        "D18",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="death_or_self_harm_thoughts",
        gate=True,
        safety_relevant=True,
        metadata={
            "mde_domain": "death_or_suicidality",
            "opens_safety_block_on": (
                "PRESENT",
                "UNCERTAIN",
            ),
        },
    ),
    "D19": _make_spec(
        "D19",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES,
        feature="depressive_symptoms_same_period",
    ),
    "D20": _make_spec(
        "D20",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES,
        feature="depressive_episode_two_weeks",
    ),
    "F07": _make_spec(
        "F07",
        block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.FUNCTION,
        allowed_values=FUNCTION_VALUES,
        feature="functional_impairment",
    ),
}


# ---------------------------------------------------------------------------
# Suicide-risk mini-assessment (opens after D18 PRESENT / UNCERTAIN)
# ---------------------------------------------------------------------------
#
# Practical MVP ladder from inventory Section Y:
#   always: SR02 → SR03 → SR04 → SR07 → SR08 → SR10 → SR11 → SR12 → SR13
#   gated:  SR05 if plan (SR03 PRESENT); SR06 if plan or intent
# Dropped from full inventory pathway: SR01 (overlaps D18), SR09 (covered by
# intent + disposition for MVP length).


SAFETY_QUESTIONS: dict[str, QuestionSpec] = {
    "SR02": _make_spec(
        "SR02",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="active_suicidal_ideation",
        safety_relevant=True,
    ),
    "SR03": _make_spec(
        "SR03",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="suicidal_plan",
        gate=True,
        safety_relevant=True,
        metadata={
            "opens_safety_followups": ("SR05", "SR06"),
        },
    ),
    "SR04": _make_spec(
        "SR04",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="suicidal_intent",
        gate=True,
        safety_relevant=True,
        metadata={
            "opens_safety_followups": ("SR06",),
        },
    ),
    "SR05": _make_spec(
        "SR05",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="access_to_means",
        safety_relevant=True,
    ),
    "SR06": _make_spec(
        "SR06",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="preparatory_behavior",
        safety_relevant=True,
    ),
    "SR07": _make_spec(
        "SR07",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="recent_attempt_or_self_harm",
        safety_relevant=True,
    ),
    "SR08": _make_spec(
        "SR08",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="lifetime_attempt_history",
        safety_relevant=True,
    ),
    "SR10": _make_spec(
        "SR10",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="command_hallucinations_self_harm",
        gate=True,
        safety_relevant=True,
    ),
    "SR11": _make_spec(
        "SR11",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="substance_acute_risk",
        safety_relevant=True,
    ),
    "SR12": _make_spec(
        "SR12",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="immediate_support_available",
        safety_relevant=True,
    ),
    "SR13": _make_spec(
        "SR13",
        block=QuestionBlock.SAFETY,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="able_to_keep_safe_now",
        safety_relevant=True,
    ),
}


# ---------------------------------------------------------------------------
# Bipolar lifetime gate
# ---------------------------------------------------------------------------


BIPOLAR_GATE_QUESTIONS: dict[str, QuestionSpec] = {
    "B01": _make_spec(
        "B01",
        block=QuestionBlock.BIPOLAR_GATE,
        answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES,
        feature="lifetime_activation_history",
        gate=True,
        metadata={
            "opens_bipolar_block_on": (
                "YES",
                "UNSURE",
            ),
        },
    ),
}


# ---------------------------------------------------------------------------
# Bipolar / activation block
# ---------------------------------------------------------------------------


BIPOLAR_QUESTIONS: dict[str, QuestionSpec] = {
    "B23": _make_spec(
        "B23", block=QuestionBlock.BIPOLAR, answer_kind=AnswerKind.EPISODE_TIMING,
        allowed_values=EPISODE_TIMING_VALUES, feature="activation_period_timing",
    ),
    "B25": _make_spec(
        "B25", block=QuestionBlock.BIPOLAR, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="other_activation_periods",
    ),
    "B02": _make_spec(
        "B02",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="decreased_need_for_sleep",
        metadata={
            "activation_domain": "decreased_need_for_sleep",
        },
    ),
    "B03": _make_spec(
        "B03",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.DURATION_DAYS,
        feature="activation_duration_days",
        metadata={
            "value_type": "integer_days",
            "minimum": 0,
        },
    ),
    "B04": _make_spec(
        "B04",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES,
        feature="activation_baseline_change",
    ),
    "B05": _make_spec(
        "B05",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="elevated_or_expansive_mood",
    ),
    "B06": _make_spec(
        "B06",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="grandiosity",
        metadata={
            "activation_domain": "grandiosity",
        },
    ),
    "B07": _make_spec(
        "B07",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="increased_energy_or_activity",
    ),
    "B08": _make_spec(
        "B08",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="pressured_or_increased_speech",
        metadata={
            "activation_domain": "speech",
        },
    ),
    "B09": _make_spec(
        "B09",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="racing_thoughts_or_flight_of_ideas",
        metadata={
            "activation_domain": "racing_thoughts",
        },
    ),
    "B11": _make_spec(
        "B11",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="distractibility",
        metadata={
            "activation_domain": "distractibility",
        },
    ),
    "B12": _make_spec(
        "B12",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="increased_goal_directed_activity",
        metadata={
            "activation_domain": "goal_directed_activity",
        },
    ),
    "B13": _make_spec(
        "B13",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="risky_or_high_consequence_activity",
        metadata={
            "activation_domain": "risky_behavior",
        },
    ),
    "B16": _make_spec(
        "B16",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="irritable_mood",
    ),
    "B20": _make_spec(
        "B20",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="activation_marked_impairment",
    ),
    "B21": _make_spec(
        "B21",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="activation_hospitalization",
    ),
    "B22": _make_spec(
        "B22",
        block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES,
        feature="activation_psychosis",
        safety_relevant=True,
    ),
}


# ---------------------------------------------------------------------------
# Rule-out questions
# ---------------------------------------------------------------------------


RULE_OUT_QUESTIONS: dict[str, QuestionSpec] = {
    "SUB01": _make_spec(
        "SUB01",
        block=QuestionBlock.RULE_OUT,
        answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES,
        feature="possible_substance_contribution",
        gate=True,
    ),
    "MED01": _make_spec(
        "MED01",
        block=QuestionBlock.RULE_OUT,
        answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES,
        feature="possible_medication_contribution",
        gate=True,
    ),
    "MEDC01": _make_spec(
        "MEDC01",
        block=QuestionBlock.RULE_OUT,
        answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES,
        feature="possible_medical_condition_contribution",
        gate=True,
    ),
}

# Follow-ups describe association and independence, never a patient-assigned cause.
for _qid, _feature, _kind, _values in (
    ("SUB05", "substance_exposure_details", AnswerKind.FREE_TEXT, ()),
    ("SUB02", "substance_onset_sequence", AnswerKind.CAUSAL_SEQUENCE, ("BEFORE", "AFTER", "UNSURE")),
    ("SUB03", "substance_independent_episodes", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
    ("SUB04", "substance_cessation_response", AnswerKind.EXPOSURE_RESPONSE,
     ("RESOLVED", "IMPROVED", "UNCHANGED", "WORSE", "NOT_STOPPED", "UNSURE")),
    ("MED05", "medication_exposure_details", AnswerKind.FREE_TEXT, ()),
    ("MED02", "medication_onset_after_change", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
    ("MED03", "medication_cessation_response", AnswerKind.EXPOSURE_RESPONSE,
     ("RESOLVED", "IMPROVED", "UNCHANGED", "WORSE", "NOT_STOPPED", "UNSURE")),
    ("MED04", "medication_independent_episodes", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
    ("MEDC06", "medical_condition_details", AnswerKind.FREE_TEXT, ()),
    ("MEDC02", "medical_condition_history", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
    ("MEDC03", "neurological_symptoms", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
    ("MEDC04", "medical_treatment_changed_mood", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
    ("MEDC05", "first_mood_episode", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
):
    RULE_OUT_QUESTIONS[_qid] = _make_spec(
        _qid, block=QuestionBlock.RULE_OUT, answer_kind=_kind,
        allowed_values=_values, feature=_feature,
    )


# ---------------------------------------------------------------------------
# Complete question registry
# ---------------------------------------------------------------------------


PSYCHOSIS_QUESTIONS: dict[str, QuestionSpec] = {
    "P01": _make_spec(
        "P01", block=QuestionBlock.PSYCHOSIS, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="lifetime_psychotic_experiences", gate=True,
    ),
    "P02": _make_spec(
        "P02", block=QuestionBlock.PSYCHOSIS, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="psychosis_during_mood_changes",
    ),
    "P03": _make_spec(
        "P03", block=QuestionBlock.PSYCHOSIS, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="psychosis_outside_mood_episodes", gate=True,
    ),
    "P05": _make_spec(
        "P05", block=QuestionBlock.PSYCHOSIS, answer_kind=AnswerKind.DURATION_DAYS,
        feature="psychosis_outside_mood_duration_days",
        metadata={"value_type": "integer_days", "minimum": 0},
    ),
}

# Comorbidity modules (after psychosis, before substance/medical rule-outs).
# G* IDs avoid collision with anxious-distress A01–A04 in inventory.

GAD_QUESTIONS: dict[str, QuestionSpec] = {
    "G01": _make_spec(
        "G01", block=QuestionBlock.GAD, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="excessive_worry_multiple_domains", gate=True,
    ),
    "G02": _make_spec(
        "G02", block=QuestionBlock.GAD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="worry_difficult_to_control",
    ),
    "G03": _make_spec(
        "G03", block=QuestionBlock.GAD, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="worry_duration_six_months",
    ),
    "G04": _make_spec(
        "G04", block=QuestionBlock.GAD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="gad_restlessness",
    ),
    "G05": _make_spec(
        "G05", block=QuestionBlock.GAD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="gad_fatigability",
    ),
    "G06": _make_spec(
        "G06", block=QuestionBlock.GAD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="gad_concentration",
    ),
    "G07": _make_spec(
        "G07", block=QuestionBlock.GAD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="gad_irritability",
    ),
    "G08": _make_spec(
        "G08", block=QuestionBlock.GAD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="gad_muscle_tension",
    ),
    "G09": _make_spec(
        "G09", block=QuestionBlock.GAD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="gad_sleep_disturbance",
    ),
    "G10": _make_spec(
        "G10", block=QuestionBlock.GAD, answer_kind=AnswerKind.FUNCTION,
        allowed_values=FUNCTION_VALUES, feature="gad_impairment",
    ),
}

PANIC_QUESTIONS: dict[str, QuestionSpec] = {
    "K01": _make_spec(
        "K01", block=QuestionBlock.PANIC, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="recurrent_unexpected_panic", gate=True,
    ),
    "K02": _make_spec(
        "K02", block=QuestionBlock.PANIC, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="panic_autonomic",
    ),
    "K03": _make_spec(
        "K03", block=QuestionBlock.PANIC, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="panic_cardiorespiratory",
    ),
    "K04": _make_spec(
        "K04", block=QuestionBlock.PANIC, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="panic_dizziness_derealization",
    ),
    "K05": _make_spec(
        "K05", block=QuestionBlock.PANIC, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="panic_fear_dying_or_losing_control",
    ),
    "K06": _make_spec(
        "K06", block=QuestionBlock.PANIC, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="panic_peak_minutes",
    ),
    "K07": _make_spec(
        "K07", block=QuestionBlock.PANIC, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="panic_month_concern_or_change",
    ),
    "K08": _make_spec(
        "K08", block=QuestionBlock.PANIC, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="agoraphobic_avoidance",
    ),
}

PTSD_QUESTIONS: dict[str, QuestionSpec] = {
    "T01": _make_spec(
        "T01", block=QuestionBlock.PTSD, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="qualifying_traumatic_event", gate=True,
    ),
    "T02": _make_spec(
        "T02", block=QuestionBlock.PTSD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="ptsd_reexperiencing",
    ),
    "T03": _make_spec(
        "T03", block=QuestionBlock.PTSD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="ptsd_avoidance",
    ),
    "T04": _make_spec(
        "T04", block=QuestionBlock.PTSD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="ptsd_numbing",
    ),
    "T05": _make_spec(
        "T05", block=QuestionBlock.PTSD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="ptsd_arousal",
    ),
    "T06": _make_spec(
        "T06", block=QuestionBlock.PTSD, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="ptsd_duration_one_month",
    ),
    "T07": _make_spec(
        "T07", block=QuestionBlock.PTSD, answer_kind=AnswerKind.FUNCTION,
        allowed_values=FUNCTION_VALUES, feature="ptsd_impairment",
    ),
}

BPD_QUESTIONS: dict[str, QuestionSpec] = {
    "L10": _make_spec(
        "L10", block=QuestionBlock.BPD, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="bpd_enduring_pattern", gate=True,
    ),
    "L01": _make_spec(
        "L01", block=QuestionBlock.BPD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="bpd_abandonment_fear",
    ),
    "L02": _make_spec(
        "L02", block=QuestionBlock.BPD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="bpd_unstable_relationships",
    ),
    "L03": _make_spec(
        "L03", block=QuestionBlock.BPD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="bpd_identity_disturbance",
    ),
    "L04": _make_spec(
        "L04", block=QuestionBlock.BPD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="bpd_impulsivity",
    ),
    "L05": _make_spec(
        "L05", block=QuestionBlock.BPD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="bpd_self_harm_or_suicidality",
        safety_relevant=True,
    ),
    "L06": _make_spec(
        "L06", block=QuestionBlock.BPD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="bpd_affective_instability",
    ),
    "L07": _make_spec(
        "L07", block=QuestionBlock.BPD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="bpd_chronic_emptiness",
    ),
    "L08": _make_spec(
        "L08", block=QuestionBlock.BPD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="bpd_intense_anger",
    ),
    "L09": _make_spec(
        "L09", block=QuestionBlock.BPD, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="bpd_stress_paranoia_or_dissociation",
    ),
    "L11": _make_spec(
        "L11", block=QuestionBlock.BPD, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="bpd_pervasiveness",
    ),
    "L12": _make_spec(
        "L12", block=QuestionBlock.BPD, answer_kind=AnswerKind.FUNCTION,
        allowed_values=FUNCTION_VALUES, feature="bpd_impairment",
    ),
}

MVP_QUESTIONS: dict[str, QuestionSpec] = {
    **ENTRY_QUESTIONS,
    **DEPRESSION_QUESTIONS,
    **SAFETY_QUESTIONS,
    **BIPOLAR_GATE_QUESTIONS,
    **BIPOLAR_QUESTIONS,
    **RULE_OUT_QUESTIONS,
    **PSYCHOSIS_QUESTIONS,
    **GAD_QUESTIONS,
    **PANIC_QUESTIONS,
    **PTSD_QUESTIONS,
    **BPD_QUESTIONS,
}

# Historical evidence stays readable, but retired questions cannot be routed or
# stored as new live answers. No replacement clustering question is introduced.
RETIRED_QUESTIONS: dict[str, QuestionSpec] = {
    "B24": _make_spec(
        "B24", block=QuestionBlock.BIPOLAR, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="activation_symptoms_same_period",
        metadata={"retired": True},
    ),
}
KNOWN_QUESTIONS = {**MVP_QUESTIONS, **RETIRED_QUESTIONS}

# Each of these questions binds exactly one finding to the period selected at
# B03. B01 is lifetime screening; B23 is timing; B25 explicitly asks other history.
ACTIVATION_PERIOD_QUESTION_IDS = (
    "B03", "B04", "B05", "B16", "B06", "B02", "B07", "B12", "B08",
    "B09", "B11", "B13", "B20", "B21", "B22",
)


# ---------------------------------------------------------------------------
# Deterministic interview order
# ---------------------------------------------------------------------------


# Patient-facing module order (see notes._PATIENT_MODULES):
# 1 start → 2 mood/thoughts → 3 physical → 4 safety (D18+SR) → 5 daily →
# 6A past (B01 gate) → 6B/7 bipolar detail → 8 health.
DEPRESSION_ORDER: tuple[str, ...] = (
    "M00",
    "M03",
    "D01",
    "D02",
    "D14",
    "D12",
    "D03",
    "D04",
    "D10",
    "D11",
    "D16",
    "D17",
    "D18",
    "D19",
    "D20",
    "D21",
    "F07",
    "B01",
)


BIPOLAR_ORDER: tuple[str, ...] = (
    "B03",
    "B23",
    "B04",
    "B05",
    "B16",
    "B06",
    "B02",
    "B07",
    "B12",
    "B08",
    "B09",
    "B11",
    "B13",
    "B20",
    "B21",
    "B22",
    "B25",
)


# Core safety ladder (always asked once D18 opens the block).
# SR05 / SR06 are appended conditionally in mvp_safety_route().
SAFETY_CORE_ORDER: tuple[str, ...] = (
    "SR02",
    "SR03",
    "SR04",
)

SAFETY_CONDITIONAL: dict[str, tuple[str, ...]] = {
    # plan → means + preparatory
    "SR03": ("SR05", "SR06"),
    # intent → preparatory (if not already added via plan)
    "SR04": ("SR06",),
}

SAFETY_TAIL_ORDER: tuple[str, ...] = (
    "SR07",
    "SR08",
    "SR10",
    "SR11",
    "SR12",
    "SR13",
)

# Every SR id that can appear on a safety route (for registry validation).
SAFETY_ALL_IDS: tuple[str, ...] = (
    *SAFETY_CORE_ORDER,
    "SR05",
    "SR06",
    *SAFETY_TAIL_ORDER,
)


RULE_OUT_ORDER: tuple[str, ...] = (
    "SUB01",
    "MED01",
    "MEDC01",
)


# Positive or uncertain exposure screens open their association follow-ups.
RULE_OUT_FOLLOWUPS: dict[str, tuple[str, ...]] = {
    "SUB01": ("SUB05", "SUB02", "SUB03", "SUB04"),
    "MED01": ("MED05", "MED02", "MED03", "MED04"),
    "MEDC01": ("MEDC06", "MEDC02", "MEDC03", "MEDC04", "MEDC05"),
}


# ---------------------------------------------------------------------------
# Clinical feature groupings
# ---------------------------------------------------------------------------


MDE_DOMAINS: dict[str, tuple[str, ...]] = {
    "depressed_mood": ("D01",),
    "anhedonia": ("D02",),
    "energy": ("D03",),
    "sleep": ("D04",),

    # Each group below counts as ONE domain, even though it has two questions.
    "appetite_or_weight": ("D10", "D11"),

    "concentration": ("D12",),
    "worthlessness_or_guilt": ("D14",),

    # Agitation + retardation together form ONE psychomotor domain.
    "psychomotor": ("D16", "D17"),

    "death_or_suicidality": ("D18",),
}


ACTIVATION_ASSOCIATED_DOMAINS: dict[str, tuple[str, ...]] = {
    "decreased_need_for_sleep": ("B02",),
    "grandiosity": ("B06",),
    "speech": ("B08",),
    "racing_thoughts": ("B09",),
    "distractibility": ("B11",),
    "goal_directed_activity": ("B12",),
    "risky_behavior": ("B13",),
}


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def get_question_spec(qid: str) -> QuestionSpec:
    """
    Return the structured definition for an MVP question.
    """

    try:
        return KNOWN_QUESTIONS[qid]
    except KeyError as exc:
        raise KeyError(f"Unknown Mood MVP question: {qid}") from exc


def get_question_text(qid: str) -> str:
    return get_question_spec(qid).text


# Patient wording overrides. Safety items retain the explicit inventory wording
# so an answer actually addresses the clinical field being normalized.
SOFT_PATIENT_ASK: dict[str, str] = {
    "B03": (
        "For the next questions, think about one particular high-energy or unusually "
        "irritable period—the one that caused the biggest change or most serious problems. "
        "Keep that one period in mind for the following questions, even if it has ended. "
        "How long did that particular period last, or how long has it lasted so far?"
    ),
}


def patient_facing_text(qid: str) -> str:
    """What the patient hears for an MVP question id."""
    return SOFT_PATIENT_ASK.get(qid) or get_question_text(qid)


# ---------------------------------------------------------------------------
# Reply chips: patient-facing label → allowed normalized value for answer_kind
# ---------------------------------------------------------------------------
#
# Single source of truth. Every chip value MUST be in the question's
# allowed_values (DURATION_DAYS: int days or "UNSURE"; FREE_TEXT: free string).

ChipOption = tuple[str, Any]  # (label, normalized)


def _chip_key(label: str) -> str:
    return " ".join(str(label).strip().lower().split())


# Defaults by answer_kind (used when a question has no custom wording).
_KIND_DEFAULT_CHIPS: dict[AnswerKind, tuple[ChipOption, ...]] = {
    AnswerKind.CAUSAL_SEQUENCE: (("Before using it", "BEFORE"), ("After using it", "AFTER"), ("Not sure", "UNSURE")),
    AnswerKind.EXPOSURE_RESPONSE: (
        ("Went away", "RESOLVED"), ("Improved", "IMPROVED"), ("Stayed the same", "UNCHANGED"),
        ("Got worse", "WORSE"), ("It was not reduced or stopped", "NOT_STOPPED"), ("Not sure", "UNSURE"),
    ),
    AnswerKind.EPISODE_TIMING: (
        ("Happening now", "CURRENT"), ("It has ended", "PAST"), ("Not sure", "UNSURE"),
    ),
    AnswerKind.SYMPTOM: (
        ("Yes", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    AnswerKind.TRI_STATE: (
        ("Yes", "YES"),
        ("No", "NO"),
        ("Not sure", "UNSURE"),
    ),
    AnswerKind.FUNCTION: (
        ("Barely getting in the way", "NONE_OR_MINIMAL"),
        ("Noticeable but manageable", "CLEAR_BUT_MANAGEABLE"),
        ("Major disruption", "MAJOR_DISRUPTION"),
        ("Not sure", "UNCERTAIN"),
    ),
    AnswerKind.DURATION_DAYS: (
        ("A few days", 3),
        ("About 2 weeks", 14),
        ("A few months", 90),
        ("Not sure", "UNSURE"),
    ),
    AnswerKind.FREE_TEXT: (
        ("I've been feeling low", "I've been feeling low"),
        ("I can't sleep well", "I can't sleep well"),
        ("I'm restless and wired", "I'm restless and wired"),
        ("I don't enjoy things", "I don't enjoy things"),
    ),
}

# Question-specific chips (clinical wording). Values match answer_kind allowed set.
_QUESTION_CHIPS: dict[str, tuple[ChipOption, ...]] = {
    **{qid: (("Not sure", "Not sure"), ("Discuss with my clinician", "Discuss with my clinician"))
       for qid in ("SUB05", "MED05", "MEDC06")},
    # --- SYMPTOM: depression ---
    "D01": (
        ("Yes, I've been low", "PRESENT"),
        ("No, not really", "ABSENT"),
        ("It comes and goes", "UNCERTAIN"),
        ("Not sure", "UNCERTAIN"),
    ),
    "D02": (
        ("Yes, less enjoyment", "PRESENT"),
        ("No, I still enjoy things", "ABSENT"),
        ("It comes and goes", "UNCERTAIN"),
        ("Not sure", "UNCERTAIN"),
    ),
    "D03": (
        ("Lower than usual", "PRESENT"),
        ("About normal", "ABSENT"),
        ("Unusually high", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "D04": (
        ("Sleeping less", "PRESENT"),
        ("Sleeping more", "PRESENT"),
        ("Sleep is about the same", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "D10": (
        ("Eating much less", "PRESENT"),
        ("Eating much more", "PRESENT"),
        ("Appetite is the same", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "D11": (
        ("Yes, weight changed", "PRESENT"),
        ("No, weight is stable", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "D12": (
        ("Yes, hard to focus", "PRESENT"),
        ("No, focus is fine", "ABSENT"),
        ("It comes and goes", "UNCERTAIN"),
        ("Not sure", "UNCERTAIN"),
    ),
    "D14": (
        ("Yes, more than usual", "PRESENT"),
        ("No, not really", "ABSENT"),
        ("It comes and goes", "UNCERTAIN"),
        ("Not sure", "UNCERTAIN"),
    ),
    "D16": (
        ("Yes, slowed down", "PRESENT"),
        ("No", "ABSENT"),
        ("It comes and goes", "UNCERTAIN"),
        ("Not sure", "UNCERTAIN"),
    ),
    "D17": (
        ("Yes, restless inside", "PRESENT"),
        ("No", "ABSENT"),
        ("It comes and goes", "UNCERTAIN"),
        ("Not sure", "UNCERTAIN"),
    ),
    "D18": (
        ("Yes, sometimes", "PRESENT"),
        ("No, none of those thoughts", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    # --- SYMPTOM: bipolar / activation ---
    "B02": (
        ("Yes, slept less but felt fine", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B05": (
        ("Yes, unusually high", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B06": (
        ("Yes, much more confident", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B07": (
        ("Yes, much more active", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B08": (
        ("Yes, talking more/faster", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B09": (
        ("Yes, thoughts racing", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B11": (
        ("Yes, easily distracted", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B12": (
        ("Yes, many more plans", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B13": (
        ("Yes, riskier than usual", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B16": (
        ("Yes, more irritable", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B20": (
        ("Yes, serious problems", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B21": (
        ("Yes", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "B22": (
        ("Yes", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    # --- SYMPTOM: safety ---
    "SR02": (
        ("Yes", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "SR03": (("Yes", "PRESENT"), ("No", "ABSENT"), ("Not sure", "UNCERTAIN")),
    "SR04": (
        ("Pulled to act", "PRESENT"),
        ("Thoughts only", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "SR05": (("Yes", "PRESENT"), ("No", "ABSENT"), ("Not sure", "UNCERTAIN")),
    "SR06": (("Yes", "PRESENT"), ("No", "ABSENT"), ("Not sure", "UNCERTAIN")),
    "SR07": (
        ("Yes, recently", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "SR08": (
        ("Yes, in the past", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "SR10": (("Yes", "PRESENT"), ("No", "ABSENT"), ("Not sure", "UNCERTAIN")),
    "SR11": (
        ("Yes, today", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "SR12": (
        ("Yes, someone is there", "PRESENT"),
        ("No, not really", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    "SR13": (
        ("Yes, I can stay safe", "PRESENT"),
        ("No", "ABSENT"),
        ("Not sure", "UNCERTAIN"),
    ),
    # --- TRI_STATE ---
    "D19": (
        ("Yes, same period", "YES"),
        ("No, different times", "NO"),
        ("Not sure", "UNSURE"),
    ),
    "D20": (
        ("Yes, about two weeks", "YES"),
        ("No, shorter", "NO"),
        ("Not sure", "UNSURE"),
    ),
    "B01": (("Yes", "YES"), ("No", "NO"), ("Not sure", "UNSURE")),
    "B04": (("Yes", "YES"), ("No", "NO"), ("Not sure", "UNSURE")),
    "SUB01": (("Yes", "YES"), ("No", "NO"), ("Not sure", "UNSURE")),
    "MED01": (("Yes", "YES"), ("No", "NO"), ("Not sure", "UNSURE")),
    "MEDC01": (("Yes", "YES"), ("No", "NO"), ("Not sure", "UNSURE")),
    # --- FUNCTION / DURATION use kind defaults (F07, M03, B03) ---
}


def chip_options_for(qid: str | None) -> tuple[ChipOption, ...]:
    """Chip (label, normalized) pairs for a question, aligned to answer_kind."""
    if not qid or qid not in MVP_QUESTIONS:
        return ()
    if qid in _QUESTION_CHIPS:
        return _QUESTION_CHIPS[qid]
    kind = MVP_QUESTIONS[qid].answer_kind
    return _KIND_DEFAULT_CHIPS.get(kind, ())


def mvp_reply_chips(qid: str | None) -> list[str]:
    """Patient-facing tappable labels for the current question."""
    return [label for label, _value in chip_options_for(qid)]


def chip_normalized_value(qid: str | None, reply: str) -> Any | None:
    """
    Exact chip tap → deterministic normalized value (skip LLM).
    Case / spacing insensitive. Value is always an allowed value for the kind.
    """
    if not qid or not reply:
        return None
    key = _chip_key(reply)
    if not key:
        return None
    for label, value in chip_options_for(qid):
        if _chip_key(label) == key:
            return value
    return None


def assert_chip_maps_valid() -> None:
    """Raise AssertionError if any chip value is outside the question's allowed set."""
    for qid, spec in MVP_QUESTIONS.items():
        options = chip_options_for(qid)
        if not options:
            continue
        kind = spec.answer_kind
        allowed = set(spec.allowed_values or ())
        for label, value in options:
            if kind == AnswerKind.DURATION_DAYS:
                if value == "UNSURE":
                    continue
                if isinstance(value, int) and value >= 0:
                    continue
                raise AssertionError(f"{qid} chip {label!r} → invalid duration {value!r}")
            if kind == AnswerKind.FREE_TEXT:
                if not isinstance(value, str) or not value.strip():
                    raise AssertionError(f"{qid} chip {label!r} → empty free_text")
                continue
            if allowed and value not in allowed:
                raise AssertionError(
                    f"{qid} chip {label!r} → {value!r} not in allowed {sorted(allowed)}"
                )


# Validate at import so chip/allowed drift fails fast in tests and boot.
assert_chip_maps_valid()


def allowed_values_for(qid: str) -> tuple[str, ...]:
    return get_question_spec(qid).allowed_values


def is_categorical(qid: str) -> bool:
    return bool(get_question_spec(qid).allowed_values)


def is_safety_relevant(qid: str) -> bool:
    return get_question_spec(qid).safety_relevant


def opens_bipolar_block(normalized_b01_value: str | None) -> bool:
    """
    B01 is the deterministic lifetime activation gate.

    YES or UNSURE opens the Bipolar block.
    NO skips it.

    If the normalizer later distinguishes MAYBE separately, normalize MAYBE
    to UNSURE before calling this function, or add MAYBE to TRI_STATE_VALUES.
    """

    return normalized_b01_value in {"YES", "UNSURE"}


def opens_safety_block(normalized_d18_value: str | None) -> bool:
    """
    D18 is the suicide-risk gate.

    PRESENT or UNCERTAIN opens the SR mini-assessment.
    ABSENT skips it.
    """

    return normalized_d18_value in {"PRESENT", "UNCERTAIN"}


def _answer_value(answers: dict[str, Any], qid: str) -> Any:
    payload = answers.get(qid)
    if isinstance(payload, dict):
        return payload.get("value")
    return None


def _symptom_present(answers: dict[str, Any], qid: str) -> bool:
    raw = _answer_value(answers, qid)
    if raw is None:
        return False
    return str(raw).strip().upper() == "PRESENT"


def mvp_safety_route(
    answers: dict[str, Any],
    *,
    force: bool = False,
) -> tuple[str, ...]:
    """
    Suicide-risk ladder once D18 has opened the safety block.

    SR05 (means) only if plan endorsed.
    SR06 (preparatory) if plan or intent endorsed.

    force=True: open the ladder even if D18 is unanswered (AI interrupt path).
    """

    if not force:
        d18 = _answer_value(answers, "D18")
        d18_value = str(d18).strip().upper() if d18 is not None else None
        if not opens_safety_block(d18_value):
            return ()

    route: list[str] = list(SAFETY_CORE_ORDER)
    if _symptom_present(answers, "SR03"):
        route.append("SR05")
    if _symptom_present(answers, "SR03") or _symptom_present(answers, "SR04"):
        route.append("SR06")
    route.extend(SAFETY_TAIL_ORDER)
    return tuple(route)


# ---------------------------------------------------------------------------
# Deterministic one-question-at-a-time routing
# ---------------------------------------------------------------------------


_EMPTY_ANSWER_VALUES = (None, "", "unknown")


def is_answered(answers: dict[str, Any], qid: str) -> bool:
    """
    True once this question has a stored normalized value.

    UNCERTAIN / UNSURE / 0 still count as answered — the turn was spent on it.
    Empty free-text or null duration do not, so the same question is re-asked.
    """

    a = answers.get(qid)
    if not a or not isinstance(a, dict):
        return False
    return a.get("value") not in _EMPTY_ANSWER_VALUES


def mvp_route(
    answers: dict[str, Any],
    *,
    safety_only: bool = False,
) -> tuple[str, ...]:
    """
    Fixed interview sequence for the current answer set.

    Depression block with safety ladder spliced in immediately after D18 when
    the safety gate opens, then bipolar only if B01 opens it, then rule-outs.

    safety_only=True (AI interrupt): ask only the SR ladder, then end.
    """

    if safety_only:
        return mvp_safety_route(answers, force=True)

    route: list[str] = []
    for qid in DEPRESSION_ORDER:
        if qid == "D21" and not any(
            _answer_value(answers, item) == "PRESENT"
            for qids in MDE_DOMAINS.values() for item in qids if item != "D18"
        ):
            continue
        route.append(qid)
        if qid == "D18":
            route.extend(mvp_safety_route(answers))

    b01 = _answer_value(answers, "B01")
    b01_value = str(b01).strip().upper() if b01 is not None else None
    if opens_bipolar_block(b01_value):
        route.extend(BIPOLAR_ORDER)
    route.extend(psychosis_route(answers))
    route.extend(comorbidity_route(answers))
    route.extend(rule_out_route(answers))
    return tuple(route)


def opens_comorbidity_gate(normalized_value: str | None) -> bool:
    """YES or UNSURE opens a comorbidity detail block (same policy as B01)."""
    return normalized_value in {"YES", "UNSURE"}


GAD_ORDER: tuple[str, ...] = (
    "G02", "G03", "G04", "G05", "G06", "G07", "G08", "G09", "G10",
)
PANIC_ORDER: tuple[str, ...] = (
    "K02", "K03", "K04", "K05", "K06", "K07", "K08",
)
PTSD_ORDER: tuple[str, ...] = (
    "T02", "T03", "T04", "T05", "T06", "T07",
)
BPD_ORDER: tuple[str, ...] = (
    "L01", "L02", "L03", "L04", "L05", "L06", "L07", "L08", "L09", "L11", "L12",
)

# Always-asked gates, then detail only when the gate opens.
COMORBIDITY_GATES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("G01", GAD_ORDER),
    ("K01", PANIC_ORDER),
    ("T01", PTSD_ORDER),
    ("L10", BPD_ORDER),
)


def comorbidity_route(answers: dict[str, Any]) -> tuple[str, ...]:
    """GAD → panic → PTSD → BPD screens after psychosis, before rule-outs."""
    route: list[str] = []
    for gate_qid, detail in COMORBIDITY_GATES:
        route.append(gate_qid)
        raw = _answer_value(answers, gate_qid)
        value = str(raw).strip().upper() if raw is not None else None
        if opens_comorbidity_gate(value):
            route.extend(detail)
    return tuple(route)


def rule_out_route(answers: dict[str, Any]) -> tuple[str, ...]:
    route: list[str] = []
    for qid in RULE_OUT_ORDER:
        route.append(qid)
        if str(_answer_value(answers, qid) or "").upper() in {"YES", "UNSURE"}:
            route.extend(RULE_OUT_FOLLOWUPS[qid])
    return tuple(route)


def psychosis_route(answers: dict[str, Any]) -> tuple[str, ...]:
    """A lifetime screen can detect experiences outside activation as well.

    Preserve follow-ups when stored positive evidence conflicts with a later
    negative screen; do not silently discard that evidence.
    """
    activation_confirmed = _answer_value(answers, "B22") == "PRESENT"
    # A positive activation-period answer already establishes lifetime presence
    # and mood overlap. Keep older answered items in the trail/coverage, without
    # asking them again or fabricating answers for a newly shortened interview.
    route = ["P01"] if not activation_confirmed or is_answered(answers, "P01") else []
    if (
        _answer_value(answers, "P01") in {"PRESENT", "UNCERTAIN"}
        or _answer_value(answers, "B22") in {"PRESENT", "UNCERTAIN"}
        or _answer_value(answers, "SR10") == "PRESENT"
        or _answer_value(answers, "P02") == "YES"
        or _answer_value(answers, "P03") in {"YES", "UNSURE"}
    ):
        if not activation_confirmed or is_answered(answers, "P02"):
            route.append("P02")
        route.append("P03")
    if _answer_value(answers, "P03") == "YES":
        route.append("P05")
    return tuple(route)


def mvp_required_ids(
    answers: dict[str, Any],
    *,
    safety_only: bool = False,
) -> list[str]:
    return list(mvp_route(answers, safety_only=safety_only))


def next_mvp_question(
    answers: dict[str, Any],
    *,
    safety_only: bool = False,
) -> str | None:
    """
    Exactly one next QuestionSpec id. None means the MVP route is complete.
    """

    for qid in mvp_route(answers, safety_only=safety_only):
        if not is_answered(answers, qid):
            return qid
    return None


# ---------------------------------------------------------------------------
# Import-time integrity checks
# ---------------------------------------------------------------------------


def _validate_registry() -> None:
    """
    Fail fast during development if the fixed MVP route and question registry
    become inconsistent.
    """

    routed_ids = (
        *DEPRESSION_ORDER,
        *BIPOLAR_ORDER,
        *SAFETY_ALL_IDS,
        *RULE_OUT_ORDER,
        *PSYCHOSIS_QUESTIONS,
        *(qid for ids in RULE_OUT_FOLLOWUPS.values() for qid in ids),
        *(gate for gate, _ in COMORBIDITY_GATES),
        *GAD_ORDER,
        *PANIC_ORDER,
        *PTSD_ORDER,
        *BPD_ORDER,
    )

    duplicates = {
        qid
        for qid in routed_ids
        if routed_ids.count(qid) > 1
    }

    if duplicates:
        raise RuntimeError(
            "Duplicate question IDs in Mood MVP routing: "
            + ", ".join(sorted(duplicates))
        )

    missing = [
        qid
        for qid in routed_ids
        if qid not in MVP_QUESTIONS
    ]

    if missing:
        raise RuntimeError(
            "Mood MVP routing references undefined QuestionSpecs: "
            + ", ".join(missing)
        )

    inventory_missing = [
        qid
        for qid in MVP_QUESTIONS
        if qid not in INVENTORY_BY_ID
    ]

    if inventory_missing:
        raise RuntimeError(
            "Mood MVP questions missing from inventory.py: "
            + ", ".join(inventory_missing)
        )

    for qid, spec in MVP_QUESTIONS.items():
        if spec.id != qid:
            raise RuntimeError(
                f"Question registry mismatch: key={qid!r}, spec.id={spec.id!r}"
            )

        if (
            spec.answer_kind
            in {
                AnswerKind.SYMPTOM,
                AnswerKind.TRI_STATE,
                AnswerKind.FUNCTION,
                AnswerKind.EPISODE_TIMING,
                AnswerKind.CAUSAL_SEQUENCE,
                AnswerKind.EXPOSURE_RESPONSE,
            }
            and not spec.allowed_values
        ):
            raise RuntimeError(
                f"{qid} requires allowed_values for "
                f"answer_kind={spec.answer_kind.value}"
            )


_validate_registry()
