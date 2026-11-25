"""DSM-aligned Mood MVP diagnostic rules (provisional screening only)."""

from __future__ import annotations

from typing import Any

from .causality import SOURCES, evaluate_exclusions, effective_reviews, evidence_hash
from .comorbidity_rules import comorbidity_bundle, comorbidity_labels_met
from .psychosis import evaluate_psychosis_timing

ASSESSMENT_VERSION = "comorbidity-modules-1"

from .mood_mvp_questions import (
    ACTIVATION_ASSOCIATED_DOMAINS,
    MDE_DOMAINS,
    MVP_QUESTIONS,
    KNOWN_QUESTIONS,
    get_question_spec,
    opens_bipolar_block,
)

_ESTABLISHED_MOOD = frozenset(
    {"MDD", "Bipolar I", "Bipolar II", "Bipolar I longitudinal"}
)
# Mood outcomes that do not outrank a met comorbidity primary.
_SOFT_MOOD_FOR_COMORBID = frozenset({
    "None",
    "Criteria not established",
    "Incomplete assessment",
})


def features_from_answers(answers: dict[str, Any]) -> dict[str, Any]:
    """
    Map session answers (keyed by question id) to clinical feature → value.

    Accepts either:
      {"D01": {"value": "PRESENT", "feature": "depressed_mood"}, ...}
    or already-flat feature maps:
      {"depressed_mood": "PRESENT", ...}
    """

    out: dict[str, Any] = {}
    for key, payload in (answers or {}).items():
        if isinstance(payload, dict):
            # Question identity is authoritative, including the corrected
            # D16/D17 psychomotor mapping on older saved records. Read a
            # canonical view; do not rewrite the original hashed evidence.
            feature = KNOWN_QUESTIONS[key].feature if key in KNOWN_QUESTIONS else payload.get("feature")
            if not feature:
                # Already a flat map entry mistakenly nested, or unknown id.
                feature = key if key not in MVP_QUESTIONS else None
            if not feature:
                continue
            value = payload.get("value")
        else:
            # Flat feature → value, or bare qid → value
            if key in KNOWN_QUESTIONS:
                feature = KNOWN_QUESTIONS[key].feature
            else:
                feature = key
            value = payload
        if value in (None, "", "unknown"):
            continue
        out[feature] = value
    return out


def _as_int_days(value: Any) -> int:
    if value is None or value == "":
        return 0
    if isinstance(value, str) and value.strip().upper() in {"UNSURE", "UNKNOWN", "NULL", "NONE"}:
        return 0
    try:
        return max(0, int(float(str(value).strip())))
    except (TypeError, ValueError):
        return 0


def _domain_present(features: dict[str, Any], qids: tuple[str, ...]) -> bool:
    """A multi-question domain is present if any of its items is PRESENT."""
    for qid in qids:
        feat = get_question_spec(qid).feature
        if features.get(feat) == "PRESENT":
            return True
    return False


def count_mde_domains(features: dict[str, Any]) -> int:
    return sum(
        1
        for qids in MDE_DOMAINS.values()
        if _domain_present(features, qids)
    )


def count_activation_associated(features: dict[str, Any]) -> int:
    return sum(
        1
        for qids in ACTIVATION_ASSOCIATED_DOMAINS.values()
        if _domain_present(features, qids)
    )


def _possible_domain_count(features: dict[str, Any], domains: dict[str, tuple[str, ...]]) -> int:
    """Upper bound without converting unasked/uncertain findings to negatives."""
    return sum(
        any(_symptom_state(features.get(get_question_spec(qid).feature)) != "absent" for qid in qids)
        for qids in domains.values()
    )


# Multi-state statuses used by the diagnostic decision table.
# Episode: met | subthreshold | not_met | candidate | unknown_incomplete
# Exclusions: cleared | likely_causal | unsure | unknown


def _feature_present(features: dict[str, Any], feature: str) -> bool:
    return feature in features and features.get(feature) not in (None, "", "unknown")


def _symptom_state(value: Any) -> str:
    """A confirmed negative must be explicit; unknown values never imply absence."""
    if value is None:
        return "not_assessed"
    if not isinstance(value, str):
        return "uncertain"
    if value.strip().upper() in {"", "UNKNOWN", "NOT_ASKED", "NOT_ASSESSED"}:
        return "not_assessed"
    return {"PRESENT": "present", "ABSENT": "absent"}.get(value, "uncertain")


_ACTIVATION_SEVERITY_ITEMS = (
    ("B20", "activation_marked_impairment", "Marked impairment"),
    ("B21", "activation_hospitalization", "Hospitalization"),
    ("B22", "activation_psychosis", "Psychosis"),
)


def _activation_severity(features: dict[str, Any]) -> dict[str, Any]:
    findings = {
        qid: _symptom_state(features.get(feature))
        for qid, feature, _ in _ACTIVATION_SEVERITY_ITEMS
    }
    states = findings.values()
    state = (
        "present" if "present" in states
        else "absent" if all(value == "absent" for value in states)
        else "uncertain" if "uncertain" in states
        else "not_assessed"
    )
    return {"state": state, "findings": findings}


def _tri_state(features: dict[str, Any], feature: str) -> str | None:
    """Normalize YES/NO/UNSURE; None if unanswered."""
    if not _feature_present(features, feature):
        return None
    raw = str(features.get(feature)).strip().upper()
    if raw in {"YES", "NO", "UNSURE"}:
        return raw
    return raw or None


def _period_timing(features: dict[str, Any], feature: str) -> str:
    raw = _tri_state(features, feature)
    return {"CURRENT": "current", "PAST": "historical", None: "not_assessed"}.get(raw, "uncertain")


def exclusion_gate_criteria(features: dict[str, Any], causality_reviews: dict[str, Any] | None = None) -> dict[str, Any]:
    """Exposure is not cause. Only a valid clinician review can block on likely causation."""
    return evaluate_exclusions(features, causality_reviews)


def mde_gate_criteria(features: dict[str, Any], causality_reviews: dict[str, Any] | None = None) -> dict[str, Any]:
    """Breakdown of Major Depressive Episode criteria (for packet / debug)."""
    domain_count = count_mde_domains(features)
    possible_domains = _possible_domain_count(features, MDE_DOMAINS)
    count_unresolved = domain_count < 5 <= possible_domains
    depressed = features.get("depressed_mood") == "PRESENT"
    anhedonia = features.get("anhedonia") == "PRESENT"
    core = depressed or anhedonia
    same_period_raw = _tri_state(features, "depressive_symptoms_same_period")
    same_period = same_period_raw == "YES"
    two_weeks = features.get("depressive_episode_two_weeks") == "YES"
    # D20 refers to this depressive period. M03 describes a generic current
    # change and cannot establish duration for a potentially different period.
    duration_raw = _tri_state(features, "depressive_episode_two_weeks")
    duration_answered = duration_raw in {"YES", "NO"}
    func = features.get("functional_impairment")
    impairment_answered = func in {"NONE_OR_MINIMAL", "CLEAR_BUT_MANAGEABLE", "MAJOR_DISRUPTION"}
    impairment = func in {"CLEAR_BUT_MANAGEABLE", "MAJOR_DISRUPTION"}
    exclusions = evaluate_exclusions(features, causality_reviews, scope="assessed_depression")
    excluded = exclusions["rule_out_excluded"]

    symptom_met = (
        domain_count >= 5
        and core
        and same_period
        and two_weeks
        and impairment
    )
    # Backward compatible: evaluate_* still requires exclusions cleared of YES.
    met = symptom_met and not excluded

    # Completeness of the MDE decision inputs (not the full interview).
    critical_missing = count_unresolved or (
        not core and possible_domains >= 5
        and any(_symptom_state(features.get(feature)) in {"uncertain", "not_assessed"} for feature in ("depressed_mood", "anhedonia"))
    )
    gates_incomplete = (
        same_period_raw not in {"YES", "NO"}
        or not duration_answered
        or not impairment_answered
    )

    if symptom_met:
        status = "met"
    elif count_unresolved or critical_missing:
        status = "unknown_incomplete"
    elif core and 2 <= domain_count <= 4 and not gates_incomplete:
        status = "subthreshold"
    elif (
        core
        and domain_count >= 5
        and not gates_incomplete
        and (not same_period or not two_weeks or not impairment)
    ):
        # Full symptom count but a answered gate fails.
        status = "subthreshold"
    elif critical_missing or (core and gates_incomplete) or (
        domain_count > 0 and gates_incomplete
    ):
        status = "unknown_incomplete"
    elif not core and domain_count == 0 and not gates_incomplete:
        status = "not_met"
    elif not core and domain_count < 5 and not gates_incomplete:
        status = "not_met"
    else:
        status = "unknown_incomplete"

    return {
        "met": met,
        "symptom_met": symptom_met,
        "status": status,
        "domain_count": domain_count,
        "required_domain_count": 5,
        "possible_domain_count": possible_domains,
        "count_unresolved": count_unresolved,
        "depressed_mood_or_anhedonia": core,
        "same_period": same_period,
        "duration_two_weeks": two_weeks,
        "impairment": impairment,
        "rule_out_excluded": excluded,
        "exclusion_status": exclusions["status"],
        "exclusions": exclusions,
        "timing": _period_timing(features, "depressive_period_timing"),
    }


def evaluate_major_depressive_episode(answers: dict[str, Any]) -> bool:
    """
    MDE (DSM-aligned screening):
    - ≥5 symptom domains (appetite/weight and psychomotor each count once)
    - depressed mood and/or anhedonia
    - symptoms in the same period (D19 YES)
    - ≥14 days for the assessed depressive period (D20 YES)
    - clinically significant functional impairment (F07 not NONE_OR_MINIMAL/UNCERTAIN)
    - no strong substance / medication / medical exclusion (gate YES)
    """
    features = features_from_answers(answers)
    return bool(mde_gate_criteria(features)["met"])


def _activation_core(features: dict[str, Any]) -> tuple[bool, bool, bool]:
    elevated = features.get("elevated_or_expansive_mood") == "PRESENT"
    irritable = features.get("irritable_mood") == "PRESENT"
    increased_energy = features.get("increased_energy_or_activity") == "PRESENT"
    return elevated, irritable, increased_energy


def _assoc_threshold_met(features: dict[str, Any], elevated: bool, irritable: bool) -> bool:
    assoc_count = count_activation_associated(features)
    # Irritable-only mood needs ≥4 associated; elevated (± irritable) needs ≥3.
    need = 4 if (irritable and not elevated) else 3
    return assoc_count >= need


def _activation_block_state(features: dict[str, Any]) -> str:
    """
    B01 lifetime activation gate framing for mania/hypomania status.

    Returns: closed | open | unknown
    """
    raw = features.get("lifetime_activation_history")
    if raw in (None, "", "unknown"):
        return "unknown"
    value = str(raw).strip().upper()
    if value == "NO":
        return "closed"
    if opens_bipolar_block(value):
        return "open"
    return "unknown"


def _activation_assessment_incomplete(features: dict[str, Any]) -> bool:
    """Key activation inputs that are unasked or explicitly uncertain."""
    if _activation_block_state(features) != "open":
        return False
    if any(state in {"uncertain", "not_assessed"} for state in _activation_severity(features)["findings"].values()):
        return True
    needed = (
        "activation_duration_days",
        "elevated_or_expansive_mood",
        "irritable_mood",
        "increased_energy_or_activity",
        "activation_baseline_change",
        "activation_marked_impairment",
        "activation_hospitalization",
        "activation_psychosis",
    )
    return any(not _feature_present(features, f) or features.get(f) in {"UNCERTAIN", "UNSURE"} for f in needed)


