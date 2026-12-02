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
    EPISODE_COUNT = "episode_count"
    RECOVERY_INTERVAL = "recovery_interval"
    PDD_COURSE = "pdd_course"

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
    "F08": _make_spec(
        "F08", block=QuestionBlock.DEPRESSION, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="depressive_distress",
        metadata={"depressive_distress": True},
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


LEGACY_MOOD_ROUTE = "legacy_mood_v1"
LIFETIME_MANIA_ROUTE = "lifetime_mania_v1"
HYPOMANIA_ROUTE = "hypomania_v1"
EPISODE_REVIEW_ROUTE = "episode_review_v1"
EPISODE_TIMING_ROUTE = "episode_timing_v1"
ANXIOUS_DISTRESS_ROUTE = "anxious_distress_v1"
MIXED_FEATURES_ROUTE = "mixed_features_v1"
CAUSAL_TIMELINE_ROUTE = "causal_timeline_v1"
MDD_COURSE_ROUTE = "mdd_course_v1"
MDD_DISTRESS_ROUTE = "mdd_distress_v1"
MDD_DETAILS_ROUTE = "mdd_details_v1"
MDD_CONTEXT_ROUTE = "mdd_context_specifiers_v1"
MOOD_EPISODE_ROUTE = "mood_episode_state_v1"
PDD_FREQUENCY_ROUTE = "pdd_mood_frequency_v1"
PDD_DURATION_ROUTE = "pdd_chronic_duration_v1"
PDD_FEATURES_ROUTE = "pdd_shared_symptoms_v1"
PDD_GAPS_ROUTE = "pdd_longest_gap_v1"
PDD_IMPACT_ROUTE = "pdd_chronic_impact_v1"
PDD_COURSE_ROUTE = "pdd_mde_course_v1"
PDD_RESULT_ROUTE = "pdd_result_adjustment_v1"
PDD_REVIEW_ROUTE = "pdd_chronic_review_v1"
PMDD_INTAKE_ROUTE = "pmdd_intake_v1"
PMDD_TIMING_ROUTE = "pmdd_timing_v1"
PMDD_SYMPTOM_ROUTE = "pmdd_shared_symptoms_v1"
PMDD_IMPACT_ROUTE = "pmdd_shared_impact_v1"
PMDD_DIFFERENTIATION_ROUTE = "pmdd_differentiation_v1"
PMDD_EXCLUSIONS_ROUTE = "pmdd_menstrual_exclusions_v1"
DIAGNOSTIC_BOUNDARY_ROUTE = "mood_diagnostic_boundary_v1"
EXTENDED_SPECIFIER_ROUTE = "mood_specifier_extensions_v1"
DIAGNOSTIC_BOUNDARY_ROUTES = {DIAGNOSTIC_BOUNDARY_ROUTE, EXTENDED_SPECIFIER_ROUTE}
PMDD_EXCLUSIONS_ROUTES = {PMDD_EXCLUSIONS_ROUTE, *DIAGNOSTIC_BOUNDARY_ROUTES}
PMDD_DIFFERENTIATION_ROUTES = {PMDD_DIFFERENTIATION_ROUTE,*PMDD_EXCLUSIONS_ROUTES}
PMDD_IMPACT_ROUTES = {PMDD_IMPACT_ROUTE, *PMDD_DIFFERENTIATION_ROUTES}
PMDD_SYMPTOM_ROUTES = {PMDD_SYMPTOM_ROUTE, *PMDD_IMPACT_ROUTES}
PMDD_TIMING_ROUTES = {PMDD_TIMING_ROUTE, *PMDD_SYMPTOM_ROUTES}
PMDD_INTAKE_ROUTES = {PMDD_INTAKE_ROUTE, *PMDD_TIMING_ROUTES}
PDD_REVIEW_ROUTES = {PDD_REVIEW_ROUTE, *PMDD_INTAKE_ROUTES}
PDD_RESULT_ROUTES = {PDD_RESULT_ROUTE, *PDD_REVIEW_ROUTES}
PDD_COURSE_ROUTES = {PDD_COURSE_ROUTE, *PDD_RESULT_ROUTES}
PDD_IMPACT_ROUTES = {PDD_IMPACT_ROUTE, *PDD_COURSE_ROUTES}
PDD_GAPS_ROUTES = {PDD_GAPS_ROUTE, *PDD_IMPACT_ROUTES}
PDD_FEATURES_ROUTES = {PDD_FEATURES_ROUTE, *PDD_GAPS_ROUTES}
PDD_DURATION_ROUTES = {PDD_DURATION_ROUTE, *PDD_FEATURES_ROUTES}
PDD_FREQUENCY_ROUTES = {PDD_FREQUENCY_ROUTE, *PDD_DURATION_ROUTES}
MOOD_EPISODE_ROUTES = {MOOD_EPISODE_ROUTE, *PDD_FREQUENCY_ROUTES}
CURRENT_MOOD_ROUTE = EXTENDED_SPECIFIER_ROUTE
MDD_CONTEXT_ROUTES = {MDD_CONTEXT_ROUTE, *MOOD_EPISODE_ROUTES}
MDD_DETAILS_ROUTES = {MDD_DETAILS_ROUTE, *MDD_CONTEXT_ROUTES}
MDD_DISTRESS_ROUTES = {MDD_DISTRESS_ROUTE, *MDD_DETAILS_ROUTES}
MDD_COURSE_ROUTES = {MDD_COURSE_ROUTE, *MDD_DISTRESS_ROUTES}
CAUSAL_TIMELINE_ROUTES = {CAUSAL_TIMELINE_ROUTE, *MDD_COURSE_ROUTES}
MIXED_FEATURES_ROUTES = {MIXED_FEATURES_ROUTE, *CAUSAL_TIMELINE_ROUTES}
ANXIOUS_DISTRESS_ROUTES = {ANXIOUS_DISTRESS_ROUTE, *MIXED_FEATURES_ROUTES}
EPISODE_TIMING_ROUTES = {EPISODE_TIMING_ROUTE, *ANXIOUS_DISTRESS_ROUTES}
EPISODE_REVIEW_ROUTES = {EPISODE_REVIEW_ROUTE, *EPISODE_TIMING_ROUTES}
HYPOMANIA_ROUTES = {HYPOMANIA_ROUTE, *EPISODE_REVIEW_ROUTES}
MANIA_SCREEN_ROUTES = {LIFETIME_MANIA_ROUTE, *HYPOMANIA_ROUTES}

LIFETIME_MANIA_QUESTIONS: dict[str, QuestionSpec] = {
    "B26": _make_spec(
        "B26", block=QuestionBlock.BIPOLAR_GATE, answer_kind=AnswerKind.TRI_STATE,
        feature="lifetime_mania_boundary_screen", allowed_values=TRI_STATE_VALUES, gate=True,
    ),
    "B27": _make_spec(
        "B27", block=QuestionBlock.BIPOLAR_GATE, answer_kind=AnswerKind.TRI_STATE,
        feature="lifetime_mania_period_identified", allowed_values=TRI_STATE_VALUES, gate=True,
    ),
    "B28": _make_spec(
        "B28", block=QuestionBlock.BIPOLAR, answer_kind=AnswerKind.FREE_TEXT,
        feature="lifetime_mania_period_description",
    ),
}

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
    "B29": _make_spec(
        "B29", block=QuestionBlock.BIPOLAR, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature="activation_functional_change",
    ),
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
    ("SUB06", "substance_persistence_beyond_effects", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
    ("MED06", "medication_persistence_beyond_effects", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
    ("MED07", "medication_onset_sequence", AnswerKind.CAUSAL_SEQUENCE, ("BEFORE", "AFTER", "UNSURE")),
    ("MEDC07", "medical_onset_sequence", AnswerKind.CAUSAL_SEQUENCE, ("BEFORE", "AFTER", "UNSURE")),
    ("MEDC08", "medical_persistence_after_recovery", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
    ("MEDC09", "medical_independent_episodes", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
    ("MEDC10", "medical_treatment_received", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
    ("MEDC11", "medical_illness_improved", AnswerKind.TRI_STATE, TRI_STATE_VALUES),
):
    RULE_OUT_QUESTIONS[_qid] = _make_spec(
        _qid, block=QuestionBlock.RULE_OUT, answer_kind=_kind,
        allowed_values=_values, feature=_feature,
    )


# ---------------------------------------------------------------------------
# Complete question registry
# ---------------------------------------------------------------------------


PSYCHOSIS_QUESTIONS: dict[str, QuestionSpec] = {
    "P06": _make_spec(
        "P06", block=QuestionBlock.PSYCHOSIS, answer_kind=AnswerKind.SYMPTOM,
        allowed_values=SYMPTOM_VALUES, feature="psychosis_during_assessed_depression",
    ),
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

CAUSAL_SCOPES = ("assessed_activation", "assessed_depression", "menstrual_pattern")
SCOPED_RULE_OUT_QUESTIONS: dict[str, QuestionSpec] = {}
for _scope, _suffix, _period in (
    ("assessed_activation", "ACT", "the particular high-energy or irritable period"),
    ("assessed_depression", "DEP", "the particular low-mood period"),
    ("menstrual_pattern", "PM", "the menstrual symptom pattern"),
):
    for _base_id, _base_spec in RULE_OUT_QUESTIONS.items():
        _instance_id = f"{_base_id}_{_suffix}"
        SCOPED_RULE_OUT_QUESTIONS[_instance_id] = _base_spec.model_copy(update={
            "id": _instance_id,
            "feature": f"{_scope}__{_base_spec.feature}",
            "text": f"Thinking about {_period} we discussed, {_base_spec.text[0].lower()}{_base_spec.text[1:]}",
            "metadata": {**_base_spec.metadata, "base_question_id": _base_id, "episode_scope": _scope},
        })

# Period-specific wording fixes do not change the original historical evidence.
for _suffix, _period in (("ACT", "high-energy or irritable"), ("DEP", "low-mood")):
    for _base_id, _wording in {
        "MEDC02": "Around the time of that period, did you have problems with your thyroid, hormones, seizures, a head injury, a stroke, a serious infection, an autoimmune illness, or another major medical condition?",
        "MEDC03": "Around the time of that period, did you develop memory problems, confusion, fainting, seizures, weakness, unusual movements, or other new neurological symptoms?",
        "MEDC05": f"Was that the first {_period} period of this kind in your life?",
    }.items():
        _instance_id = f"{_base_id}_{_suffix}"
        SCOPED_RULE_OUT_QUESTIONS[_instance_id] = SCOPED_RULE_OUT_QUESTIONS[_instance_id].model_copy(update={
            "text": f"Thinking about the particular {_period} period we discussed, {_wording[0].lower()}{_wording[1:]}",
        })

for _base_id, _wording in {'SUB01': 'During the menstrual symptom pattern, was there alcohol or other substance exposure?',
 'SUB05': 'Which substances were used, and when? Describe only details not already recorded for the '
          'menstrual pattern.',
 'SUB02': 'Did the menstrual symptom pattern begin before or after the substance exposure or change?',
 'SUB03': 'Did a similar menstrual symptom pattern occur during cycles without this substance exposure?',
 'SUB04': 'If the substance was previously reduced or stopped, what happened to the menstrual symptom '
          'pattern? Do not change substance use for this assessment.',
 'SUB06': 'After that reduction or cessation, did the menstrual pattern persist beyond the expected '
          'substance effects? Choose not sure if this needs clinical interpretation.',
 'MED01': 'During the menstrual symptom pattern, was there medication use or a medication change, including '
          'hormonal medicines?',
 'MED05': 'Which medications and changes overlapped the menstrual pattern, and when? Add only details not '
          'already recorded.',
 'MED02': 'Did the menstrual symptom pattern begin after a medication change?',
 'MED07': 'Did the menstrual symptom pattern begin before or after the medication use or change?',
 'MED03': 'If medication was previously reduced, changed or stopped, what happened to the menstrual symptom '
          'pattern? Do not change prescribed medication for this assessment.',
 'MED04': 'Did a similar menstrual symptom pattern occur during cycles without this medication exposure or '
          'change?',
 'MED06': 'After that change or cessation, did the menstrual pattern persist beyond the expected medication '
          'effects? Choose not sure if this needs clinical interpretation.',
 'MEDC01': 'During the menstrual symptom pattern, was there a medical, endocrine, neurological or '
           'menopause-transition condition that needs assessment?',
 'MEDC06': 'Which conditions and dates overlapped the menstrual pattern? Add only details not already '
           'recorded.',
 'MEDC02': 'During the menstrual pattern, were there thyroid, hormonal, endocrine, menopause-transition or '
           'other significant medical conditions?',
 'MEDC03': 'During the menstrual pattern, were there new neurological symptoms such as confusion, fainting, '
           'seizures or weakness?',
 'MEDC07': 'Did the menstrual symptom pattern begin before or after the medical condition?',
 'MEDC10': 'Was that medical condition treated during the menstrual pattern?',
 'MEDC04': 'Did treatment of the medical condition change the menstrual symptom pattern?',
 'MEDC11': 'Did the medical condition improve or resolve during the period assessed?',
 'MEDC08': 'Did the menstrual symptom pattern persist after the condition improved or resolved?',
 'MEDC05': 'Was this the first menstrual symptom pattern of this kind in your life?',
 'MEDC09': 'Did a similar menstrual symptom pattern occur during cycles without that medical condition?'}.items():
    _instance_id = _base_id+"_PM"
    SCOPED_RULE_OUT_QUESTIONS[_instance_id] = SCOPED_RULE_OUT_QUESTIONS[_instance_id].model_copy(update={"text":_wording})

EPISODE_END_QUESTIONS = {
    qid: _make_spec(
        qid, block=QuestionBlock.BIPOLAR if qid == "B30" else QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.FREE_TEXT, feature=feature,
        metadata={"value_type": "episode_end_date"},
    )
    for qid, feature in (("D22", "depressive_period_end"), ("B30", "activation_period_end"))
}

ANXIOUS_FEATURES = {
    "A01": ("anxious_tension", "did you feel unusually tense or keyed up?"),
    "A02": ("anxious_fear_awful", "did you find it hard to relax because something bad felt like it might happen?"),
    "A03": ("anxious_restlessness", "were you unusually restless because of anxiety?"),
    "A04": ("anxious_fear_losing_control", "did you feel you might lose control of yourself because of anxiety?"),
    "A05": ("anxious_worry_concentration", "did worry make it difficult to concentrate?"),
}
ANXIOUS_QUESTIONS: dict[str, QuestionSpec] = {}
for _scope, _suffix, _period in (
    ("assessed_depression", "DEP", "low-mood"),
    ("assessed_activation", "ACT", "high-energy or irritable"),
):
    for _base_id, (_feature, _wording) in ANXIOUS_FEATURES.items():
        _spec = _make_spec(
            _base_id, block=QuestionBlock.DEPRESSION if _suffix == "DEP" else QuestionBlock.BIPOLAR,
            answer_kind=AnswerKind.SYMPTOM, feature=f"{_scope}__{_feature}",
            allowed_values=SYMPTOM_VALUES,
            metadata={"base_question_id": _base_id, "episode_scope": _scope, "anxious_distress": True},
        )
        _qid = f"{_base_id}_{_suffix}"
        ANXIOUS_QUESTIONS[_qid] = _spec.model_copy(update={
            "id": _qid,
            "text": f"During most days of the particular {_period} period we discussed, {_wording}",
        })

MIXED_SYMPTOMS = {
    "DEP": {
        "B05": "did you feel unusually elevated or expansive compared with your normal self?",
        "B06": "did you feel unusually powerful or confident, beyond your normal level?",
        "B08": "were you much more talkative or feeling pressure to keep talking?",
        "B09": "did your thoughts race or jump rapidly from one idea to another?",
        "B07": "did you have unusually increased energy or take on much more goal-directed activity?",
        "B13": "did you become unusually involved in activities with potentially serious consequences, such as risky spending or driving?",
        "B02": "did you need much less sleep while still feeling rested, rather than being unable to sleep and feeling tired?",
    },
    "ACT": {
        "D01": "did you feel prominently low, sad or empty?",
        "D02": "did you lose interest or pleasure in things you normally enjoy?",
        "D16": "did other people notice that your movements or speech were unusually slowed?",
        "D03": "did you feel fatigued or have unusually little energy?",
        "D14": "did you feel worthless or experience excessive or inappropriate guilt?",
        "D18": "did you have recurrent thoughts of death or suicide, make a suicide plan, or attempt suicide?",
    },
}
MIXED_QUESTIONS: dict[str, QuestionSpec] = {}
for _scope, _suffix, _period in (
    ("assessed_depression", "DEP", "low-mood"),
    ("assessed_activation", "ACT", "high-energy or irritable"),
):
    _controls = {
        "MX01": "were low feelings or loss of interest and unusually high energy, fast thoughts or reduced need for sleep occurring together?",
        "MX03": "were the additional symptoms a clear change from your usual behavior that others could notice?",
    }
    if _suffix == "DEP":
        _controls["MX02"] = "have the high-energy changes also occurred in a distinct period outside depression, or have they been confined to depressive periods?"
    for _base_id, _wording in {**_controls, **MIXED_SYMPTOMS[_suffix]}.items():
        _symptom = _base_id in MIXED_SYMPTOMS[_suffix]
        _instance = f"MX_{_base_id}_{_suffix}" if _symptom else f"{_base_id}_{_suffix}"
        _spec = _make_spec(
            _base_id, block=QuestionBlock.DEPRESSION if _suffix == "DEP" else QuestionBlock.BIPOLAR,
            answer_kind=AnswerKind.SYMPTOM if _symptom else AnswerKind.TRI_STATE,
            allowed_values=SYMPTOM_VALUES if _symptom else TRI_STATE_VALUES,
            feature=f"{_scope}__mixed_{_base_id}",
            metadata={"base_question_id": _base_id, "episode_scope": _scope, "mixed_features": True,
                      "core_diagnostic": _base_id == "MX02",
                      "mixed_symptom": _symptom},
        )
        _prefix = "During nearly every day across most of" if _symptom else "Thinking about"
        MIXED_QUESTIONS[_instance] = _spec.model_copy(update={
            "id": _instance, "text": f"{_prefix} the particular {_period} period we discussed, {_wording}",
        })

MDD_COURSE_QUESTIONS = {
    "E04": _make_spec("E04", block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.TRI_STATE, allowed_values=TRI_STATE_VALUES,
        feature="previous_depressive_periods", metadata={"mdd_course": True}),
    "E01": _make_spec("E01", block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.EPISODE_COUNT, feature="qualifying_depressive_episode_count",
        metadata={"mdd_course": True}),
    "E02": _make_spec("E02", block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.TRI_STATE, allowed_values=TRI_STATE_VALUES,
        feature="depressive_interepisode_recovery", metadata={"mdd_course": True}),
    "E03": _make_spec("E03", block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.RECOVERY_INTERVAL,
        allowed_values=("LESS_THAN_TWO_MONTHS", "AT_LEAST_TWO_MONTHS", "UNSURE"),
        feature="depressive_recovery_interval", metadata={"mdd_course": True}),
}
MDD_COURSE_QUESTIONS["E01"] = MDD_COURSE_QUESTIONS["E01"].model_copy(update={"text": (
    "Including the low-mood episode we discussed, how many separate depressive episodes have you had? "
    "Count only periods lasting at least two weeks, with low mood or loss of interest and at least "
    "five of the symptoms we discussed in total, causing significant distress or problems in daily life. "
    "If you are unsure whether earlier periods met that description, please say so."
)})
MDD_COURSE_QUESTIONS["E02"] = MDD_COURSE_QUESTIONS["E02"].model_copy(update={"text": (
    "Between those depressive episodes, were there stretches when you felt mostly back to your usual "
    "self and no longer had the full set of depressive symptoms?"
)})
MDD_COURSE_QUESTIONS["E03"] = MDD_COURSE_QUESTIONS["E03"].model_copy(update={"text": (
    "How long did those better stretches between depressive episodes last? "
    "Thinking of the shortest stretch, was it less than two consecutive months, at least two months, or are you unsure?"
)})

DETAIL_QUESTIONS = {
    qid: _make_spec(qid, block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.FREE_TEXT, feature=feature,
        metadata={"detail_parent": parent})
    for qid, parent, feature in (
        ("D04_DETAILS", "D04", "depressive_sleep_details"),
        ("D10_DIRECTION", "D10", "depressive_appetite_details"),
        ("D11_DIRECTION", "D11", "depressive_weight_direction"),
        ("D11_AMOUNT", "D11", "depressive_weight_amount"),
        ("D11_TIMEFRAME", "D11", "depressive_weight_timeframe"),
    )
}

CONTEXT_SPECIFIER_QUESTIONS = {
    qid: _make_spec(qid, block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.FREE_TEXT if qid in {"SEA04", "PP03"} else AnswerKind.TRI_STATE,
        allowed_values=() if qid in {"SEA04", "PP03"} else ("PREGNANCY", "POSTPARTUM", "BEFORE_PREGNANCY", "UNSURE") if qid == "PP02" else TRI_STATE_VALUES,
        feature=feature, metadata={"context_specifier": "seasonal_pattern" if qid.startswith("SEA") else "peripartum_onset"})
    for qid, feature in (("SEA01", "seasonal_onset_screen"), ("SEA02", "seasonal_improvement_screen"),
        ("SEA03", "seasonal_repetition_screen"), ("SEA04", "seasonal_longitudinal_context"),
        ("PP01", "peripartum_onset_screen"), ("PP02", "peripartum_onset_phase"), ("PP03", "peripartum_onset_timing"))
}

REMISSION_QUESTIONS = {
    "REM01": _make_spec("REM01", block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.FREE_TEXT, feature="bipolar_residual_symptoms",
        allowed_values=("MOST_REMAIN", "SOME_REMAIN", "MOSTLY_USUAL", "UNSURE"),
        metadata={"bipolar_remission": True}),
    "REM02": _make_spec("REM02", block=QuestionBlock.BIPOLAR,
        answer_kind=AnswerKind.FREE_TEXT, feature="bipolar_recovery_duration",
        metadata={"bipolar_remission": True}),
}
REMISSION_QUESTIONS["REM01"] = REMISSION_QUESTIONS["REM01"].model_copy(update={"text":
    "Thinking about recovery from the particular high-energy or irritable period we discussed: "
    + REMISSION_QUESTIONS["REM01"].text})

# Screening evidence only: these questions do not establish PMDD criteria.
PREMENSTRUAL_QUESTIONS: dict[str, QuestionSpec] = {
    qid: _make_spec(
        qid, block=QuestionBlock.RULE_OUT, answer_kind=AnswerKind.TRI_STATE,
        allowed_values=TRI_STATE_VALUES, feature=feature,
        gate=qid in {"PM00", "PM01"}, metadata={"premenstrual_screen": True},
    )
    for qid, feature in (
        ("PM00", "menstrual_screen_applicable"),
        ("PM01", "premenstrual_worsening_screen"),
        ("PM02", "premenstrual_improvement_screen"),
        ("PM03", "postmenstrual_reduction_screen"),
        ("PM04", "premenstrual_recurrence_screen"),
    )
}


MENSTRUAL_SYMPTOM_QUESTIONS = {
    qid: _make_spec(qid, block=QuestionBlock.RULE_OUT, answer_kind=AnswerKind.SYMPTOM,
        feature=feature, allowed_values=SYMPTOM_VALUES, metadata={"menstrual_symptom": True})
    for qid, feature in (("PM05", "premenstrual_lability"), ("PM06", "premenstrual_overwhelmed"),
                         ("PM07", "premenstrual_physical"), ("PM_REVIEW", "premenstrual_scope_review"))
}

MENSTRUAL_COMPARISON_QUESTIONS = {
    qid: _make_spec(qid,block=QuestionBlock.RULE_OUT,answer_kind=AnswerKind.FREE_TEXT,
        feature=feature,metadata={"menstrual_comparison":True})
    for qid,feature in (("PM_COMPARE","outside_window_mood_comparison"),
        ("PM_DEP_REL","depressive_period_cycle_relation"),("PM_ACT_REL","activation_period_cycle_relation"),
        ("PM_CHRONIC_REL","chronic_pattern_cycle_relation"))
}


MVP_QUESTIONS: dict[str, QuestionSpec] = {
    **{qid: _make_spec(qid, block=QuestionBlock.DEPRESSION, answer_kind=AnswerKind.FREE_TEXT,
        feature="catatonia_screen_" + qid.lower(), allowed_values=("CURRENT", "HISTORICAL", "ABSENT", "UNCERTAIN")) for qid in ("CAT01", "CAT02", "CAT03")},
    "CAT04": _make_spec("CAT04", block=QuestionBlock.DEPRESSION, answer_kind=AnswerKind.FREE_TEXT,
        feature="catatonia_episode_relationship", allowed_values=("MOOD_LINKED", "DIFFERENT_COURSE", "UNCERTAIN")),
    **{qid: _make_spec(qid, block=QuestionBlock.DEPRESSION, answer_kind=AnswerKind.TRI_STATE,
        feature="atypical_" + qid.lower(), allowed_values=TRI_STATE_VALUES) for qid in ("AT01", "AT04", "AT05")},
    **{qid: _make_spec(qid, block=QuestionBlock.DEPRESSION, answer_kind=AnswerKind.TRI_STATE,
        feature="melancholic_" + qid.lower(), allowed_values=TRI_STATE_VALUES) for qid in ("MEL01", "MEL02", "MEL03")},
    "RC01": _make_spec("RC01", block=QuestionBlock.BIPOLAR, answer_kind=AnswerKind.FREE_TEXT,
        feature="reported_twelve_month_episode_screen", allowed_values=("FEWER_THAN_FOUR", "FOUR_OR_MORE", "UNSURE")),
    "E06": _make_spec("E06", block=QuestionBlock.BIPOLAR, answer_kind=AnswerKind.FREE_TEXT,
        feature="reported_episode_timeline"),
    **MENSTRUAL_COMPARISON_QUESTIONS,
    **MENSTRUAL_SYMPTOM_QUESTIONS,
    **PREMENSTRUAL_QUESTIONS,
    "AGE01": _make_spec("AGE01",block=QuestionBlock.ENTRY,answer_kind=AnswerKind.FREE_TEXT,
        feature="assessment_age_years",metadata={"value_type":"age_years"}),
    **{qid: _make_spec(qid, block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.TRI_STATE if qid in {"ST01","ST03"} else AnswerKind.FREE_TEXT,
        allowed_values=TRI_STATE_VALUES if qid in {"ST01","ST03"} else (),
        feature={"ST01":"stressor_reaction_screen","ST02":"stressor_onset_evidence","ST03":"stressor_consequences_ongoing","ST04":"post_stressor_persistence"}[qid],
        metadata={"stressor_assessment":True}) for qid in ("ST01","ST02","ST03","ST04")},
    "PDD04": _make_spec(
        "PDD04", block=QuestionBlock.DEPRESSION, answer_kind=AnswerKind.PDD_COURSE,
        feature="chronic_mde_course_pattern",
        allowed_values=("PURE_DYSTHYMIC", "PERSISTENT_MDE", "INTERMITTENT_CURRENT", "INTERMITTENT_NO_CURRENT", "SHORT_OR_UNCLEAR_BREAKS", "EARLIER_WINDOW", "UNSURE"),
        metadata={"pdd_course": True},
    ),
    "PDD03": _make_spec(
        "PDD03", block=QuestionBlock.DEPRESSION, answer_kind=AnswerKind.FREE_TEXT,
        feature="longest_chronic_symptom_free_interval", metadata={"pdd_longest_gap": True},
    ),
    "PDD02": _make_spec(
        "PDD02", block=QuestionBlock.DEPRESSION, answer_kind=AnswerKind.FREE_TEXT,
        feature="chronic_mood_duration", metadata={"pdd_duration": True},
    ),
    "PDD01": _make_spec(
        "PDD01", block=QuestionBlock.DEPRESSION,
        answer_kind=AnswerKind.TRI_STATE, allowed_values=TRI_STATE_VALUES,
        feature="chronic_mood_frequency", metadata={"pdd_frequency_only": True},
    ),
    **REMISSION_QUESTIONS,
    **CONTEXT_SPECIFIER_QUESTIONS,
    **DETAIL_QUESTIONS,
    **MDD_COURSE_QUESTIONS,
    **MIXED_QUESTIONS,
    **ANXIOUS_QUESTIONS,
    **EPISODE_END_QUESTIONS,
    **ENTRY_QUESTIONS,
    **DEPRESSION_QUESTIONS,
    **SAFETY_QUESTIONS,
    **BIPOLAR_GATE_QUESTIONS,
    **LIFETIME_MANIA_QUESTIONS,
    **BIPOLAR_QUESTIONS,
    **RULE_OUT_QUESTIONS,
    **SCOPED_RULE_OUT_QUESTIONS,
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
    "B03", "B04", "B29", "B05", "B16", "B06", "B02", "B07", "B12", "B08",
    "B09", "B11", "B13", "B20", "B21", "B22",
)


# ---------------------------------------------------------------------------
# Deterministic interview order
# ---------------------------------------------------------------------------


# Base interview order. The versioned route can insert activation history
# immediately after safety, before the remaining depression questions.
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
        "How many consecutive days did that particular period last, or how many has it lasted so far?"
    ),
}


def patient_facing_text(qid: str, *, lifetime_mania_period: bool = False, patient_age: int | None = None, answers=None, mood_route_version=None, assessment_config=None) -> str:
    """What the patient hears for an MVP question id."""
    if qid in {"REM01", "REM02"} and assessment_config and "MDD" in assessment_config["specifiers"]["remission"]["implemented_attachments"]:
        if qid == "REM01":
            return "Thinking about your mood now compared with the mood episode or longer-term low-mood period we discussed, do most symptoms remain, do some remain, or are you mostly back to your usual self?"
        return "How long have you been at this level of recovery? Give the duration in days, weeks or months if you can. If no significant symptoms remain, say how long that has been true."
    if qid in {"PP01", "PP02", "PP03"} and answers is not None and mood_route_version == EXTENDED_SPECIFIER_ROUTE:
        from .specifier_config import resolve_config
        policy = resolve_config(assessment_config, mood_route_version)["specifiers"]["peripartum_onset"]
        if "Bipolar I" in policy["implemented_attachments"]:
            from .mood_rules import _episode_bundle, features_from_answers
            from .episode_timing import derive_episode_classification
            from .peripartum_onset import index_episode
            features = features_from_answers(answers)
            bundle = _episode_bundle(features, mood_route_version=mood_route_version)
            kind = index_episode(features, bundle, derive_episode_classification(features, bundle))["type"]
            period = "particular low-mood episode" if kind == "depressed" or kind == "not_yet_determined" and bundle["mde"]["symptom_met"] else "particular high-energy/activated episode"
            if qid == "PP01":
                return f"Did the first symptoms of this {period} begin during pregnancy or after giving birth? If the same episode already existed and only worsened later, choose No."
            if qid == "PP02":
                return f"When did the first symptoms of this same {period} begin: during pregnancy, after delivery, before pregnancy, or are you unsure?"
            return (f"How many days or weeks after delivery did the first symptoms of this {period} begin? If you know only an approximate month estimate, say so."
                if _answer_value(answers, "PP02") == "POSTPARTUM" else f"How far into pregnancy did the first symptoms of this {period} begin? Weeks, months or trimester are useful.")
    if qid in {"SEA01", "SEA02", "SEA03", "SEA04"} and answers is not None and mood_route_version == EXTENDED_SPECIFIER_ROUTE:
        from .specifier_config import resolve_config
        policy = resolve_config(assessment_config, mood_route_version)["specifiers"]["seasonal_pattern"]
        if "Bipolar I" in policy["implemented_attachments"]:
            from .mood_rules import _episode_bundle, features_from_answers
            bundle = _episode_bundle(features_from_answers(answers), mood_route_version=mood_route_version)
            if bundle["mania"]["met"] or bundle["hypomania"]["met"]:
                return {"SEA01": "Across your mood history, do low-mood or unusually high-energy periods tend to start around the same time of year?",
                    "SEA02": "Do those seasonal periods end around a similar time of year, either returning to your usual mood or switching to the opposite mood state?",
                    "SEA03": "Has this seasonal pattern repeated across at least two years?",
                    "SEA04": "Describe the seasons in which low-mood or high-energy periods begin and end, how many years this has repeated, and whether similar periods happen outside that season or follow recurring life circumstances. The patterns may differ between types of mood period."}[qid]
    if qid in {"CAT01", "CAT02", "CAT03"}:
        return "Think about the particular depressive period we assessed. " + get_question_text(qid) + " Is this happening now, only in the past, absent, or unclear?"
    if qid == "AT05":
        return get_question_text(qid) + " Include times when your mood was usual. Has this pattern significantly affected relationships, work or study?"
    if qid in {"AT01", "AT04"} and answers is not None:
        from .atypical_features import patient_scope
        period = "the particular depressive episode" if patient_scope(answers, mood_route_version) == "assessed_depression" else "the longer-term low-mood pattern"
        return f"Think about most days during {period}. " + get_question_text(qid)
    if qid in {"MEL01", "MEL02", "MEL03"}:
        return "Think about the most severe phase of the particular depressive period we assessed. " + get_question_text(qid)
    if qid=="P03" and mood_route_version in PDD_REVIEW_ROUTES and answers is not None:
        from .chronic_features import chronic_established
        if chronic_established(answers,patient_age):
            return get_question_text(qid)+" Count experiences outside all mood symptoms, including the longer-term mood pattern, rather than only outside the worst depressive episode."
    if answers is not None and mood_route_version in PDD_FEATURES_ROUTES:
        from .chronic_features import period_answer_form
        form = period_answer_form(qid, answers, mood_route_version, patient_age, assessment_config)
        if form:
            return form["question"]
        from .chronic_features import chronic_established
        if qid in {"D01", "D02", "D11", "D16", "D17"} and chronic_established(answers, patient_age):
            prefix = ("Now focus on one particular low-mood period, which may overlap with the longer-term pattern. "
                if qid == "D01" else "For this question, focus only on that particular low-mood period. ")
            return prefix + (SOFT_PATIENT_ASK.get(qid) or get_question_text(qid))
    if qid == "PDD01" and type(patient_age) is int and 0 <= patient_age < 18:
        return get_question_text(qid).replace("low, sad or empty", "low, sad, empty or persistently irritable")
    if qid == "PDD03" and type(patient_age) is int and 0 <= patient_age < 18:
        return get_question_text(qid).replace("low mood", "low or persistently irritable mood")
    if qid == "B03" and lifetime_mania_period:
        return (
            "Keep the same period you just identified in mind for the next questions. "
            "How many consecutive days did that period last, or how many has it lasted so far?"
        )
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
    "MED07": (("Mood symptoms started before the medication change", "BEFORE"),
              ("Mood symptoms started after the medication change", "AFTER"), ("Not sure", "UNSURE")),
    "MEDC07": (("Mood symptoms started first", "BEFORE"),
               ("The medical illness started first", "AFTER"), ("Not sure", "UNSURE")),
    "MEDC10": (("Yes, it was treated", "YES"), ("No, it was not treated", "NO"), ("Not sure", "UNSURE")),
    "MEDC11": (("Yes, it improved or resolved", "YES"), ("No, it has not improved or resolved", "NO"), ("Not sure", "UNSURE")),
    **{
        qid: (("About 2 months ago", "2 months ago"), ("About 8 months ago", "8 months ago"),
              ("Last year", "last year"), ("Not sure", "UNSURE"))
        for qid in EPISODE_END_QUESTIONS
    },
    "B03": (
        ("1 day", 1), ("2 consecutive days", 2), ("3 consecutive days", 3),
        ("4 consecutive days", 4), ("5 consecutive days", 5), ("6 consecutive days", 6),
        ("7 consecutive days", 7), ("About 2 weeks", 14), ("A few months", 90),
        ("Not sure", "UNSURE"),
    ),
    "B29": (
        ("A clear change in my functioning", "YES"),
        ("No clear change", "NO"),
        ("Not sure", "UNSURE"),
    ),
    "B28": (("I know the period but not when", "I know the period but not when"),),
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
    if qid in {"CAT01", "CAT02", "CAT03"}:
        return (("Yes, happening now", "CURRENT"), ("Yes, only in the past", "HISTORICAL"), ("No", "ABSENT"), ("Not sure", "UNCERTAIN"))
    if qid == "CAT04":
        return (("Began and improved with that mood episode", "MOOD_LINKED"), ("Followed a different course", "DIFFERENT_COURSE"), ("Not sure", "UNCERTAIN"))
    if qid == "RC01":
        return (("Fewer than four separate periods", "FEWER_THAN_FOUR"), ("Four or more separate periods", "FOUR_OR_MORE"), ("Not sure", "UNSURE"))
    if qid == "AT05":
        return (("Yes, longstanding, impairing, and present outside mood episodes", "YES"),
                ("No, absent, only during episodes, or not significantly impairing", "NO"), ("Not sure", "UNSURE"))
    if qid=="AGE01":
        return (("Not sure","UNSURE"),)
    if qid == "PDD04":
        from .chronic_course import COURSE_OPTIONS
        return tuple((item["label"],item["value"]) for item in COURSE_OPTIONS)
    if qid == "PDD03":
        return (("No symptom-free stretch", "NO_GAP"), ("Two months or less", "UP_TO_TWO_MONTHS"),
                ("Longer than two months", "OVER_TWO_MONTHS"), ("Not sure", "UNSURE"))
    if qid == "PDD02":
        return (("Not sure", "UNSURE"),)
    if qid == "PDD01":
        return (("Yes, most of the day on most days", "YES"), ("No, that was not the pattern", "NO"), ("Not sure", "UNSURE"))
    if not qid or qid not in MVP_QUESTIONS:
        return ()
    if qid == "REM01":
        return (("Most symptoms remain", "MOST_REMAIN"), ("Some remaining symptoms", "SOME_REMAIN"),
                ("Mostly back to normal", "MOSTLY_USUAL"), ("Not sure", "UNSURE"))
    if qid == "REM02":
        return (("A few days", "A few days"), ("A few weeks", "A few weeks"),
                ("A few months", "A few months"), ("Not sure", "UNSURE"))
    if qid in {"SEA04", "PP03"}:
        return (("Not sure", "UNSURE"),)
    if qid == "PP02":
        return (("During pregnancy", "PREGNANCY"), ("After giving birth", "POSTPARTUM"), ("Before pregnancy", "BEFORE_PREGNANCY"), ("Not sure", "UNSURE"))
    if qid == "PP01":
        return (("Yes", "YES"), ("No / does not apply", "NO"), ("Not sure", "UNSURE"))
    if qid in DETAIL_QUESTIONS:
        labels = {
            "D04_DETAILS": ("Sleeping less", "Sleeping more", "Waking too early", "Not sure"),
            "D10_DIRECTION": ("Eating less", "Eating more", "Both at different times", "Not sure"),
            "D11_DIRECTION": ("Lost weight", "Gained weight", "Both at different times", "Not sure"),
            "D11_AMOUNT": ("Not sure",), "D11_TIMEFRAME": ("Not sure",),
        }[qid]
        return tuple((label, label) for label in labels)
    if qid == "E01":
        return (("One episode in total", 1), ("Two episodes in total", 2), ("Three episodes in total", 3), ("Not sure", "UNSURE"))
    if qid == "E03":
        return (("Less than two months", "LESS_THAN_TWO_MONTHS"), ("At least two months", "AT_LEAST_TWO_MONTHS"), ("Not sure", "UNSURE"))
    if qid in MIXED_QUESTIONS:
        base = MIXED_QUESTIONS[qid].metadata["base_question_id"]
        if base == "MX02":
            return (("Also in a separate period", "YES"), ("Only during depression", "NO"), ("Not sure", "UNSURE"))
        if MIXED_QUESTIONS[qid].metadata["mixed_symptom"]:
            return (("Yes, nearly every day", "PRESENT"), ("No, not that often", "ABSENT"), ("Not sure", "UNCERTAIN"))
        return (("Yes", "YES"), ("No", "NO"), ("Not sure", "UNSURE"))
    if qid in ANXIOUS_QUESTIONS:
        return (("Yes, on most days", "PRESENT"), ("No, not on most days", "ABSENT"), ("Not sure", "UNCERTAIN"))
    if qid in SCOPED_RULE_OUT_QUESTIONS:
        return chip_options_for(SCOPED_RULE_OUT_QUESTIONS[qid].metadata["base_question_id"])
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
            if kind in {AnswerKind.DURATION_DAYS, AnswerKind.EPISODE_COUNT}:
                if value == "UNSURE":
                    continue
                if type(value) is int and value >= (1 if kind == AnswerKind.EPISODE_COUNT else 0):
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


def is_answered(answers: dict[str, Any], qid: str, *, mood_route_version: str | None = None, assessment_config=None) -> bool:
    """
    True once this question has a stored normalized value.

    UNCERTAIN / UNSURE / 0 still count as answered — the turn was spent on it.
    Empty free-text or null duration do not, so the same question is re-asked.
    """

    if mood_route_version == EXTENDED_SPECIFIER_ROUTE and qid in ANXIOUS_QUESTIONS:
        from .anxious_distress import chronic_form
        from .specifier_config import resolve_config
        if chronic_form(qid, answers, mood_route_version, resolve_config(assessment_config, mood_route_version)):
            return False
    if mood_route_version == EXTENDED_SPECIFIER_ROUTE and qid == "MX01_DEP":
        from .mixed_features import pdd_period_form
        from .specifier_config import resolve_config
        if pdd_period_form(qid, answers, mood_route_version, resolve_config(assessment_config, mood_route_version)):
            return False
    if qid in {"F07", "F08"} and mood_route_version in PMDD_IMPACT_ROUTES:
        from .menstrual_impact import active, scope_answered
        if active(answers, mood_route_version) and not scope_answered(answers, qid):
            return False
    if qid in MENSTRUAL_COMPARISON_QUESTIONS and mood_route_version in PMDD_DIFFERENTIATION_ROUTES:
        from .menstrual_differentiation import scope_answered
        if not scope_answered(answers,qid,mood_route_version):
            return False
    if qid.endswith('_PM') and mood_route_version in PMDD_EXCLUSIONS_ROUTES:
        from .menstrual_exclusions import context_hash
        payload=answers.get(qid) or {}
        if payload.get('menstrual_exposure_context_hash')!=context_hash(answers,qid[:-3]):
            return False
    a = answers.get(qid)
    if isinstance(a, dict) and qid in {"PM05", "PM06", "PM07", "PM_REVIEW"}:
        from .menstrual_symptoms import scope_answered
        if not scope_answered(answers, qid):
            return False
    if isinstance(a, dict) and a.get("menstrual_timing"):
        from .menstrual_timing import parent_hash
        if a.get("menstrual_timing_context_hash") != parent_hash(answers, qid):
            return False
    if not a or not isinstance(a, dict):
        return False
    if qid in {"ST02","ST03","ST04"}:
        from .adjustment import current
        if not current(answers,qid):
            return False
    if qid in DETAIL_QUESTIONS:
        from .depressive_details import followup_current
        if not followup_current(answers, qid):
            return False
    if qid == "PDD04":
        from .chronic_course import course_current
        if not course_current(answers):
            return False
    if qid == "PDD03":
        from .chronic_gaps import gap_current
        if not gap_current(answers):
            return False
    if qid == "PDD02":
        from .chronic_duration import duration_current
        if not duration_current(answers):
            return False
    if qid == "REM02":
        from .bipolar_remission import duration_current
        if not duration_current(answers):
            return False
    return a.get("value") not in _EMPTY_ANSWER_VALUES


def mvp_route(
    answers: dict[str, Any],
    *,
    safety_only: bool = False,
    mood_route_version: str = LEGACY_MOOD_ROUTE,
    include_specifiers: bool = True,
    assessment_config: dict | None = None,
) -> tuple[str, ...]:
    """
    Fixed interview sequence for the current answer set.

    The safety ladder follows D18 when indicated. The versioned lifetime mania
    screen follows safety and can move the activation block earlier. Otherwise
    B01 controls the standard activation block.

    safety_only=True (AI interrupt): ask only the SR ladder, then end.
    include_specifiers=False computes core diagnostic coverage with the same
    questions and gates, retaining shared activation-history clarification.
    """

    if safety_only:
        return mvp_safety_route(answers, force=True)

    from .specifier_config import resolve_config, enabled, question_ids
    config = resolve_config(assessment_config, mood_route_version) if include_specifiers else None
    def optional(identifier):
        return include_specifiers and enabled(config, identifier)

    activation_order = list(BIPOLAR_ORDER)
    if mood_route_version in HYPOMANIA_ROUTES:
        activation_order.insert(activation_order.index("B04") + 1, "B29")
    mania_screen = mood_route_version in MANIA_SCREEN_ROUTES
    mania_followup = mania_screen and opens_bipolar_block(_answer_value(answers, "B26"))
    early_activation = mania_followup and _answer_value(answers, "B27") == "YES"
    route: list[str] = []
    order = DEPRESSION_ORDER
    if mood_route_version in PDD_FEATURES_ROUTES:
        # Establish safety and the chronic period before sharing symptom turns.
        order = (*DEPRESSION_ORDER[:2], "D18", *(q for q in DEPRESSION_ORDER[2:] if q != "D18"))
    for qid in order:
        if qid == "B01" and early_activation:
            continue
        if qid == "D21" and not any(
            _answer_value(answers, item) == "PRESENT"
            for qids in MDE_DOMAINS.values() for item in qids if item != "D18"
        ):
            continue
        route.append(qid)
        if qid in {"D04", "D10", "D11"} and mood_route_version in MDD_DETAILS_ROUTES:
            from .depressive_details import detail_question_route
            from .chronic_features import period_answer_form
            # Shared controls already offer direction/pattern and uncertainty.
            # Keep unresolved details for review rather than another symptom turn.
            if not period_answer_form(qid, answers, mood_route_version):
                route.extend(detail_question_route(answers, qid))
        if qid == "D10" and mood_route_version in PDD_GAPS_ROUTES:
            from .chronic_gaps import gap_question_route
            route.extend(gap_question_route(answers))
        if qid == "F07" and mood_route_version in MDD_DISTRESS_ROUTES:
            route.append("F08")
        if qid == "D18":
            route.extend(mvp_safety_route(answers))
            if mania_screen:
                route.append("B26")
                if mania_followup:
                    route.append("B27")
                if early_activation:
                    route.extend(("B28", *activation_order))
            if mood_route_version in PMDD_INTAKE_ROUTES:
                route.append("PM00")
                if _answer_value(answers, "PM00") in {"YES", "UNSURE"}:
                    route.append("PM01")
                    if _answer_value(answers, "PM01") in {"YES", "UNSURE"}:
                        route.extend(("PM02", "PM03", "PM04"))
            if mood_route_version in PDD_FEATURES_ROUTES:
                from .chronic_duration import duration_question_route
                if mood_route_version in PDD_REVIEW_ROUTES:
                    from .demographics import known_age
                    if known_age(answers) is None:
                        route.append("AGE01")
                route.append("PDD01")
                route.extend(duration_question_route(answers))

    b01 = _answer_value(answers, "B01")
    b01_value = str(b01).strip().upper() if b01 is not None else None
    if not early_activation and opens_bipolar_block(b01_value):
        route.extend(activation_order)
    if mood_route_version in PDD_FREQUENCY_ROUTES and mood_route_version not in PDD_FEATURES_ROUTES:
        route.append("PDD01")
    if mood_route_version == PDD_DURATION_ROUTE:
        from .chronic_duration import duration_question_route
        route.extend(duration_question_route(answers))
    route.extend(psychosis_route(answers, episode_review=mood_route_version in EPISODE_REVIEW_ROUTES))
    route.extend(comorbidity_route(answers))
    if mood_route_version in EPISODE_REVIEW_ROUTES:
        for scope in causal_scopes_for_answers(answers):
            route.extend(scoped_rule_out_route(answers, scope, mood_route_version=mood_route_version))
    else:
        route.extend(rule_out_route(answers))
    if mood_route_version in EPISODE_TIMING_ROUTES and needs_episode_end_dates(answers, mood_route_version=mood_route_version):
        route.extend(EPISODE_END_QUESTIONS)
    if mood_route_version in DIAGNOSTIC_BOUNDARY_ROUTES:
        from .activation_history import assess_activation_history
        from .mood_rules import _episode_bundle, features_from_answers
        features = features_from_answers(answers)
        history = assess_activation_history(answers, features,
            _episode_bundle(features, mood_route_version=mood_route_version), mood_route_version=mood_route_version)
        if history["required"]:
            route.append("MX02_DEP")
    if mood_route_version == EXTENDED_SPECIFIER_ROUTE and optional("mixed_features"):
        from .mixed_features import pdd_applicable
        from .chronic_course import pdd_course_question_route
        if pdd_applicable(answers, mood_route_version, config):
            # Reuse the existing course answer before requesting a period link.
            # PDD04 is scoped to episode history, so collect that history first.
            from .mdd_course import course_question_route
            route.extend(course_question_route(answers, mood_route_version=mood_route_version))
            route.extend(pdd_course_question_route(answers))
    if optional("mixed_features") and mood_route_version in MIXED_FEATURES_ROUTES:
        from .mixed_features import mixed_question_route
        scope = anxious_episode_scope(answers, mood_route_version=mood_route_version)
        if scope:
            route.extend(qid for qid in mixed_question_route(answers, scope)
                if (qid != "MX02_DEP" or mood_route_version not in DIAGNOSTIC_BOUNDARY_ROUTES)
                and (qid == "MX02_DEP" or qid in question_ids(config, "mixed_features")))
    if optional("anxious_distress") and mood_route_version in ANXIOUS_DISTRESS_ROUTES:
        scope = anxious_episode_scope(answers, mood_route_version=mood_route_version)
        if scope:
            route.extend(qid for qid, spec in ANXIOUS_QUESTIONS.items() if spec.metadata["episode_scope"] == scope
                and qid in question_ids(config, "anxious_distress"))
    if include_specifiers and mood_route_version in MDD_COURSE_ROUTES:
        from .mdd_course import course_question_route
        route.extend(course_question_route(answers, mood_route_version=mood_route_version))
    if mood_route_version in PDD_COURSE_ROUTES:
        from .chronic_course import pdd_course_question_route
        route.extend(pdd_course_question_route(answers))
    if mood_route_version in PDD_RESULT_ROUTES:
        from .adjustment import question_route
        route.extend(question_route(answers))
    if optional("rapid_cycling"):
        from .rapid_cycling import question_route
        route.extend(question_route(answers, mood_route_version))
    if include_specifiers and mood_route_version in MDD_CONTEXT_ROUTES and (optional("seasonal_pattern") or optional("peripartum_onset")):
        from .mdd_context_specifiers import question_route
        allowed = question_ids(config, "seasonal_pattern") | question_ids(config, "peripartum_onset")
        route.extend(q for q in question_route(answers, mood_route_version=mood_route_version) if q in allowed)
        if optional("seasonal_pattern") and "Bipolar I" in config["specifiers"]["seasonal_pattern"]["implemented_attachments"]:
            from .seasonal_pattern import question_route as seasonal_route
            route.extend(seasonal_route(answers, mood_route_version))
        if optional("peripartum_onset") and "Bipolar I" in config["specifiers"]["peripartum_onset"]["implemented_attachments"]:
            from .peripartum_onset import question_route as peripartum_route
            route.extend(peripartum_route(answers, mood_route_version))
    if optional("remission") and mood_route_version in MOOD_EPISODE_ROUTES:
        from .bipolar_remission import remission_question_route
        if "MDD" in config["specifiers"]["remission"]["implemented_attachments"]:
            from .remission_extensions import question_route
            route.extend(question_route(answers, mood_route_version))
        else:
            route.extend(q for q in remission_question_route(answers) if q in question_ids(config, "remission"))
    from .menstrual_symptoms import supplemental_route
    route.extend(supplemental_route(answers, mood_route_version))
    from .menstrual_differentiation import question_route as comparison_route
    route.extend(comparison_route(answers,mood_route_version))
    from .menstrual_exclusions import question_route as exclusion_route
    route.extend(exclusion_route(answers,mood_route_version))
    if optional("anxious_distress"):
        from .anxious_distress import chronic_question_ids
        route.extend(chronic_question_ids(answers, mood_route_version, config))
    if optional("melancholic_features"):
        from .melancholic_features import question_route
        route.extend(question_route(answers, mood_route_version))
    if optional("catatonia"):
        from .catatonia import question_route
        route.extend(question_route(answers, mood_route_version))
    if optional("atypical_features"):
        from .atypical_features import question_route
        route.extend(question_route(answers, mood_route_version))
    return tuple(dict.fromkeys(route))


def mvp_core_required_ids(answers, *, mood_route_version=LEGACY_MOOD_ROUTE):
    """Diagnostic coverage using the same route, without optional descriptors.

    Safety, psychosis timing, causal exclusions and chronic/menstrual diagnostic
    assessments remain. MX02_DEP is a shared core clarification on new routes.
    """
    return list(mvp_route(answers, mood_route_version=mood_route_version, include_specifiers=False))


def anxious_episode_scope(answers: dict[str, Any], *, mood_route_version: str = ANXIOUS_DISTRESS_ROUTE) -> str | None:
    from .episode_timing import derive_episode_classification
    from .mood_rules import _episode_bundle, features_from_answers
    features = features_from_answers(answers)
    episode = derive_episode_classification(
        features, _episode_bundle(features, mood_route_version=mood_route_version),
    )
    if episode["temporal_status"] == "unresolved":
        return None
    return "assessed_depression" if episode["type"] == "depressed" else "assessed_activation"


def needs_episode_end_dates(answers: dict[str, Any], *, mood_route_version: str = LEGACY_MOOD_ROUTE) -> bool:
    if _answer_value(answers, "D21") != "PAST" or _answer_value(answers, "B23") != "PAST":
        return False
    from .mood_rules import features_from_answers, mde_gate_criteria, manic_gate_criteria, hypomanic_gate_criteria
    features = features_from_answers(answers)
    return mde_gate_criteria(features, allow_distress=mood_route_version in MDD_DISTRESS_ROUTES)["symptom_met"] and (
        manic_gate_criteria(features)["met"]
        or hypomanic_gate_criteria(features, require_functional_change=True)["met"]
    )

def causal_scopes_for_answers(answers: dict[str, Any]) -> list[str]:
    activation = opens_bipolar_block(_answer_value(answers, "B01")) or _answer_value(answers, "B27") == "YES"
    depression = any(_answer_value(answers, qid) == "PRESENT" for qids in MDE_DOMAINS.values() for qid in qids)
    return [
        scope for scope, applicable in (
            ("assessed_activation", activation),
            ("assessed_depression", depression or not activation),
        ) if applicable
    ]


def scoped_rule_out_route(answers: dict[str, Any], scope: str, *, mood_route_version: str = EPISODE_REVIEW_ROUTE) -> list[str]:
    suffix = {"assessed_activation":"ACT","assessed_depression":"DEP","menstrual_pattern":"PM"}.get(scope)
    if suffix is None:
        raise ValueError("Unsupported causal scope: "+str(scope))
    extra = {"SUB01": ("SUB06",), "MED01": ("MED06", "MED07"), "MEDC01": ("MEDC07", "MEDC08", "MEDC09")}
    route = []
    for base in RULE_OUT_ORDER:
        instance = f"{base}_{suffix}"
        route.append(instance)
        if _answer_value(answers, instance) in {"YES", "UNSURE"}:
            if mood_route_version not in CAUSAL_TIMELINE_ROUTES:
                route.extend(f"{qid}_{suffix}" for qid in (*RULE_OUT_FOLLOWUPS[base], *extra[base]))
                continue
            if base == "SUB01":
                followups = ["SUB05", "SUB02", "SUB03", "SUB04"]
                if _answer_value(answers, f"SUB04_{suffix}") in {"RESOLVED", "IMPROVED", "UNCHANGED", "WORSE"}:
                    followups.append("SUB06")
            elif base == "MED01":
                # Exactly one onset question; never infer BEFORE from a NO.
                followups = ["MED05", "MED07", "MED03", "MED04"]
                if _answer_value(answers, f"MED03_{suffix}") in {"RESOLVED", "IMPROVED", "UNCHANGED", "WORSE"}:
                    followups.append("MED06")
            else:
                followups = ["MEDC06", "MEDC02", "MEDC03", "MEDC07", "MEDC10"]
                if _answer_value(answers, f"MEDC10_{suffix}") == "YES":
                    followups.append("MEDC04")
                followups.append("MEDC11")
                if _answer_value(answers, f"MEDC11_{suffix}") == "YES":
                    followups.append("MEDC08")
                followups.extend(("MEDC05", "MEDC09"))
            route.extend(f"{qid}_{suffix}" for qid in followups)
    return route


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


def psychosis_route(answers: dict[str, Any], *, episode_review: bool = False) -> tuple[str, ...]:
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
        or (episode_review and _answer_value(answers, "P06") in {"PRESENT", "UNCERTAIN"})
    ):
        if not activation_confirmed or is_answered(answers, "P02"):
            route.append("P02")
        route.append("P03")
        if episode_review and any(
            _answer_value(answers, qid) == "PRESENT" for qids in MDE_DOMAINS.values() for qid in qids
        ):
            route.append("P06")
    if _answer_value(answers, "P03") == "YES":
        route.append("P05")
    return tuple(route)


def mvp_required_ids(
    answers: dict[str, Any],
    *,
    safety_only: bool = False,
    mood_route_version: str = LEGACY_MOOD_ROUTE,
    assessment_config: dict | None = None,
) -> list[str]:
    return list(mvp_route(answers, safety_only=safety_only, mood_route_version=mood_route_version, assessment_config=assessment_config))


def next_mvp_question(
    answers: dict[str, Any],
    *,
    safety_only: bool = False,
    mood_route_version: str = LEGACY_MOOD_ROUTE,
    assessment_config: dict | None = None,
) -> str | None:
    """
    Exactly one next QuestionSpec id. None means the MVP route is complete.
    """

    for qid in mvp_route(answers, safety_only=safety_only, mood_route_version=mood_route_version, assessment_config=assessment_config):
        if not is_answered(answers, qid, mood_route_version=mood_route_version, assessment_config=assessment_config):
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
        *LIFETIME_MANIA_QUESTIONS,
        "B29",
        *SAFETY_ALL_IDS,
        *RULE_OUT_ORDER,
        *PSYCHOSIS_QUESTIONS,
        *SCOPED_RULE_OUT_QUESTIONS,
        *EPISODE_END_QUESTIONS,
        *ANXIOUS_QUESTIONS,
        *MIXED_QUESTIONS,
        *MDD_COURSE_QUESTIONS,
        "F08",
        *DETAIL_QUESTIONS,
        *CONTEXT_SPECIFIER_QUESTIONS,
        *PREMENSTRUAL_QUESTIONS,
        *MENSTRUAL_SYMPTOM_QUESTIONS,
        *MENSTRUAL_COMPARISON_QUESTIONS,
        "PDD01",
        "PDD02",
        "PDD03",
        "PDD04",
        "AGE01",
        "RC01", "E06",
        "MEL01", "MEL02", "MEL03",
        "AT01", "AT04", "AT05",
        "CAT01", "CAT02", "CAT03", "CAT04",
        "ST01", "ST02", "ST03", "ST04",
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
        if qid not in INVENTORY_BY_ID and MVP_QUESTIONS[qid].metadata.get("base_question_id") not in INVENTORY_BY_ID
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
                AnswerKind.RECOVERY_INTERVAL,
                AnswerKind.PDD_COURSE,
            }
            and not spec.allowed_values
        ):
            raise RuntimeError(
                f"{qid} requires allowed_values for "
                f"answer_kind={spec.answer_kind.value}"
            )


_validate_registry()