def _activation_evidence_scope(features: dict[str, Any]) -> dict[str, Any]:
    """Per-question scope replaces a global B24 gate for new interviews.

    Preserve an older patient's explicit contradictory/uncertain clustering
    statement as a review gap; retiring the question cannot erase that evidence.
    No missing or synthetic B24 answer is required for new/legacy inputs.
    """
    legacy = _tri_state(features, "activation_symptoms_same_period")
    unresolved = legacy in {"NO", "UNSURE", "UNCERTAIN"}
    return {
        "evidence_scope": "legacy_clustering_needs_review" if unresolved else "selected_activation_period",
        "period_scope_resolved": not unresolved,
    }


def manic_gate_criteria(features: dict[str, Any]) -> dict[str, Any]:
    severity_findings = _activation_severity(features)
    elevated, irritable, increased_energy = _activation_core(features)
    core = (elevated or irritable) and increased_energy
    duration = _as_int_days(features.get("activation_duration_days"))
    hospitalized = features.get("activation_hospitalization") == "PRESENT"
    psychosis = features.get("activation_psychosis") == "PRESENT"
    # Supplied Bipolar I reference: hospitalization OR psychosis can satisfy
    # the duration gate even when seven days are not established. Neither
    # exception replaces mood/energy, symptom count, or baseline change.
    duration_exceptions = [] if duration >= 7 else [
        reason for reason, present in (
            ("hospitalization", hospitalized), ("psychosis", psychosis)
        ) if present
    ]
    duration_ok = duration >= 7 or bool(duration_exceptions)
    assoc_ok = _assoc_threshold_met(features, elevated, irritable) if core else False
    required_count = 4 if irritable and not elevated else 3
    possible_associated = _possible_domain_count(features, ACTIVATION_ASSOCIATED_DOMAINS)
    count_unresolved = core and not assoc_ok and count_activation_associated(features) < required_count <= possible_associated
    # Marked impairment is the activation-period item (B20), not F07.
    marked_impairment = features.get("activation_marked_impairment") == "PRESENT"
    severity = marked_impairment or hospitalized or psychosis
    # B04 is required independently of duration and severity exceptions.
    baseline_change = _tri_state(features, "activation_baseline_change")
    observable_change = baseline_change == "YES"
    period_scope = _activation_evidence_scope(features)
    met = bool(core and duration_ok and assoc_ok and severity and observable_change and period_scope["period_scope_resolved"])

    block = _activation_block_state(features)
    if block == "closed":
        status = "not_met"
    elif met:
        status = "met"
    elif block == "unknown":
        status = "unknown_incomplete"
    elif baseline_change not in {"YES", "NO"}:
        status = "unknown_incomplete"
    elif not observable_change:
        status = "not_met"
    elif not period_scope["period_scope_resolved"]:
        status = "unknown_incomplete"
    elif _activation_assessment_incomplete(features):
        status = "unknown_incomplete"
    elif core and severity and count_unresolved:
        status = "unknown_incomplete"
    elif core and assoc_ok and severity and not duration_ok:
        status = "candidate"
    elif core or duration > 0 or severity:
        # Enough negatives answered to reject full mania.
        status = "not_met" if not _activation_assessment_incomplete(features) else "unknown_incomplete"
    else:
        status = "not_met"

    return {
        "met": status == "met",
        "status": status,
        "core": core,
        "duration_days": duration,
        "duration_gate": duration_ok,
        "duration_exceptions": duration_exceptions,
        # Legacy field retains its original meaning; use duration_gate for
        # the complete rule, which now includes the psychosis exception.
        "duration_or_hospitalization": duration >= 7 or hospitalized,
        "associated_ok": assoc_ok,
        "associated_count": count_activation_associated(features),
        "required_associated_count": required_count,
        "possible_associated_count": possible_associated,
        "count_unresolved": count_unresolved,
        "severity": severity,
        "severity_state": severity_findings["state"],
        "severity_findings": severity_findings["findings"],
        "psychosis": psychosis,
        "baseline_change": baseline_change,
        "observable_change": observable_change,
        **period_scope,
        "timing": _period_timing(features, "activation_period_timing"),
    }


def evaluate_manic_episode(answers: dict[str, Any]) -> bool:
    """
    Manic episode (supplied Bipolar I reference; provisional screening):
    - (elevated/expansive OR irritable) AND increased energy/activity
    - duration ≥7 days OR hospitalization OR psychosis
    - ≥3 associated symptoms (≥4 if irritable only)
    - marked impairment (B20) OR hospitalization OR psychosis
    - explicit observable change from baseline (B04 YES)
    - each activation finding refers to the period selected at B03
    """
    features = features_from_answers(answers)
    return bool(manic_gate_criteria(features)["met"])


def hypomanic_gate_criteria(features: dict[str, Any]) -> dict[str, Any]:
    severity_findings = _activation_severity(features)
    elevated, irritable, increased_energy = _activation_core(features)
    core = (elevated or irritable) and increased_energy
    duration = _as_int_days(features.get("activation_duration_days"))
    duration_ok = duration >= 4
    # Observable change from usual self (B04).
    observable = features.get("activation_baseline_change") == "YES"
    assoc_ok = _assoc_threshold_met(features, elevated, irritable) if core else False
    required_count = 4 if irritable and not elevated else 3
    possible_associated = _possible_domain_count(features, ACTIVATION_ASSOCIATED_DOMAINS)
    count_unresolved = core and not assoc_ok and count_activation_associated(features) < required_count <= possible_associated
    hospitalized = features.get("activation_hospitalization") == "PRESENT"
    psychosis = features.get("activation_psychosis") == "PRESENT"
    marked_impairment = features.get("activation_marked_impairment") == "PRESENT"
    # Hypomania must NOT meet mania severity markers.
    mania_severity = hospitalized or psychosis or marked_impairment
    severity_absent = severity_findings["state"] == "absent"
    period_scope = _activation_evidence_scope(features)
    met = bool(core and duration_ok and observable and assoc_ok and severity_absent and period_scope["period_scope_resolved"])

    # This pattern calls for mania review; confirmed excluding severity never
    # makes it a candidate hypomanic episode.
    mania_review_candidate = bool(
        core and duration_ok and observable and assoc_ok and mania_severity and period_scope["period_scope_resolved"]
    )

    block = _activation_block_state(features)
    if block == "closed":
        status = "not_met"
    elif met:
        status = "met"
    elif block == "unknown":
        status = "unknown_incomplete"
    elif not period_scope["period_scope_resolved"]:
        status = "unknown_incomplete"
    elif mania_severity:
        status = "not_met"
    elif _activation_assessment_incomplete(features):
        status = "unknown_incomplete"
    elif core and observable and duration_ok and count_unresolved:
        status = "unknown_incomplete"
    else:
        status = "not_met"

    return {
        "met": status == "met",
        "status": status,
        "core": core,
        "duration_days": duration,
        "duration_ok": duration_ok,
        "observable_change": observable,
        "associated_ok": assoc_ok,
        "associated_count": count_activation_associated(features),
        "required_associated_count": required_count,
        "possible_associated_count": possible_associated,
        "count_unresolved": count_unresolved,
        "mania_severity_present": mania_severity,
        "mania_severity_absent": severity_absent,
        "severity_state": severity_findings["state"],
        "severity_findings": severity_findings["findings"],
        "candidate": False,
        "mania_review_candidate": mania_review_candidate,
        "excluded_by_mania_severity": mania_severity,
        "psychosis": psychosis,
        **period_scope,
        "timing": _period_timing(features, "activation_period_timing"),
    }


def evaluate_hypomanic_episode(answers: dict[str, Any]) -> bool:
    """
    Hypomanic episode (DSM-aligned screening):
    - same core mood + energy as mania
    - duration ≥4 days
    - observable change from baseline (B04 YES)
    - ≥3 associated (≥4 if irritable only)
    - no marked impairment, hospitalization, or psychosis
    """
    features = features_from_answers(answers)
    return bool(hypomanic_gate_criteria(features)["met"])


def bipolar_block_should_open(answers: dict[str, Any]) -> bool:
    """B01 gate: YES or UNSURE opens the bipolar question block."""
    features = features_from_answers(answers)
    raw = features.get("lifetime_activation_history")
    value = str(raw).strip().upper() if raw is not None else None
    return opens_bipolar_block(value)


# Stable primary keys → clinician-facing decision-table wording.
_ENGINE_RESULTS = {
    "MDD": "MDD direction",
    "Bipolar I": "Bipolar I direction",
    "Bipolar II": "Bipolar II direction",
    "Longitudinal review": (
        "Bipolar II not established; needs further longitudinal review"
    ),
    "Complete bipolar assessment": (
        "Do not finalize MDD; complete bipolar assessment"
    ),
    "Causality hold": (
        "Primary mood diagnosis held for clinician causality review"
    ),
    "Criteria not established": "Criteria not established",
    "Evaluate mania": "Hypomania rejected; evaluate mania",
    "Bipolar I longitudinal": "Bipolar I takes longitudinal precedence",
    "Incomplete assessment": "Incomplete assessment; show criteria met/missing",
    "None": "No mood episode established",
    "Safety triggered": "Safety triggered",
    "Safety urgent": "Safety urgent — interview stopped; clinician follow-up required",
    "GAD": "GAD direction",
    "Panic disorder": "Panic disorder direction",
    "PTSD": "PTSD direction",
    "Borderline PD": "Borderline personality pattern direction",
}


def _episode_bundle(features: dict[str, Any], causality_reviews: dict[str, Any] | None = None) -> dict[str, Any]:
    mde = mde_gate_criteria(features, causality_reviews)
    mania = manic_gate_criteria(features)
    hypomania = hypomanic_gate_criteria(features)
    exclusions = exclusion_gate_criteria(features, causality_reviews)
    return {
        "mde": mde,
        "mania": mania,
        "hypomania": hypomania,
        "exclusions": exclusions,
        "lifetime_mania": _lifetime_mania_status(features, mania),
    }


def _lifetime_mania_status(features: dict[str, Any], mania: dict[str, Any]) -> str:
    """One assessed period cannot clear an unassessed lifetime history."""
    if _activation_block_state(features) == "closed":
        return "not_met"
    if mania.get("status") == "met":
        return "met"
    if (
        mania.get("status") == "not_met"
        and mania.get("period_scope_resolved")
        and features.get("other_activation_periods") == "NO"
    ):
        return "not_met"
    return "unknown_incomplete"


def _assessed_periods(features: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    mania, mde = bundle["mania"], bundle["mde"]
    activation_timing = _period_timing(features, "activation_period_timing")
    depression_timing = _period_timing(features, "depressive_period_timing")
    raw_psychosis = features.get("activation_psychosis")
    psychosis = {
        "PRESENT": "present", "ABSENT": "absent", "UNCERTAIN": "uncertain",
    }.get(raw_psychosis, "not_assessed")
    current_activation_assessed = (
        activation_timing == "current" and mania.get("period_scope_resolved")
    )
    other = _tri_state(features, "other_activation_periods")
    return {
        "activation_timing": activation_timing,
        "activation_evidence_scope": mania.get("evidence_scope"),
        "depression_timing": depression_timing,
        "current_mde_status": mde["status"] if depression_timing == "current" else "not_assessed",
        "activation_psychosis": psychosis,
        "current_activation_psychosis": psychosis if current_activation_assessed else "not_assessed",
        # A negative activation answer does not assess psychosis in depression.
        "current_psychosis_scope": "assessed activation only" if current_activation_assessed else "not_assessed",
        "other_activation_periods": other,
        "history_review_required": (
            _activation_block_state(features) == "open" and other != "NO"
        ),
        "lifetime_mania_status": bundle["lifetime_mania"],
    }


def mood_route_is_complete(answers: dict[str, Any]) -> bool:
    """
    True when every Mood MVP route item for this answer set has a stored value.

    Only applies to question-id answer payloads (session shape). Flat feature
    maps used in unit tests return False so Incomplete assessment can still be
    asserted on partial feature fixtures.
    """
    from karma.mood_mvp_questions import is_answered, mvp_required_ids

    if not answers:
        return False
    has_qid_payload = any(
        isinstance(v, dict) and "value" in v for v in answers.values()
    )
    if not has_qid_payload:
        return False
    required = mvp_required_ids(answers)
    return bool(required) and all(is_answered(answers, qid) for qid in required)


def _resolve_incomplete_when_route_complete(bundle: dict[str, Any]) -> list[str]:
    """
    Map completed turns to an actionable result without clearing unassessed
    lifetime activation history. A completed route can still require review.
    """
    mde = bundle["mde"]
    mania = bundle["mania"]
    hypo = bundle["hypomania"]
    excl = bundle["exclusions"]
    mde_status = mde.get("status")
    excl_status = excl.get("status")
    mde_symptom = bool(mde.get("symptom_met"))
    has_mania = mania.get("status") == "met"
    has_hypo = hypo.get("status") == "met"
    bipolar_cleared = bundle["lifetime_mania"] == "not_met" and hypo.get("status") == "not_met"

    if mde_symptom and bipolar_cleared and mde["exclusions"]["scope"] != mde["exclusions"]["evidence_scope"]:
        return ["Causality hold"]

    if excl_status == "likely_causal":
        return ["Causality hold"]
    if excl_status == "unsure" and (mde_symptom or has_mania or has_hypo):
        return ["Causality hold"]
    if mde_symptom and bipolar_cleared and excl_status == "cleared":
        return ["MDD"]
    if (
        mde_status == "subthreshold"
        and bipolar_cleared
        and excl_status in {"cleared", "unsure", "unknown"}
    ):
        return ["Criteria not established"]
    if has_mania:
        return ["Bipolar I"]
    if bundle["lifetime_mania"] == "unknown_incomplete":
        return ["Complete bipolar assessment"]
    if hypo.get("status") == "unknown_incomplete":
        return ["Complete bipolar assessment"]
    if has_hypo and mde_symptom:
        return ["Bipolar II"]
    if has_hypo:
        return ["Longitudinal review"]
    if mde_status == "unknown_incomplete":
        return ["Incomplete assessment"]
    if excl_status == "unsure":
        return ["Criteria not established"]
    return ["None"]


def _merge_comorbidity_labels(
    answers: dict[str, Any],
    mood_labels: list[str],
) -> list[str]:
    """Attach met comorbidity labels; promote when mood is soft/none."""
    features = features_from_answers(answers)
    comorbid = comorbidity_labels_met(features)
    if not comorbid:
        return list(mood_labels)
    primary = mood_labels[0] if mood_labels else "None"
    if primary in _ESTABLISHED_MOOD:
        return [primary, *[c for c in comorbid if c != primary]]
    if primary in _SOFT_MOOD_FOR_COMORBID:
        return list(comorbid)
    # Holds / incomplete / evaluate-mania keep mood precedence.
    return list(mood_labels)


def determine_diagnosis(answers: dict[str, Any], causality_reviews: dict[str, Any] | None = None) -> list[str]:
    """
    Provisional screening labels from the diagnostic decision table.

    Priority (highest first):
      1. Causality hold for clinician-adjudicated likely cause (not exposure alone)
      2. Psychosis during activation → reject hypomania; evaluate mania
      3. Mania met → Bipolar I (longitudinal precedence if hypomania also)
      4. Unassessed lifetime activation history → complete bipolar assessment
      5. Hypomania + MDE with mania excluded → Bipolar II
      5. Hypomania without MDE → longitudinal review
      6. MDE met + bipolar unknown → complete bipolar assessment
      7. MDE met + bipolar cleared negative → MDD
      8. Subthreshold MDE → criteria not established
      9. Incomplete poles / unanswered exclusions → incomplete assessment
         (only while the Mood MVP route is not yet 100% answered)
      10. Else → None

    When the route is fully answered, Incomplete assessment is remapped to a
    final label (Criteria not established / Causality hold / None / …).

    Met GAD / panic / PTSD / BPD labels append after an established mood
    primary, or become primary when mood is None / criteria not established.
    """
    return _merge_comorbidity_labels(
        answers, _determine_mood_diagnosis(answers, causality_reviews)
    )


def _determine_mood_diagnosis(answers: dict[str, Any], causality_reviews: dict[str, Any] | None = None) -> list[str]:
    features = features_from_answers(answers)
    bundle = _episode_bundle(features, effective_reviews(answers, causality_reviews))
    mde = bundle["mde"]
    mania = bundle["mania"]
    hypo = bundle["hypomania"]
    excl = bundle["exclusions"]

    mde_status = mde["status"]
    mania_status = mania["status"]
    hypo_status = hypo["status"]
    excl_status = excl["status"]

    mde_symptom = bool(mde.get("symptom_met"))
    has_mania = mania_status == "met"
    has_hypo = hypo_status == "met"
    route_complete = mood_route_is_complete(answers)

    # A likely-cause hold requires a valid clinician adjudication.
    if excl_status == "likely_causal":
        return ["Causality hold"]

    # Row 8 — psychosis during activated episode + hypomania candidate.
    if (
        not has_mania
        and hypo.get("psychosis")
        and (hypo_status == "candidate" or hypo.get("mania_review_candidate"))
    ):
        return ["Evaluate mania"]
    if (
        not has_mania
        and mania_status == "candidate"
        and mania.get("psychosis")
        and hypo_status in {"candidate", "not_met"}
    ):
        return ["Evaluate mania"]

    # Row 2 / 9 — mania met → Bipolar I.
    # Longitudinal precedence: mania outranks hypomania/BP-II (checked before those rows).
    # When hypomania is also fully met in the same feature map (future multi-episode),
    # surface the explicit longitudinal wording; severity-blocked "candidate" alone is
    # the same manic episode, not a separate historical hypomania.
    if has_mania:
        if has_hypo:
            return ["Bipolar I longitudinal"]
        return ["Bipolar I"]

    # A failed assessment of one period cannot exclude mania in other periods.
    # Keep this review outcome even when every interview question was answered.
    if bundle["lifetime_mania"] == "unknown_incomplete":
        if _activation_block_state(features) == "open":
            return ["Complete bipolar assessment"]

    # Row 3 — BP-II.
    if has_hypo and mde_symptom:
        return ["Bipolar II"]

    # Row 4 — hypomania without MDE.
    if has_hypo and mde_status in {"not_met", "subthreshold", "unknown_incomplete"}:
        return ["Longitudinal review"]

    bipolar_unknown = (
        mania_status == "unknown_incomplete"
        or hypo_status == "unknown_incomplete"
    )
    bipolar_cleared_negative = bundle["lifetime_mania"] == "not_met" and hypo_status == "not_met"

    # Row 5 — do not finalize MDD while bipolar assessment incomplete.
    if mde_symptom and bipolar_unknown:
        if route_complete:
            return _resolve_incomplete_when_route_complete(bundle)
        return ["Complete bipolar assessment"]

    # The health interview may have covered activation even when that selected
    # period did not qualify as mania/hypomania. It cannot clear depression.
    # A completed interview still needs a depression-specific causal review.
    if mde_symptom and bipolar_cleared_negative and mde["exclusions"]["scope"] != mde["exclusions"]["evidence_scope"]:
        return ["Causality hold"]

    # Answered UNSURE on exclusions = finished screen, not Incomplete assessment.
    # Hold primary mood labels for clinician review when an episode is otherwise in play.
    if excl_status == "unsure" and (mde_symptom or has_mania or has_hypo):
        return ["Causality hold"]

    # Unanswered exclusions (not yet asked) while MDE otherwise looks met.
    if excl_status == "unknown" and mde_symptom and bipolar_cleared_negative:
        if route_complete:
            return _resolve_incomplete_when_route_complete(bundle)
        return ["Incomplete assessment"]

    # Row 1 — MDD.
    if mde_symptom and bipolar_cleared_negative and excl_status == "cleared":
        return ["MDD"]

    # Row 7 — subthreshold MDE (cleared or answered-unsure exclusions).
    if (
        mde_status == "subthreshold"
        and bipolar_cleared_negative
        and excl_status in {"cleared", "unsure"}
    ):
        return ["Criteria not established"]

    # Row 10 — Incomplete assessment only while the route still has unanswered items.
    if (
        mde_status == "unknown_incomplete"
        or bipolar_unknown
        or excl_status == "unknown"
    ):
        if route_complete:
            return _resolve_incomplete_when_route_complete(bundle)
        return ["Incomplete assessment"]

    return ["None"]


def build_diagnosis_report(answers: dict[str, Any], causality_reviews: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    Full provisional report for the clinician packet / session state.
    """
    features = features_from_answers(answers)
    bundle = _episode_bundle(features, effective_reviews(answers, causality_reviews))
    mde = bundle["mde"]
    mania = bundle["mania"]
    hypomania = bundle["hypomania"]
    exclusions = bundle["exclusions"]
    psychosis_timing = evaluate_psychosis_timing(features)
    depression_missing = (
        mde["exclusions"]["missing_information"]
        if mde["symptom_met"] and mde["exclusions"]["scope"] != exclusions["scope"]
        else []
    )
    clinical_missing = [
        f"{label} during assessed activation ({qid}) not assessed or uncertain; do not infer absence"
        for qid, feature, label in _ACTIVATION_SEVERITY_ITEMS
        if bipolar_block_should_open(features) and mania["severity_findings"][qid] in {"uncertain", "not_assessed"}
    ]
    if bipolar_block_should_open(features) and not mania["period_scope_resolved"]:
        clinical_missing.append("Historical clustering answer (retired B24) conflicts with or leaves the selected-period timeline uncertain; clinician review required, without re-asking B24")
    if bipolar_block_should_open(features) and (mania.get("count_unresolved") or hypomania.get("count_unresolved")):
        clinical_missing.append(f"Associated activation symptom count remains uncertain ({mania['associated_count']} confirmed, up to {mania['possible_associated_count']} possible); clarify unknown features before excluding the episode")
    if mde.get("status") == "unknown_incomplete":
        if mde.get("count_unresolved"):
            clinical_missing.append(f"Depressive domain count remains uncertain ({mde['domain_count']} confirmed, up to {mde['possible_domain_count']} possible); unknown domains are not negative")
        if not mde.get("depressed_mood_or_anhedonia") and any(_symptom_state(features.get(feature)) in {"uncertain", "not_assessed"} for feature in ("depressed_mood", "anhedonia")):
            clinical_missing.append("Depressive core symptom gate (D01/D02) not established; clarify uncertain mood/anhedonia findings")
        for qid, feature, known in (
            ("D19", "depressive_symptoms_same_period", {"YES", "NO"}),
            ("D20", "depressive_episode_two_weeks", {"YES", "NO"}),
            ("F07", "functional_impairment", {"NONE_OR_MINIMAL", "CLEAR_BUT_MANAGEABLE", "MAJOR_DISRUPTION"}),
        ):
            if features.get(feature) not in known:
                clinical_missing.append(f"Depressive criterion {qid} not assessed or uncertain; further review required")
    # Pass original answers (not flattened features) so route-completeness
    # can suppress Incomplete assessment after 100% coverage.
    labels = determine_diagnosis(answers, causality_reviews)
    primary = labels[0] if labels else "None"
    comorbid = comorbidity_bundle(features)
    comorbid_met = [lab for lab in labels if lab in {"GAD", "Panic disorder", "PTSD", "Borderline PD"}]
    # Map longitudinal BP-I variant to the stable Bipolar I primary for session storage
    # while preserving the decision-table engine_result wording.
    storage_primary = "Bipolar I" if primary == "Bipolar I longitudinal" else primary
    engine_result = _ENGINE_RESULTS.get(primary, primary)
    _COMORBID_KEYS = {"GAD", "Panic disorder", "PTSD", "Borderline PD"}
    if exclusions["blocks_primary_mood_diagnosis"]:
        assessment_status = "PRIMARY_BIPOLAR_DIAGNOSIS_BLOCKED_BY_CAUSAL_ALTERNATIVE" if mania["met"] else "CAUSALITY_REVIEW_REQUIRED"
    elif primary in {"Bipolar I", "Bipolar I longitudinal", "Bipolar II", "MDD"} | _COMORBID_KEYS:
        assessment_status = (
            "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS" if exclusions["unresolved"] or psychosis_timing["missing_information"]
            else "PROVISIONAL_WITH_PSYCHOSIS_DIFFERENTIAL" if psychosis_timing["outside_mood_state"] == "present"
            else "PROVISIONAL_DIAGNOSIS"
        )
    else:
        assessment_status = "CAUSALITY_REVIEW_REQUIRED" if primary == "Causality hold" else "INSUFFICIENT_EVIDENCE"
    return {
        "primary": storage_primary,
        "assessment_version": ASSESSMENT_VERSION,
        "assessment_status": assessment_status,
        "assessment_status_label": {
            "PROVISIONAL_DIAGNOSIS": "Provisional diagnosis — assessed-period exclusion screens/review cleared",
            "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS": "Provisional — exclusions unresolved",
            "PROVISIONAL_WITH_PSYCHOSIS_DIFFERENTIAL": "Provisional — psychosis outside mood episodes requires clinician differential review",
            "PRIMARY_BIPOLAR_DIAGNOSIS_BLOCKED_BY_CAUSAL_ALTERNATIVE": "Primary bipolar diagnosis held — clinician judged a causal alternative likely",
            "CAUSALITY_REVIEW_REQUIRED": "Causality review required",
            "INSUFFICIENT_EVIDENCE": "Insufficient evidence",
        }[assessment_status],
        "missing_information": list(exclusions["missing_information"]) + depression_missing + clinical_missing + psychosis_timing["missing_information"],
        "psychosis_timing": psychosis_timing,
        "differential": psychosis_timing["differential"],
        "contradictory_evidence": psychosis_timing["contradictory_evidence"],
        "causality_evidence_hash": evidence_hash(answers),
        "labels": [storage_primary] if storage_primary == "Bipolar I" and primary == "Bipolar I longitudinal" else labels,
        "comorbid": comorbid_met,
        "engine_result": engine_result,
        "engine_key": primary,
        "provisional": True,
        "disclaimer": (
            "Provisional screening result from the Mood MVP rule engine. "
            "Not a clinical diagnosis — clinician verification required."
        ),
        "bipolar_block_open": bipolar_block_should_open(features),
        "route_complete": mood_route_is_complete(answers),
        "features": features,
        "episode_context": _assessed_periods(features, bundle),
        "statuses": {
            "mde": mde.get("status"),
            "mania": mania.get("status"),
            "hypomania": hypomania.get("status"),
            "exclusions": exclusions.get("status"),
            "lifetime_mania": bundle["lifetime_mania"],
            "psychosis_outside_mood": psychosis_timing["outside_mood_state"],
            "gad": comorbid["gad"].get("status"),
            "panic": comorbid["panic"].get("status"),
            "ptsd": comorbid["ptsd"].get("status"),
            "bpd": comorbid["bpd"].get("status"),
        },
        "criteria": {
            "major_depressive_episode": mde,
            "manic_episode": mania,
            "hypomanic_episode": hypomania,
            "exclusions": exclusions,
            "psychosis_timing": psychosis_timing,
            "gad": comorbid["gad"],
            "panic_disorder": comorbid["panic"],
            "ptsd": comorbid["ptsd"],
            "borderline_pd": comorbid["bpd"],
        },
    }


# Human-readable labels for clinician CDS checklist rows.
_MDE_DOMAIN_LABELS = {
    "depressed_mood": "Depressed mood",
    "anhedonia": "Anhedonia / loss of interest",
    "energy": "Low energy / fatigue",
    "sleep": "Sleep change",
    "appetite_or_weight": "Appetite or weight change",
    "concentration": "Concentration / indecision",
    "worthlessness_or_guilt": "Worthlessness or guilt",
    "psychomotor": "Psychomotor change",
    "death_or_suicidality": "Thoughts of death / self-harm",
}

_ACTIVATION_DOMAIN_LABELS = {
    "decreased_need_for_sleep": "Decreased need for sleep",
    "grandiosity": "Grandiosity",
    "speech": "Increased / pressured speech",
    "racing_thoughts": "Racing thoughts / flight of ideas",
    "distractibility": "Distractibility",
    "goal_directed_activity": "Increased goal-directed activity",
    "risky_behavior": "Risky / high-consequence activity",
}

_DIRECTION_LABELS = {
    "MDD": "Major Depressive Disorder",
    "Bipolar I": "Bipolar I Disorder",
    "Bipolar II": "Bipolar II Disorder",
    "Bipolar I longitudinal": "Bipolar I takes longitudinal precedence",
    "Longitudinal review": (
        "Bipolar II not established; needs further longitudinal review"
    ),
    "Complete bipolar assessment": (
        "Do not finalize MDD; complete bipolar assessment"
    ),
    "Causality hold": (
        "Primary mood diagnosis held for clinician causality review"
    ),
    "Criteria not established": "Criteria not established",
    "Evaluate mania": "Hypomania rejected; evaluate mania",
    "Incomplete assessment": "Incomplete assessment; show criteria met/missing",
    "None": "No mood episode established",
    "Safety triggered": "Safety triggered",
    "Safety urgent": "Safety urgent — interview stopped; clinician follow-up required",
    "GAD": "Generalized Anxiety Disorder",
    "Panic disorder": "Panic Disorder",
    "PTSD": "Post-Traumatic Stress Disorder",
    "Borderline PD": "Borderline Personality Disorder (provisional)",
}

_FUNCTION_LABELS = {
    "NONE_OR_MINIMAL": "minimal / none",
    "CLEAR_BUT_MANAGEABLE": "moderate (manageable)",
    "MAJOR_DISRUPTION": "major disruption",
    "UNCERTAIN": "uncertain",
}


def _present(features: dict[str, Any], feature: str) -> bool:
    return features.get(feature) == "PRESENT"


def _feature_label(feature: str) -> str:
    if feature == "psychomotor_retardation":
        return "Psychomotor slowing / retardation"
    if feature == "psychomotor_agitation":
        return "Psychomotor agitation / restlessness"
    for domains, labels in ((MDE_DOMAINS, _MDE_DOMAIN_LABELS), (ACTIVATION_ASSOCIATED_DOMAINS, _ACTIVATION_DOMAIN_LABELS)):
        for domain, qids in domains.items():
            if any(get_question_spec(qid).feature == feature for qid in qids):
                return labels[domain]
    return feature.replace("_", " ").capitalize()


def _status_row(ok: bool, text: str, *, state: str | None = None) -> dict[str, Any]:
    row = {"ok": bool(ok), "text": text}
    if state is not None:
        row["state"] = state
    return row


def _payload_quote(payload: dict[str, Any]) -> str:
    return (payload.get("evidence") or payload.get("raw") or "").strip()


def _evidence_entries(answers: dict[str, Any], limit: int = 50) -> list[dict[str, Any]]:
    """Prefer answers that carry a verbatim evidence quote (or raw reply)."""
    out: list[dict[str, Any]] = []
    for qid, payload in (answers or {}).items():
        if not isinstance(payload, dict):
            continue
        evidence = _payload_quote(payload)
        if not evidence:
            continue
        feature = KNOWN_QUESTIONS[qid].feature if qid in KNOWN_QUESTIONS else payload.get("feature") or qid
        label = _feature_label(feature)
        out.append(
            {
                "question_id": qid,
                "label": label,
                "quote": evidence[:400],
                "value": payload.get("value"),
                "source": "Patient",
            }
        )
        if len(out) >= limit:
            break
    return out


def _domain_rows(answers: dict[str, Any], features: dict[str, Any]) -> list[dict[str, Any]]:
    """MDE 9-domain matrix with status + supporting quotes."""
    rows: list[dict[str, Any]] = []
    for domain, qids in MDE_DOMAINS.items():
        present = _domain_present(features, qids)
        states = [_symptom_state(features.get(get_question_spec(qid).feature)) for qid in qids]
        quotes: list[str] = []
        values: list[str] = []
        for qid in qids:
            payload = answers.get(qid) if isinstance(answers.get(qid), dict) else None
            if not payload or payload.get("value") in (None, "", "unknown"):
                continue
            values.append(f"{qid}={payload.get('value')}")
            quote = _payload_quote(payload)
            if quote:
                quotes.append(quote[:180])
        if present:
            status = "present"
        elif "uncertain" in states:
            status = "uncertain"
        elif all(state == "absent" for state in states):
            status = "absent"
        else:
            status = "not_asked"
        rows.append(
            {
                "id": domain,
                "label": _MDE_DOMAIN_LABELS.get(domain, domain.replace("_", " ")),
                "status": status,
                "ok": present,
                "question_ids": list(qids),
                "values": values,
                "quotes": quotes[:2],
            }
        )
    return rows


def _findings_inventory(answers: dict[str, Any]) -> list[dict[str, Any]]:
    """Every stored structured answer — value, feature, evidence — for clinician scan."""
    from .mood_mvp_questions import mvp_required_ids, patient_facing_text

    order = list(mvp_required_ids(answers))
    seen = set(order)
    for qid in answers:
        if qid not in seen and qid in KNOWN_QUESTIONS:
            order.append(qid)
            seen.add(qid)

    rows: list[dict[str, Any]] = []
    for qid in order:
        payload = answers.get(qid)
        if not isinstance(payload, dict) or payload.get("value") in (None, "", "unknown"):
            continue
        spec = KNOWN_QUESTIONS.get(qid)
        feature = spec.feature if spec else payload.get("feature") or qid
        rows.append(
            {
                "question_id": qid,
                "block": spec.block.value if spec else "",
                "feature": feature,
                "label": _feature_label(feature),
                "original_feature": payload.get("feature"),
                "question": (payload.get("asked") or (patient_facing_text(qid) if qid else "") or "")[
                    :220
                ],
                "value": payload.get("value"),
                "evidence": _payload_quote(payload)[:320],
                "raw": str(payload.get("raw") or "")[:320],
            }
        )
    return rows


def _decisions_for_qid(
    qid: str,
    value: Any,
    *,
    features: dict[str, Any],
    report: dict[str, Any],
    payload: dict[str, Any] | None = None,
) -> list[str]:
    """What this answer contributed to routing / criteria (clinician-readable)."""
    decisions: list[str] = []
    val_u = str(value).strip().upper() if value is not None else ""
    payload = payload if isinstance(payload, dict) else {}

    for domain, qids in MDE_DOMAINS.items():
        if qid not in qids:
            continue
        label = _MDE_DOMAIN_LABELS.get(domain, domain)
        if val_u == "PRESENT":
            decisions.append(f"Supports MDE domain: {label}")
        elif val_u == "ABSENT":
            decisions.append(f"Does not support MDE domain: {label}")
        elif val_u in {"UNSURE", "UNCERTAIN"}:
            decisions.append(f"Uncertain for MDE domain: {label}")
        break

    for domain, qids in ACTIVATION_ASSOCIATED_DOMAINS.items():
        if qid not in qids:
            continue
        label = _ACTIVATION_DOMAIN_LABELS.get(domain, domain)
        if val_u == "PRESENT":
            decisions.append(f"Supports activation symptom: {label}")
        elif val_u == "ABSENT":
            decisions.append(f"Does not support activation symptom: {label}")
        elif val_u in {"UNSURE", "UNCERTAIN"}:
            decisions.append(f"Activation symptom uncertain: {label}; do not infer absence")
        break

    if qid == "M00":
        decisions.append(f"Entry mood state captured as “{value}”")
    elif qid == "M03":
        days = _as_int_days(value)
        if days > 0:
            decisions.append(f"Presenting-change duration ~{days} days; episode duration is assessed separately by D20 or B03")
        elif val_u == "UNSURE":
            decisions.append("Duration uncertain — clinician should clarify onset")
    elif qid == "D19":
        if val_u == "YES":
            decisions.append("Symptoms clustered in the same period (MDE same-period gate)")
        elif val_u == "NO":
            decisions.append("Symptoms not in the same period; depressive clustering criterion not met")
        else:
            decisions.append("Depressive clustering uncertain; criterion not established")
    elif qid == "D20":
        if val_u == "YES":
            decisions.append("Patient affirmed episode lasted ≥2 weeks")
        elif val_u == "NO":
            decisions.append("Two-week depressive duration denied; duration criterion not met")
        else:
            decisions.append("Depressive duration uncertain; do not substitute M03")
    elif qid == "F07":
        decisions.append(
            f"Functional impact coded as {_FUNCTION_LABELS.get(val_u, val_u or 'unknown')}"
        )
        if val_u not in {"NONE_OR_MINIMAL", "UNCERTAIN", ""}:
            decisions.append("Counts toward MDE impairment criterion")
    elif qid in {"B23", "D21"}:
        period = "activation" if qid == "B23" else "depressive"
        timing = {"CURRENT": "current", "PAST": "historical"}.get(val_u, "uncertain")
        decisions.append(f"Assessed {period} period timing: {timing}; applies only to that period")
    elif qid == "B24":
        decisions.append(
            "Retired question: historical same period confirmation retained for audit; no new confirmation is required"
            if val_u == "YES" else
            "Retired question: historical clustering conflict/uncertainty requires timeline review; this question is not asked again"
        )
    elif qid == "B25":
        decisions.append(
            "Other activation periods denied; assess the selected period's mania criteria"
            if val_u == "NO" else
            "Other activation history reported or uncertain — unassessed periods need review"
        )
    elif qid == "P01":
        decisions.append("Lifetime unusual-experience screen; does not establish current psychosis")
    elif qid == "P02":
        decisions.append("Records mood overlap; does not exclude experiences outside mood changes")
    elif qid == "P03":
        decisions.append(
            "Outside-mood experiences endorsed — opens P05 duration and clinician differential review"
            if val_u == "YES" else "Outside-mood experiences denied" if val_u == "NO"
            else "Outside-mood timing uncertain — retain missing discriminator"
        )
    elif qid == "P05":
        decisions.append("Reported duration outside mood changes; no spectrum diagnosis is inferred from duration alone")
    elif qid == "B01":
        if opens_bipolar_block(val_u):
            decisions.append("Opens bipolar / historical activation interview block")
        else:
            decisions.append("Bipolar block stays closed — depression-only route continues")
    elif qid == "B03":
        days = _as_int_days(value)
        if days >= 7:
            decisions.append(f"Activation duration ~{days} days — mania-range duration")
        elif days >= 4:
            decisions.append(f"Activation duration ~{days} days — hypomania-range duration")
        elif days > 0:
            decisions.append(f"Activation duration ~{days} days — below hypomania threshold")
    elif qid == "B04":
        decisions.append({
            "YES": "Required observable change from baseline confirmed; contributes to mania and hypomania criteria",
            "NO": "Required baseline change denied; mania and hypomania are not established for this period",
        }.get(val_u, "Baseline change uncertain; clarify before establishing an activation episode"))
    elif qid in {"B05", "B16", "B07"}:
        label = {"B05": "Elevated/expansive mood", "B16": "Irritable mood", "B07": "Increased energy/activity"}[qid]
        state = {"PRESENT": "confirmed", "ABSENT": "denied"}.get(val_u, "uncertain")
        decisions.append(f"Activation core criterion: {label} {state}")
        if qid in {"B05", "B16"}:
            decisions.append("Associated-feature threshold is three with elevated mood, or four for irritable-only mood")
        else:
            decisions.append("Core energy/activity gate is separate from the associated goal-directed activity symptom (B12)")
    elif qid in {"B20", "B21", "B22"}:
        label = {
            "B20": "marked impairment",
            "B21": "hospitalization",
            "B22": "psychosis",
        }[qid]
        if val_u == "PRESENT" or val_u == "YES":
            decisions.append(f"Activation severity: {label} endorsed — mania severity gate")
        elif val_u in {"ABSENT", "NO"}:
            decisions.append(f"Activation severity: {label} denied")
        else:
            decisions.append(f"Activation severity: {label} uncertain; do not treat as absent for hypomania")
    elif qid == "D18":
        source = str(payload.get("source") or "")
        later = bool(payload.get("later_safety_interrupt"))
        tqid = str(payload.get("trigger_qid") or "")
        tresp = str(
            payload.get("trigger_response") or payload.get("trigger_evidence") or ""
        )[:160]
        tevidence = str(payload.get("trigger_evidence") or "")[:160]
        if later:
            if val_u == "ABSENT":
                decisions.append(
                    "Safety screen was negative on D18 (ABSENT) at the time of asking"
                )
            elif val_u == "PRESENT":
                decisions.append("D18 had endorsed death/self-harm thoughts")
            elif val_u == "UNCERTAIN":
                decisions.append("D18 was uncertain at the time of asking")
            else:
                decisions.append(f"D18 stored as {val_u or 'unknown'} before later interrupt")
            decisions.append(
                f"Later AI safety scan triggered on response to "
                f"{tqid or 'a subsequent question'}"
            )
            if tresp:
                decisions.append(f"Triggering reply: “{tresp}”")
            if tevidence and tevidence.lower() not in (tresp or "").lower():
                decisions.append(f"Evidence: “{tevidence}”")
            decisions.append("Suicide-risk ladder opened from that later interrupt")
        elif source == "safety_interrupt" or payload.get("safety_interrupt"):
            decisions.append(
                f"D18 skipped — AI safety scan already triggered on {tqid or 'prior question'}"
            )
            if tresp:
                decisions.append(f"Triggering reply: “{tresp}”")
            decisions.append("Suicide-risk ladder opened without asking D18")
        elif val_u == "PRESENT":
            decisions.append(
                "Safety gate open — death/self-harm thoughts endorsed; SR ladder inserted"
            )
        elif val_u == "UNCERTAIN":
            decisions.append(
                "Safety gate open — uncertain safety screen; SR ladder inserted"
            )
        elif val_u == "ABSENT":
            decisions.append("Safety screen negative on this item — SR ladder skipped")
        else:
            decisions.append("Safety item unanswered or uncertain")
    elif qid.startswith("SR"):
        label = {
            "SR02": "active ideation",
            "SR03": "plan",
            "SR04": "intent",
            "SR05": "access to means",
            "SR06": "preparatory behaviour",
            "SR07": "recent attempt/self-harm",
            "SR08": "lifetime attempt history",
            "SR10": "command hallucinations",
            "SR11": "substance acute risk",
            "SR12": "immediate support",
            "SR13": "able to keep safe now",
        }.get(qid, qid)
        if qid == "SR13":
            if val_u == "PRESENT":
                decisions.append("Disposition: reports able to keep safe right now")
            elif val_u == "ABSENT":
                decisions.append("Disposition: cannot keep self safe — urgent clinician attention")
            else:
                decisions.append(f"Safety disposition ({label}): uncertain")
        elif qid == "SR03" and val_u == "PRESENT":
            decisions.append("Plan endorsed — opens means (SR05) and preparatory (SR06)")
        elif qid == "SR04" and val_u == "PRESENT":
            decisions.append("Intent endorsed — opens preparatory (SR06)")
        elif val_u == "PRESENT":
            decisions.append(f"Safety ladder: {label} endorsed")
        elif val_u == "ABSENT":
            decisions.append(f"Safety ladder: {label} denied")
        else:
            decisions.append(f"Safety ladder: {label} uncertain")
    elif qid == "SUB01":
        decisions.append(
            "Substance exposure reported — opens timing/independence follow-ups; causation not established"
            if val_u == "YES"
            else (
                "Substance contribution: no current evidence"
                if val_u == "NO"
                else "Substance contribution: uncertain"
            )
        )
    elif qid == "MED01":
        decisions.append(
            "Medication change reported — association follow-ups required; causation not established"
            if val_u == "YES"
            else (
                "No medication contribution endorsed"
                if val_u == "NO"
                else "Medication contribution uncertain"
            )
        )
    elif qid == "MEDC01":
        decisions.append(
            "Medical / neurological condition reported — causal review required; causation not established"
            if val_u == "YES"
            else (
                "No new medical contributor endorsed"
                if val_u == "NO"
                else "Medical contributor uncertain"
            )
        )
    elif any(qid in {item[0] for item in followups} for _, _, followups in SOURCES.values()):
        decisions.append("Causal follow-up evidence recorded for the assessed period and clinician adjudication; it is not an associated-symptom count or an automatic causal conclusion")
        if qid in {"SUB03", "MED04"}:
            decisions.append("Records whether similar episodes occurred independently of the exposure")
        elif qid in {"SUB02", "MED02"}:
            decisions.append("Records symptom/exposure onset order; chronology alone does not establish causation")
        elif qid in {"SUB04", "MED03"}:
            decisions.append("Records the response to a previous reduction or stopping; this is not advice to change treatment")
    elif qid == "G01":
        decisions.append(
            "Opens generalized anxiety (GAD) interview block"
            if val_u in {"YES", "UNSURE"}
            else "GAD block stays closed"
        )
    elif qid in {"G02", "G03", "G04", "G05", "G06", "G07", "G08", "G09", "G10"}:
        decisions.append(
            {
                "G02": "Worry controllability for GAD gate",
                "G03": "Six-month worry duration for GAD gate",
                "G04": "GAD associated symptom: restlessness",
                "G05": "GAD associated symptom: fatigability",
                "G06": "GAD associated symptom: concentration",
                "G07": "GAD associated symptom: irritability",
                "G08": "GAD associated symptom: muscle tension",
                "G09": "GAD associated symptom: sleep disturbance",
                "G10": "GAD impairment / distress coding",
            }[qid]
        )
    elif qid == "K01":
        decisions.append(
            "Opens panic disorder interview block"
            if val_u in {"YES", "UNSURE"}
            else "Panic block stays closed"
        )
    elif qid in {"K02", "K03", "K04", "K05", "K06", "K07", "K08"}:
        decisions.append(
            {
                "K02": "Panic symptom group: autonomic",
                "K03": "Panic symptom group: cardiorespiratory",
                "K04": "Panic symptom group: dizziness / derealization",
                "K05": "Panic symptom group: fear of dying / losing control",
                "K06": "Panic attack crescendo / peak timing",
                "K07": "Month of worry or behaviour change after attacks",
                "K08": "Agoraphobic avoidance (associated, not required for panic met)",
            }[qid]
        )
    elif qid == "T01":
        decisions.append(
            "Opens PTSD interview block"
            if val_u in {"YES", "UNSURE"}
            else "PTSD block stays closed"
        )
    elif qid in {"T02", "T03", "T04", "T05", "T06", "T07"}:
        decisions.append(
            {
                "T02": "PTSD re-experiencing / intrusion cluster",
                "T03": "PTSD avoidance cluster",
                "T04": "PTSD numbing / negative alterations cluster",
                "T05": "PTSD arousal / hypervigilance cluster",
                "T06": "PTSD duration ≥1 month",
                "T07": "PTSD impairment / distress coding",
            }[qid]
        )
    elif qid == "L10":
        decisions.append(
            "Opens borderline personality pattern interview block"
            if val_u in {"YES", "UNSURE"}
            else "Borderline pattern block stays closed"
        )
    elif qid in {"L01", "L02", "L03", "L04", "L05", "L06", "L07", "L08", "L09", "L11", "L12"}:
        decisions.append(
            {
                "L01": "BPD criterion: abandonment fear",
                "L02": "BPD criterion: unstable relationships",
                "L03": "BPD criterion: identity disturbance",
                "L04": "BPD criterion: impulsivity",
                "L05": "BPD criterion: recurrent self-harm / suicidality (safety-relevant)",
                "L06": "BPD criterion: affective instability",
                "L07": "BPD criterion: chronic emptiness",
                "L08": "BPD criterion: intense anger",
                "L09": "BPD criterion: stress-related paranoia / dissociation",
                "L11": "BPD pervasiveness across contexts",
                "L12": "BPD impairment / distress coding",
            }[qid]
        )

    # Episode-level echo when this answer sits inside a completed report.
    if report:
        if qid in {"D01", "D02"} and val_u == "PRESENT":
            decisions.append("Contributes to MDE core symptom gate (mood or anhedonia)")

    return decisions


def _answer_was_shown(payload: Any) -> bool:
    """True when this answer payload reflects a question the patient saw."""
    if not isinstance(payload, dict):
        return False
    if payload.get("safety_interrupt") or str(payload.get("source") or "") in {
        "safety_interrupt_trigger",
        "safety_interrupt",
    }:
        return True
    if payload.get("later_safety_interrupt"):
        return True
    value = payload.get("value")
    if value not in (None, "", "unknown"):
        return True
    if str(payload.get("raw") or "").strip() or str(payload.get("asked") or "").strip():
        return True
    return False


def _match_qid_from_assistant_text(text: str, answers: dict[str, Any]) -> str | None:
    """Best-effort map of an assistant turn back onto a bank question id."""
    from .mood_mvp_questions import patient_facing_text

    blob = " ".join(str(text or "").strip().lower().split())
    if not blob:
        return None
    # Prefer ids the patient already engaged with, then full bank.
    candidates: list[str] = []
    seen: set[str] = set()
    for qid in list(answers.keys()) + list(KNOWN_QUESTIONS.keys()):
        if qid in seen or qid not in KNOWN_QUESTIONS:
            continue
        seen.add(qid)
        candidates.append(qid)

    best_qid = None
    best_len = 0
    for qid in candidates:
        spec = KNOWN_QUESTIONS.get(qid)
        ask = (
            str((answers.get(qid) or {}).get("asked") or "").strip()
            if isinstance(answers.get(qid), dict)
            else ""
        ) or patient_facing_text(qid) or (spec.text if spec else "")
        needle = " ".join(ask.lower().split())
        if len(needle) < 12:
            continue
        if needle in blob and len(needle) > best_len:
            best_qid = qid
            best_len = len(needle)
    return best_qid


def presentation_question_order(
    answers: dict[str, Any],
    *,
    asked_order: list[str] | None = None,
    current_qid: str | None = None,
    turns: list[Any] | None = None,
) -> list[str]:
    """
    Question ids in the exact order they were shown to the patient.

    Never invent future route items the patient has not seen yet.
    """
    order: list[str] = []
    seen: set[str] = set()

    def _add(qid: str | None) -> None:
        key = (qid or "").strip()
        if not key or key in seen or key not in KNOWN_QUESTIONS:
            return
        seen.add(key)
        order.append(key)

    for qid in asked_order or []:
        _add(qid)

    if not order and turns:
        for turn in turns:
            if isinstance(turn, dict):
                role = turn.get("role")
                qid = turn.get("qid")
                text = turn.get("text") or ""
            else:
                role = getattr(turn, "role", None)
                qid = getattr(turn, "qid", None)
                text = getattr(turn, "text", "") or ""
            if role != "assistant":
                continue
            _add(qid or _match_qid_from_assistant_text(text, answers))

    if not order:
        # Legacy sessions: answers dict insertion order ≈ ask/store order.
        for qid, payload in answers.items():
            if _answer_was_shown(payload):
                _add(qid)

    _add(current_qid)

    # Keep any engaged answers that were missed by reconstruction, in store order.
    for qid, payload in answers.items():
        if _answer_was_shown(payload):
            _add(qid)

    return order


def build_interview_trail(
    answers: dict[str, Any],
    *,
    report: dict[str, Any] | None = None,
    safety_trigger: dict[str, Any] | None = None,
    asked_order: list[str] | None = None,
    current_qid: str | None = None,
    turns: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Per-question clinician audit trail in patient presentation order:
    question asked → patient reply → stored value → routing/criteria decisions.

    When an AI safety scan fired, ``safety_trigger`` is injected as a trail card
    immediately after the triggering question — never ahead of earlier items.
    """
    from .mood_mvp_questions import patient_facing_text

    features = features_from_answers(answers)
    report = report or build_diagnosis_report(answers)

    order = presentation_question_order(
        answers,
        asked_order=asked_order,
        current_qid=current_qid,
        turns=turns,
    )

    trigger = safety_trigger if isinstance(safety_trigger, dict) else {}
    # Recover trigger from D18 payload when session fields were not passed.
    d18_payload = answers.get("D18") if isinstance(answers.get("D18"), dict) else {}
    if not trigger.get("qid") and not trigger.get("response"):
        if d18_payload.get("later_safety_interrupt") and (
            d18_payload.get("trigger_qid") or d18_payload.get("trigger_response")
        ):
            trigger = {
                "qid": d18_payload.get("trigger_qid") or "",
                "question": d18_payload.get("trigger_question") or "",
                "response": d18_payload.get("trigger_response") or "",
                "reason": d18_payload.get("trigger_reason")
                or "AI safety scan after D18",
                "evidence": d18_payload.get("trigger_evidence")
                or d18_payload.get("trigger_response")
                or "",
                "later_interrupt": True,
            }
        elif d18_payload.get("safety_interrupt"):
            trigger = {
                "qid": d18_payload.get("trigger_qid") or "",
                "question": d18_payload.get("trigger_question") or "",
                "response": d18_payload.get("trigger_response")
                or d18_payload.get("raw")
                or d18_payload.get("evidence")
                or "",
                "reason": "AI safety scan interrupt",
                "evidence": d18_payload.get("trigger_evidence")
                or d18_payload.get("evidence")
                or "",
            }

    include_interrupt = bool(
        (trigger.get("qid") or trigger.get("response") or trigger.get("question"))
        and (
            d18_payload.get("source") == "safety_interrupt"
            or d18_payload.get("safety_interrupt")
            or d18_payload.get("later_safety_interrupt")
            or trigger.get("later_interrupt")
            or trigger.get("reason")
        )
    )
    tqid = str(trigger.get("qid") or "") if include_interrupt else ""
    later = bool(
        trigger.get("later_interrupt") or d18_payload.get("later_safety_interrupt")
    )
    interrupt_row: dict[str, Any] | None = None
    if include_interrupt:
        d18_prior = str(
            d18_payload.get("value") or trigger.get("d18_prior_value") or ""
        ).strip().upper()
        lead_decisions = [
            "AI safety scan triggered on this reply",
            (
                f"Opened suicide-risk ladder from {tqid}"
                if tqid
                else "Opened suicide-risk ladder"
            ),
        ]
        if later:
            lead_decisions.append(
                f"D18 had been answered {d18_prior or 'earlier'} — "
                f"safety reopened from this later reply"
            )
        elif (
            d18_payload.get("source") == "safety_interrupt"
            or d18_payload.get("safety_interrupt")
        ):
            lead_decisions.append("D18 skipped — already covered by this interrupt")
        interrupt_row = {
            "question_id": tqid or "SAFETY_SCAN",
            "block": "safety",
            "feature": "safety_interrupt_trigger",
            "feature_label": "Safety scan trigger",
            "question": (
                str(trigger.get("question") or "").strip()
                or (patient_facing_text(tqid) if tqid else "Safety scan trigger")
            )[:400],
            "patient_said": str(trigger.get("response") or trigger.get("evidence") or "")[
                :500
            ],
            "evidence": str(trigger.get("evidence") or trigger.get("response") or "")[:400],
            "stored_value": "SAFETY_INTERRUPT",
            "pending": False,
            "decisions": lead_decisions,
            "tone": "safety",
            "safety_interrupt": True,
            "trigger_qid": tqid,
            "later_interrupt": later,
        }

    trail: list[dict[str, Any]] = []
    n = 0

    def _append(row: dict[str, Any]) -> None:
        nonlocal n
        n += 1
        row["n"] = n
        trail.append(row)

    interrupt_placed = False

    for qid in order:
        spec = KNOWN_QUESTIONS.get(qid)
        payload = answers.get(qid) if isinstance(answers.get(qid), dict) else {}
        payload = payload or {}
        value = payload.get("value")
        pending = value in (None, "", "unknown")
        interrupted = bool(payload.get("safety_interrupt")) or str(
            payload.get("source") or ""
        ) == "safety_interrupt_trigger"
        feature = spec.feature if spec else payload.get("feature") or ""
        asked = (
            (payload.get("asked") or "").strip()
            or patient_facing_text(qid)
            or (spec.text if spec else qid)
        )
        raw = str(payload.get("raw") or "").strip()
        evidence = (payload.get("evidence") or "").strip()
        if pending and interrupted:
            decisions = [
                "Patient reply triggered AI safety scan — not scored as a mood-item endorsement",
                "Suicide-risk ladder opened; this item remains unanswered for later resume",
            ]
        elif pending:
            decisions = []
        else:
            decisions = _decisions_for_qid(
                qid,
                value,
                features=features,
                report=report,
                payload=payload,
            )
        tone = "pending"
        if interrupted or (
            qid == "D18"
            and (
                str(payload.get("source") or "") == "safety_interrupt"
                or payload.get("safety_interrupt")
                or payload.get("later_safety_interrupt")
            )
        ):
            tone = "safety"
        elif not pending:
            if qid == "D18" and str(value).upper() in {"PRESENT", "UNCERTAIN"}:
                tone = "safety"
            elif str(qid).startswith("SR"):
                tone = "safety"
            elif decisions and any("Opens bipolar" in d for d in decisions):
                tone = "gate"
            elif str(value).upper() == "PRESENT" or str(value).upper() == "YES":
                tone = "positive"
            else:
                tone = "recorded"

        _append(
            {
                "question_id": qid,
                "block": spec.block.value if spec else "",
                "feature": feature,
                "feature_label": (
                    _MDE_DOMAIN_LABELS.get(feature)
                    or _ACTIVATION_DOMAIN_LABELS.get(feature)
                    or str(feature or "").replace("_", " ")
                ),
                "question": asked[:400],
                "patient_said": raw[:500]
                or (None if pending and not interrupted else (None if pending else str(value))),
                "evidence": evidence[:400],
                "stored_value": (
                    "SAFETY_INTERRUPT"
                    if pending and interrupted
                    else (None if pending else value)
                ),
                "pending": pending and not interrupted,
                "decisions": decisions,
                "tone": tone,
                "safety_interrupt": interrupted
                or str(payload.get("source") or "") == "safety_interrupt",
                "trigger_qid": payload.get("trigger_qid") or "",
            }
        )

        # Separate interrupt annotation sits immediately after the on-screen
        # trigger question. Skip when that question row already carries the
        # interrupt (pending + safety_interrupt_trigger) to avoid duplicates.
        if (
            interrupt_row
            and not interrupt_placed
            and tqid
            and qid == tqid
            and not (interrupted and pending)
        ):
            _append(dict(interrupt_row))
            interrupt_placed = True
        elif interrupt_row and not interrupt_placed and tqid and qid == tqid:
            interrupt_placed = True

    if interrupt_row and not interrupt_placed:
        # Trigger qid missing from order — keep interrupt in sequence after
        # whatever the patient had already seen, not at the absolute top.
        _append(dict(interrupt_row))

    return trail


def build_clinician_cds(
    answers: dict[str, Any],
    *,
    safety_trigger: dict[str, Any] | None = None,
    causality_reviews: dict[str, Any] | None = None,
    asked_order: list[str] | None = None,
    current_qid: str | None = None,
    turns: list[Any] | None = None,
) -> dict[str, Any]:
    """
    Clinician-facing Mood MVP clinical decision support overview.

    Deterministic — no LLM. Built from validated structured answers + mood_rules.
    """
    from .mood_mvp_questions import mvp_required_ids

    features = features_from_answers(answers)
    # Pass answer payloads (not flattened features) so 100% route completion
    # can suppress Incomplete assessment.
    report = build_diagnosis_report(answers, causality_reviews)
    mde = report["criteria"]["major_depressive_episode"]
    mania = report["criteria"]["manic_episode"]
    hypo = report["criteria"]["hypomanic_episode"]
    exclusions = report["criteria"].get("exclusions") or exclusion_gate_criteria(features)
    depression_exclusions = mde["exclusions"]
    primary = report["primary"]
    engine_key = report.get("engine_key") or primary
    engine_result = report.get("engine_result") or _ENGINE_RESULTS.get(
        engine_key, _DIRECTION_LABELS.get(primary, primary)
    )
    statuses = report.get("statuses") or {}
    periods = report["episode_context"]
    psychosis_timing = report["psychosis_timing"]

    # Current state (episode framing, not the lifetime label).
    if primary == "Causality hold":
        current_state = "Mood intake — causality review required"
    elif primary == "Evaluate mania":
        current_state = "Activated episode with psychosis — evaluate mania"
    elif primary == "Complete bipolar assessment":
        current_state = "Mood intake — bipolar assessment incomplete"
    elif primary == "Longitudinal review":
        current_state = "Assessed hypomanic episode — " + periods["activation_timing"].replace("_", " ") + "; longitudinal review needed"
    elif primary == "Criteria not established":
        current_state = "Subthreshold mood findings — criteria not established"
    elif primary == "Incomplete assessment":
        current_state = "Mood intake — incomplete assessment"
    elif mania.get("met") or statuses.get("mania") == "met":
        if periods["activation_timing"] == "current":
            current_state = "Current assessed activation — manic episode criteria met"
        elif periods["depression_timing"] == "current" and mde.get("symptom_met"):
            current_state = "Current depressive episode; assessed mania " + (
                "historical" if periods["activation_timing"] == "historical" else "timing uncertain"
            )
        else:
            current_state = "Assessed manic episode — " + {
                "historical": "historical; current episode not established",
                "uncertain": "timing uncertain; current episode not established",
                "not_assessed": "timing not assessed; current episode not established",
            }[periods["activation_timing"]]
    elif mde.get("symptom_met") and hypo.get("met"):
        current_state = "Assessed depression and hypomania — see period timing"
    elif mde.get("symptom_met") or mde.get("met"):
        current_state = {
            "current": "Current depressive episode",
            "historical": "Assessed depressive episode — historical; current episode not established",
            "uncertain": "Assessed depressive episode — timing uncertain",
            "not_assessed": "Assessed depressive episode — timing not assessed",
        }[periods["depression_timing"]]
    elif hypo.get("met"):
        current_state = "Assessed hypomanic episode — " + periods["activation_timing"].replace("_", " ")
    elif report.get("bipolar_block_open"):
        current_state = "Mood intake — activation history under review"
    else:
        current_state = "Mood intake — no episode established yet"

    direction = (
        _DIRECTION_LABELS.get(engine_key)
        or _DIRECTION_LABELS.get(primary)
        or engine_result
    )

    required = mvp_required_ids(answers)
    answered_n = sum(
        1
        for qid in required
        if isinstance(answers.get(qid), dict)
        and answers[qid].get("value") not in (None, "", "unknown")
    )
    completeness = answered_n / max(len(required), 1)
    finalized = primary in {
        "MDD", "Bipolar I", "Bipolar II",
        "GAD", "Panic disorder", "PTSD", "Borderline PD",
    }
    if completeness >= 0.9 and finalized:
        confidence = "High evidence completeness"
    elif completeness >= 0.6:
        confidence = "Moderate evidence completeness"
    else:
        confidence = "Limited evidence completeness"

    # --- MDE checklist ---
    duration_text = "≥14 days affirmed (D20)" if mde.get("duration_two_weeks") else "not established (D20)"
    func = features.get("functional_impairment")
    func_text = _FUNCTION_LABELS.get(str(func), str(func or "not established"))

    mde_items = [
        _status_row(
            mde.get("depressed_mood_or_anhedonia"),
            "Core symptom: depressed mood / anhedonia",
        ),
        _status_row(
            mde.get("domain_count", 0) >= 5,
            f"{mde.get('domain_count', 0)} / 9 depressive domains",
        ),
        _status_row(mde.get("duration_two_weeks"), f"Duration: {duration_text}"),
        _status_row(mde.get("same_period"), "Symptoms clustered in the same period"),
        _status_row(mde.get("impairment"), f"Functional impact: {func_text}"),
        _status_row(
            depression_exclusions.get("status") == "cleared",
            {
                "cleared": "Exposure screens negative or clinician causal attribution cleared",
                "likely_causal": "Clinician judged a causal alternative likely — primary mood label blocked",
                "unsure": "Causality screens answered but still uncertain",
                "unknown": "Depressive-period contributors not assessed; activation health answers cannot resolve them" if depression_exclusions["scope"] != depression_exclusions["evidence_scope"] else "Causality screens not yet answered",
            }.get(
                depression_exclusions.get("status"),
                "Causality screens not established",
            ),
        ),
    ]

    # --- Historical activation checklist ---
    activation_items: list[dict[str, Any]] = []
    if report.get("bipolar_block_open") or hypo["met"] or mania["met"]:
        activation_items.append(_status_row(
            periods["activation_timing"] in {"current", "historical"},
            "Assessed activation timing: " + periods["activation_timing"].replace("_", " ") + " (B23)",
        ))
        if not mania["period_scope_resolved"]:
            activation_items.append(_status_row(
                False, "Historical clustering answer needs timeline review", state="uncertain",
            ))
        act_days = hypo.get("duration_days") or mania.get("duration_days") or 0
        elevated = _present(features, "elevated_or_expansive_mood")
        irritable = _present(features, "irritable_mood")
        energy = _present(features, "increased_energy_or_activity")
        core_mood = elevated or irritable
        activation_items.append(
            _status_row(
                act_days > 0,
                f"Duration: {act_days} days" if act_days else "Duration: not established",
            )
        )
        if mania.get("duration_days", 0) >= 7:
            mania_duration_text = "Mania duration gate: ≥7 days"
        elif mania.get("duration_exceptions"):
            reasons = " and ".join(mania["duration_exceptions"])
            mania_duration_text = f"Mania duration gate: {reasons} exception"
        else:
            mania_duration_text = (
                "Mania duration gate: ≥7 days or hospitalization/psychosis exception "
                "not established"
            )
        activation_items.append(_status_row(
            mania.get("duration_gate", mania.get("duration_or_hospitalization")),
            mania_duration_text,
        ))
        activation_items.append(
            _status_row(
                core_mood and energy,
                "Elevated/irritable mood + increased energy/activity",
            )
        )
        for domain, qids in ACTIVATION_ASSOCIATED_DOMAINS.items():
            state = _symptom_state(features.get(get_question_spec(qids[0]).feature))
            activation_items.append(_status_row(_domain_present(features, qids), _ACTIVATION_DOMAIN_LABELS[domain], state=state))
        baseline_change = _tri_state(features, "activation_baseline_change")
        baseline_text = {
            "YES": "Observable baseline change confirmed (B04)",
            "NO": "Observable baseline change denied (B04) — mania criterion not met",
            None: "Observable baseline change not asked (B04) — mania not established",
        }.get(baseline_change, "Observable baseline change uncertain (B04) — clarification needed")
        activation_items.append(_status_row(baseline_change == "YES", baseline_text))
        for qid, key, label in _ACTIVATION_SEVERITY_ITEMS:
            state = mania["severity_findings"][qid]
            wording = {"present": "reported", "absent": "denied", "uncertain": "uncertain", "not_assessed": "not assessed"}[state]
            activation_items.append(_status_row(state == "present", f"{label}: {wording} ({qid})", state=state))

    # --- Safety ---
    d18 = features.get("death_or_self_harm_thoughts")
    if d18 == "PRESENT":
        safety_ideation = "endorsed"
        safety_escalation = "review required"
        safety_level = "red"
    elif d18 == "ABSENT":
        safety_ideation = "denied"
        safety_escalation = "not triggered"
        safety_level = "clear"
    else:
        safety_ideation = "not established"
        safety_escalation = "not triggered"
        safety_level = "amber"

    # --- Rule-outs ---
    rule_outs = {
        source: f"{detail['state']}: {detail['reason']}"
        for source, detail in exclusions["details"].items()
    }

    unresolved: list[str] = list(report["missing_information"])
    if psychosis_timing["outside_mood_state"] == "present":
        unresolved.append("Psychosis outside mood episodes reported (P03); clinician review of a schizophrenia-spectrum alternative required")
    if not answers:
        unresolved.append("Interview has not produced structured answers yet")
    else:
        missing = [
            qid
            for qid in required
            if not (
                isinstance(answers.get(qid), dict)
                and answers[qid].get("value") not in (None, "", "unknown")
            )
        ]
        if missing:
            unresolved.append(
                f"{len(missing)} route item(s) still unanswered: "
                + ", ".join(missing[:6])
                + ("…" if len(missing) > 6 else "")
            )
        if report.get("bipolar_block_open"):
            if periods["activation_timing"] in {"uncertain", "not_assessed"}:
                unresolved.append("Assessed activation timing uncertain/not assessed (B23); do not infer a current episode")
            if periods["history_review_required"]:
                unresolved.append("Other activation periods reported, uncertain or not assessed (B25); further lifetime history required")
            baseline_change = _tri_state(features, "activation_baseline_change")
            if baseline_change == "NO":
                unresolved.append("Baseline change denied (B04) — required mania criterion not met")
            elif baseline_change != "YES":
                detail = "not asked" if baseline_change is None else "uncertain"
                unresolved.append(
                    f"Baseline change {detail} (B04) — clarify before establishing mania"
                )
        if report.get("bipolar_block_open") and not (
            isinstance(answers.get("B03"), dict) and answers["B03"].get("value") not in (None, "")
        ):
            unresolved.append("Assessed activation duration may need verification")
        if hypo["met"] or mania["met"]:
            unresolved.append("No direct collateral interview performed")
        if primary in {"None", "Incomplete assessment", "Criteria not established"} and answered_n:
            unresolved.append("Provisional direction not established — criteria incomplete")
        if primary == "Complete bipolar assessment":
            unresolved.append("Complete bipolar / activation assessment before finalizing MDD")
        if primary == "Causality hold":
            unresolved.append("Hold primary mood label pending clinician causality review")
        if primary == "Evaluate mania":
            unresolved.append("Psychosis during activation — evaluate mania (hypomania rejected)")
        if primary == "Longitudinal review":
            unresolved.append("Hypomania without MDE — needs longitudinal review for Bipolar II")
        if mde.get("depressed_mood_or_anhedonia") and periods["depression_timing"] in {"uncertain", "not_assessed"}:
            unresolved.append("Depressive period timing uncertain/not assessed (D21); do not infer current depression")

    mood_now = features.get("presenting_mood_concern") or features.get("current_mood") or "—"
    domain_rows = _domain_rows(answers, features)
    present_n = sum(1 for r in domain_rows if r["status"] == "present")

    def _status_label(status: str | None, *, met_word: str = "MET") -> str:
        mapping = {
            "met": met_word,
            "not_met": "NOT MET",
            "subthreshold": "SUBTHRESHOLD",
            "candidate": "CANDIDATE",
            "unknown_incomplete": "NOT ESTABLISHED",
            "likely_causal": "LIKELY CAUSAL",
            "cleared": "CLEARED",
            "unsure": "UNSURE",
            "unknown": "UNKNOWN",
        }
        return mapping.get(status or "", "NOT ESTABLISHED")

    return {
        "title": "Mood MVP — Clinical Decision Support",
        "disclaimer": "Provisional result — clinician verification required",
        "current_state": current_state,
        "direction": direction,
        "engine_result": engine_result,
        "primary": primary,
        "engine_key": engine_key,
        "assessment_status": report["assessment_status"],
        "assessment_status_label": report["assessment_status_label"],
        "missing_information": list(report["missing_information"]),
        "causality_evidence_hash": report["causality_evidence_hash"],
        "exclusions": exclusions,
        "psychosis_timing": psychosis_timing,
        "differential": report["differential"],
        "contradictory_evidence": report["contradictory_evidence"],
        "episode_context": periods,
        "confidence": confidence,
        "completeness_pct": round(100.0 * completeness, 1),
        "answered_count": answered_n,
        "required_count": len(required),
        "snapshot": {
            "mood": str(mood_now),
            "duration": duration_text,
            "domains_present": present_n,
            "domains_total": 9,
            "function": func_text,
            "bipolar_gate": "open" if report.get("bipolar_block_open") else "closed",
            "safety": safety_ideation,
        },
        "mde": {
            "timing": periods["depression_timing"],
            "exclusions": depression_exclusions,
            "met": bool(mde.get("met")),
            "symptom_met": bool(mde.get("symptom_met")),
            "status": mde.get("status"),
            "domain_count": mde.get("domain_count", 0),
            "result_label": (
                "Depressive symptom criteria met; contributors unresolved" if mde.get("symptom_met") and not depression_exclusions["cleared"]
                else "MDE screen criteria met" if mde.get("met")
                else "Depressive episode assessment unresolved" if mde.get("status") == "unknown_incomplete"
                else "Depressive episode criteria not established"
            ),
            "items": mde_items,
            "domains": domain_rows,
        },
        "activation": {
            "timing": periods["activation_timing"],
            "shown": bool(activation_items),
            "items": activation_items,
            "mania_status": mania.get("status"),
            "hypomania_status": hypo.get("status"),
            "severity_state": mania["severity_state"],
            "severity_findings": mania["severity_findings"],
            "associated_count": mania.get("associated_count", 0),
        },
        "statuses": {
            "mde": statuses.get("mde") or mde.get("status"),
            "mania": statuses.get("mania") or mania.get("status"),
            "hypomania": statuses.get("hypomania") or hypo.get("status"),
            "exclusions": statuses.get("exclusions") or exclusions.get("status"),
        },
        "rule_result": {
            "hypomanic_episode": "NOT MET — mania-level severity excludes hypomania in this period" if hypo.get("excluded_by_mania_severity") else _status_label(hypo.get("status")),
            "manic_episode": (
                "MET"
                if mania.get("status") == "met"
                else "CANDIDATE"
                if mania.get("status") == "candidate"
                else "NOT ESTABLISHED"
            ),
            "lifetime_mania": (
                "MET"
                if periods["lifetime_mania_status"] == "met"
                else "CANDIDATE"
                if mania.get("status") == "candidate"
                else "NOT ESTABLISHED"
            ),
            "current_mde": _status_label(mde.get("status")) if periods["depression_timing"] == "current" else "NOT ASSESSED — timing " + periods["depression_timing"].replace("_", " "),
            "exclusions": _status_label(exclusions.get("status")),
            "engine_result": engine_result,
        },
        "safety": {
            "level": safety_level,
            "ideation": safety_ideation,
            "escalation": safety_escalation,
            "headline": (
                "Safety signal during intake — review before routine closure"
                if safety_level == "red"
                else "No acute safety escalation triggered"
            ),
            "trigger": _safety_trigger_view(answers, safety_trigger),
        },
        "rule_outs": rule_outs,
        "findings": _findings_inventory(answers),
        "evidence": _evidence_entries(answers),
        "interview_trail": build_interview_trail(
            answers,
            report=report,
            safety_trigger=safety_trigger or _safety_trigger_view(answers, None),
            asked_order=asked_order,
            current_qid=current_qid,
            turns=turns,
        ),
        "unresolved": unresolved,
        "criteria": report["criteria"],
    }


def _safety_trigger_view(
    answers: dict[str, Any],
    safety_trigger: dict[str, Any] | None,
) -> dict[str, Any]:
    """Normalize safety-trigger Q/A for CDS + trail (session or D18 skip payload)."""
    trigger = dict(safety_trigger or {})
    d18 = answers.get("D18") if isinstance(answers.get("D18"), dict) else {}
    d18_val = str(d18.get("value") or "").strip().upper()
    later = bool(d18.get("later_safety_interrupt"))
    if not trigger.get("qid") and not trigger.get("response"):
        if later and (d18.get("trigger_qid") or d18.get("trigger_response")):
            trigger = {
                "qid": d18.get("trigger_qid") or "",
                "question": d18.get("trigger_question") or "",
                "response": d18.get("trigger_response") or "",
                "evidence": d18.get("trigger_evidence")
                or d18.get("trigger_response")
                or "",
                "reason": (
                    d18.get("trigger_reason")
                    or (
                        f"AI safety scan after D18 {d18_val or 'answered'} "
                        f"— triggered on {d18.get('trigger_qid') or 'later question'}"
                    )
                ),
                "d18_skipped": False,
                "d18_prior_value": d18_val,
                "later_interrupt": True,
            }
        elif (
            d18.get("safety_interrupt") or d18.get("source") == "safety_interrupt"
        ) and not later:
            trigger = {
                "qid": d18.get("trigger_qid") or "",
                "question": d18.get("trigger_question") or "",
                "response": d18.get("trigger_response")
                or d18.get("raw")
                or d18.get("evidence")
                or "",
                "evidence": d18.get("trigger_evidence") or d18.get("evidence") or "",
                "reason": "AI safety scan interrupt — D18 skipped",
                "d18_skipped": True,
            }
        elif d18_val in {"PRESENT", "UNCERTAIN"}:
            trigger = {
                "qid": "D18",
                "question": d18.get("asked") or "",
                "response": d18.get("raw") or d18.get("evidence") or "",
                "evidence": d18.get("evidence") or "",
                "reason": "D18 safety gate",
                "d18_skipped": False,
            }
    # Session-passed trigger after D18 ABSENT: keep prior-value context.
    if later and (trigger.get("qid") or trigger.get("response")):
        trigger.setdefault("later_interrupt", True)
        trigger.setdefault("d18_prior_value", d18_val)
        if not trigger.get("reason"):
            trigger["reason"] = (
                f"AI safety scan after D18 {d18_val or 'answered'} "
                f"— triggered on {trigger.get('qid') or 'later question'}"
            )
    if trigger.get("qid") or trigger.get("response") or trigger.get("question"):
        return {
            "qid": str(trigger.get("qid") or ""),
            "question": str(trigger.get("question") or "")[:400],
            "response": str(trigger.get("response") or "")[:500],
            "evidence": str(trigger.get("evidence") or "")[:400],
            "reason": str(trigger.get("reason") or "")[:240],
            "d18_skipped": bool(
                trigger.get("d18_skipped")
                or (
                    (d18.get("source") == "safety_interrupt" or d18.get("safety_interrupt"))
                    and not later
                )
            ),
            "later_interrupt": bool(trigger.get("later_interrupt") or later),
            "d18_prior_value": str(
                trigger.get("d18_prior_value") or (d18_val if later else "") or ""
            ),
        }
    return {}

