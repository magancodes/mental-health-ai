"""DSM-aligned Mood MVP diagnostic rules (provisional screening only)."""

from __future__ import annotations

from typing import Any

from .mood_mvp_questions import (
    ACTIVATION_ASSOCIATED_DOMAINS,
    MDE_DOMAINS,
    MVP_QUESTIONS,
    get_question_spec,
    opens_bipolar_block,
)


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
            feature = payload.get("feature")
            if not feature and key in MVP_QUESTIONS:
                feature = MVP_QUESTIONS[key].feature
            if not feature:
                # Already a flat map entry mistakenly nested, or unknown id.
                feature = key if key not in MVP_QUESTIONS else None
            if not feature:
                continue
            value = payload.get("value")
        else:
            # Flat feature → value, or bare qid → value
            if key in MVP_QUESTIONS:
                feature = MVP_QUESTIONS[key].feature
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


# Multi-state statuses used by the diagnostic decision table.
# Episode: met | subthreshold | not_met | candidate | unknown_incomplete
# Exclusions: cleared | possible_causal | unsure | unknown


def _feature_present(features: dict[str, Any], feature: str) -> bool:
    return feature in features and features.get(feature) not in (None, "", "unknown")


def _tri_state(features: dict[str, Any], feature: str) -> str | None:
    """Normalize YES/NO/UNSURE; None if unanswered."""
    if not _feature_present(features, feature):
        return None
    raw = str(features.get(feature)).strip().upper()
    if raw in {"YES", "NO", "UNSURE"}:
        return raw
    return raw or None


def exclusion_gate_criteria(features: dict[str, Any]) -> dict[str, Any]:
    """
    Major exclusions (SUB01 / MED01 / MEDC01).

    Status:
      - possible_causal: any YES
      - cleared: all three answered NO
      - unsure: all answered, at least one UNSURE (interview complete on exclusions)
      - unknown: at least one unanswered (interview still incomplete)
    """
    substance = _tri_state(features, "possible_substance_contribution")
    medication = _tri_state(features, "possible_medication_contribution")
    medical = _tri_state(features, "possible_medical_condition_contribution")
    vals = (substance, medication, medical)

    if any(v == "YES" for v in vals):
        status = "possible_causal"
    elif any(v is None for v in vals):
        status = "unknown"
    elif any(v == "UNSURE" for v in vals):
        status = "unsure"
    else:
        status = "cleared"

    return {
        "status": status,
        "possible_causal": status == "possible_causal",
        "cleared": status == "cleared",
        "unsure": status == "unsure",
        "substance": substance,
        "medication": medication,
        "medical": medical,
        # Backward-compatible flag used by CDS / trail.
        "rule_out_excluded": status == "possible_causal",
    }


def mde_gate_criteria(features: dict[str, Any]) -> dict[str, Any]:
    """Breakdown of Major Depressive Episode criteria (for packet / debug)."""
    domain_count = count_mde_domains(features)
    depressed = features.get("depressed_mood") == "PRESENT"
    anhedonia = features.get("anhedonia") == "PRESENT"
    core = depressed or anhedonia
    same_period_raw = _tri_state(features, "depressive_symptoms_same_period")
    same_period = same_period_raw == "YES"
    two_weeks = features.get("depressive_episode_two_weeks") == "YES"
    # Also accept explicit duration ≥14 days when D20 is missing but M03 is filled.
    duration_days = _as_int_days(features.get("current_mood_duration_days"))
    duration_answered = _feature_present(features, "current_mood_duration_days") or _feature_present(
        features, "depressive_episode_two_weeks"
    )
    if not two_weeks and duration_days >= 14:
        two_weeks = True
    func = features.get("functional_impairment")
    impairment_answered = _feature_present(features, "functional_impairment")
    impairment = bool(func) and func not in {"NONE_OR_MINIMAL", "UNCERTAIN", None}
    exclusions = exclusion_gate_criteria(features)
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
    critical_missing = (
        not _feature_present(features, "depressed_mood")
        and not _feature_present(features, "anhedonia")
    ) or (
        domain_count < 5
        and not all(
            _feature_present(features, get_question_spec(qid).feature)
            for qids in MDE_DOMAINS.values()
            for qid in qids
        )
    )
    gates_incomplete = (
        same_period_raw is None
        or not duration_answered
        or not impairment_answered
    )

    if symptom_met:
        status = "met"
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
        "depressed_mood_or_anhedonia": core,
        "same_period": same_period,
        "duration_two_weeks": two_weeks,
        "impairment": impairment,
        "rule_out_excluded": excluded,
        "exclusion_status": exclusions["status"],
    }


def evaluate_major_depressive_episode(answers: dict[str, Any]) -> bool:
    """
    MDE (DSM-aligned screening):
    - ≥5 symptom domains (appetite/weight and psychomotor each count once)
    - depressed mood and/or anhedonia
    - symptoms in the same period (D19 YES)
    - ≥14 days (D20 YES, or M03 duration ≥14)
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
    """True when bipolar block is open but key activation items are unanswered."""
    if _activation_block_state(features) != "open":
        return False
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
    return any(not _feature_present(features, f) for f in needed)


def manic_gate_criteria(features: dict[str, Any]) -> dict[str, Any]:
    elevated, irritable, increased_energy = _activation_core(features)
    core = (elevated or irritable) and increased_energy
    duration = _as_int_days(features.get("activation_duration_days"))
    hospitalized = features.get("activation_hospitalization") == "PRESENT"
    duration_ok = duration >= 7 or hospitalized
    assoc_ok = _assoc_threshold_met(features, elevated, irritable) if core else False
    # Marked impairment is the activation-period item (B20), not F07.
    marked_impairment = features.get("activation_marked_impairment") == "PRESENT"
    psychosis = features.get("activation_psychosis") == "PRESENT"
    severity = marked_impairment or hospitalized or psychosis
    met = bool(core and duration_ok and assoc_ok and severity)

    block = _activation_block_state(features)
    if block == "closed":
        status = "not_met"
    elif met:
        status = "met"
    elif block == "unknown":
        status = "unknown_incomplete"
    elif _activation_assessment_incomplete(features):
        status = "unknown_incomplete"
    elif psychosis and core and assoc_ok and not duration_ok:
        # Psychosis during a clear activated episode → mania under review.
        status = "candidate"
    elif core and assoc_ok and severity and not duration_ok:
        status = "candidate"
    elif core or duration > 0 or severity:
        # Enough negatives answered to reject full mania.
        status = "not_met" if not _activation_assessment_incomplete(features) else "unknown_incomplete"
    else:
        status = "not_met"

    return {
        "met": met,
        "status": status,
        "core": core,
        "duration_days": duration,
        "duration_or_hospitalization": duration_ok,
        "associated_ok": assoc_ok,
        "associated_count": count_activation_associated(features),
        "severity": severity,
        "psychosis": psychosis,
    }


def evaluate_manic_episode(answers: dict[str, Any]) -> bool:
    """
    Manic episode (DSM-aligned screening):
    - (elevated/expansive OR irritable) AND increased energy/activity
    - duration ≥7 days OR hospitalization
    - ≥3 associated symptoms (≥4 if irritable only)
    - marked impairment (B20) OR hospitalization OR psychosis
    """
    features = features_from_answers(answers)
    return bool(manic_gate_criteria(features)["met"])


def hypomanic_gate_criteria(features: dict[str, Any]) -> dict[str, Any]:
    elevated, irritable, increased_energy = _activation_core(features)
    core = (elevated or irritable) and increased_energy
    duration = _as_int_days(features.get("activation_duration_days"))
    duration_ok = duration >= 4
    # Observable change from usual self (B04).
    observable = features.get("activation_baseline_change") == "YES"
    assoc_ok = _assoc_threshold_met(features, elevated, irritable) if core else False
    hospitalized = features.get("activation_hospitalization") == "PRESENT"
    psychosis = features.get("activation_psychosis") == "PRESENT"
    marked_impairment = features.get("activation_marked_impairment") == "PRESENT"
    # Hypomania must NOT meet mania severity markers.
    mania_severity = hospitalized or psychosis or marked_impairment
    met = bool(core and duration_ok and observable and assoc_ok and not mania_severity)

    # Hypomania "candidate": would meet hypomania except mania-severity markers
    # (especially psychosis) — used by the evaluate-mania decision-table row.
    candidate = bool(
        core and duration_ok and observable and assoc_ok and mania_severity
    )

    block = _activation_block_state(features)
    if block == "closed":
        status = "not_met"
    elif met:
        status = "met"
    elif block == "unknown":
        status = "unknown_incomplete"
    elif _activation_assessment_incomplete(features):
        status = "unknown_incomplete"
    elif candidate:
        status = "candidate"
    else:
        status = "not_met"

    return {
        "met": met,
        "status": status,
        "core": core,
        "duration_days": duration,
        "duration_ok": duration_ok,
        "observable_change": observable,
        "associated_ok": assoc_ok,
        "associated_count": count_activation_associated(features),
        "mania_severity_present": mania_severity,
        "candidate": candidate,
        "psychosis": psychosis,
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
}


def _episode_bundle(features: dict[str, Any]) -> dict[str, Any]:
    mde = mde_gate_criteria(features)
    mania = manic_gate_criteria(features)
    hypomania = hypomanic_gate_criteria(features)
    exclusions = exclusion_gate_criteria(features)
    return {
        "mde": mde,
        "mania": mania,
        "hypomania": hypomania,
        "exclusions": exclusions,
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
    When the interview route is 100% answered, never leave Incomplete assessment.

    Map residual gaps to a final engine label clinicians can act on.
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
    bipolar_cleared = mania.get("status") == "not_met" and hypo.get("status") == "not_met"

    if excl_status == "possible_causal":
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
    if has_hypo and mde_symptom:
        return ["Bipolar II"]
    if has_hypo:
        return ["Longitudinal review"]
    if excl_status == "unsure":
        return ["Criteria not established"]
    return ["None"]


def determine_diagnosis(answers: dict[str, Any]) -> list[str]:
    """
    Provisional screening labels from the diagnostic decision table.

    Priority (highest first):
      1. Causality hold (YES contributor, or answered UNSURE while episode in play)
      2. Psychosis during activation → reject hypomania; evaluate mania
      3. Mania met → Bipolar I (longitudinal precedence if hypomania also)
      4. Hypomania + MDE → Bipolar II
      5. Hypomania without MDE → longitudinal review
      6. MDE met + bipolar unknown → complete bipolar assessment
      7. MDE met + bipolar cleared negative → MDD
      8. Subthreshold MDE → criteria not established
      9. Incomplete poles / unanswered exclusions → incomplete assessment
         (only while the Mood MVP route is not yet 100% answered)
      10. Else → None

    When the route is fully answered, Incomplete assessment is remapped to a
    final label (Criteria not established / Causality hold / None / …).
    """
    features = features_from_answers(answers)
    bundle = _episode_bundle(features)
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

    # Row 6 — causality hold when a contributor is endorsed YES.
    if excl_status == "possible_causal":
        return ["Causality hold"]

    # Row 8 — psychosis during activated episode + hypomania candidate.
    if (
        not has_mania
        and hypo.get("psychosis")
        and (hypo_status == "candidate" or hypo.get("candidate"))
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
    bipolar_cleared_negative = mania_status == "not_met" and hypo_status == "not_met"

    # Row 5 — do not finalize MDD while bipolar assessment incomplete.
    if mde_symptom and bipolar_unknown:
        if route_complete:
            return _resolve_incomplete_when_route_complete(bundle)
        return ["Complete bipolar assessment"]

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


def build_diagnosis_report(answers: dict[str, Any]) -> dict[str, Any]:
    """
    Full provisional report for the clinician packet / session state.
    """
    features = features_from_answers(answers)
    bundle = _episode_bundle(features)
    mde = bundle["mde"]
    mania = bundle["mania"]
    hypomania = bundle["hypomania"]
    exclusions = bundle["exclusions"]
    # Pass original answers (not flattened features) so route-completeness
    # can suppress Incomplete assessment after 100% coverage.
    labels = determine_diagnosis(answers)
    primary = labels[0] if labels else "None"
    # Map longitudinal BP-I variant to the stable Bipolar I primary for session storage
    # while preserving the decision-table engine_result wording.
    storage_primary = "Bipolar I" if primary == "Bipolar I longitudinal" else primary
    engine_result = _ENGINE_RESULTS.get(primary, primary)
    return {
        "primary": storage_primary,
        "labels": [storage_primary] if storage_primary == "Bipolar I" and primary == "Bipolar I longitudinal" else labels,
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
        "statuses": {
            "mde": mde.get("status"),
            "mania": mania.get("status"),
            "hypomania": hypomania.get("status"),
            "exclusions": exclusions.get("status"),
        },
        "criteria": {
            "major_depressive_episode": mde,
            "manic_episode": mania,
            "hypomanic_episode": hypomania,
            "exclusions": exclusions,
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
}

_FUNCTION_LABELS = {
    "NONE_OR_MINIMAL": "minimal / none",
    "CLEAR_BUT_MANAGEABLE": "moderate (manageable)",
    "MAJOR_DISRUPTION": "major disruption",
    "UNCERTAIN": "uncertain",
}


def _present(features: dict[str, Any], feature: str) -> bool:
    return features.get(feature) == "PRESENT"


def _status_row(ok: bool, text: str) -> dict[str, Any]:
    return {"ok": bool(ok), "text": text}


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
        feature = payload.get("feature") or (
            MVP_QUESTIONS[qid].feature if qid in MVP_QUESTIONS else qid
        )
        label = (
            _MDE_DOMAIN_LABELS.get(feature)
            or _ACTIVATION_DOMAIN_LABELS.get(feature)
            or str(feature).replace("_", " ").capitalize()
        )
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
        elif values:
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
        if qid not in seen and qid in MVP_QUESTIONS:
            order.append(qid)
            seen.add(qid)

    rows: list[dict[str, Any]] = []
    for qid in order:
        payload = answers.get(qid)
        if not isinstance(payload, dict) or payload.get("value") in (None, "", "unknown"):
            continue
        spec = MVP_QUESTIONS.get(qid)
        feature = payload.get("feature") or (spec.feature if spec else qid)
        rows.append(
            {
                "question_id": qid,
                "block": spec.block.value if spec else "",
                "feature": feature,
                "label": (
                    _MDE_DOMAIN_LABELS.get(feature)
                    or _ACTIVATION_DOMAIN_LABELS.get(feature)
                    or str(feature).replace("_", " ")
                ),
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
        elif val_u == "UNSURE":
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
        break

    if qid == "M00":
        decisions.append(f"Entry mood state captured as “{value}”")
    elif qid == "M03":
        days = _as_int_days(value)
        if days >= 14:
            decisions.append(f"Duration ~{days} days — supports ≥2-week MDE duration gate")
        elif days > 0:
            decisions.append(f"Duration ~{days} days — below 14-day MDE duration gate")
        elif val_u == "UNSURE":
            decisions.append("Duration uncertain — clinician should clarify onset")
    elif qid == "D19":
        if val_u == "YES":
            decisions.append("Symptoms clustered in the same period (MDE same-period gate)")
        elif val_u == "NO":
            decisions.append("Symptoms not clearly same-period — weakens MDE clustering")
    elif qid == "D20":
        if val_u == "YES":
            decisions.append("Patient affirmed episode lasted ≥2 weeks")
    elif qid == "F07":
        decisions.append(
            f"Functional impact coded as {_FUNCTION_LABELS.get(val_u, val_u or 'unknown')}"
        )
        if val_u not in {"NONE_OR_MINIMAL", "UNCERTAIN", ""}:
            decisions.append("Counts toward MDE impairment criterion")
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
                decisions.append("Disposition: reports able to keep safe until clinician review")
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
            "Substance contribution: possible — may exclude primary mood episode"
            if val_u == "YES"
            else (
                "Substance contribution: no current evidence"
                if val_u == "NO"
                else "Substance contribution: uncertain"
            )
        )
    elif qid == "MED01":
        decisions.append(
            "Medication contribution flagged for clinician review"
            if val_u == "YES"
            else (
                "No medication contribution endorsed"
                if val_u == "NO"
                else "Medication contribution uncertain"
            )
        )
    elif qid == "MEDC01":
        decisions.append(
            "Medical / neurological contributor flagged for clinician review"
            if val_u == "YES"
            else (
                "No new medical contributor endorsed"
                if val_u == "NO"
                else "Medical contributor uncertain"
            )
        )

    # Episode-level echo when this answer sits inside a completed report.
    if report:
        primary = report.get("primary")
        mde = (report.get("criteria") or {}).get("major_depressive_episode") or {}
        if qid in {"D01", "D02"} and mde.get("depressed_mood_or_anhedonia"):
            decisions.append("Contributes to MDE core symptom gate (mood or anhedonia)")
        if primary and primary != "None" and qid in ("F07", "D19", "D20", "B01"):
            decisions.append(f"Feeds provisional direction: {_DIRECTION_LABELS.get(primary, primary)}")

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
    for qid in list(answers.keys()) + list(MVP_QUESTIONS.keys()):
        if qid in seen or qid not in MVP_QUESTIONS:
            continue
        seen.add(qid)
        candidates.append(qid)

    best_qid = None
    best_len = 0
    for qid in candidates:
        spec = MVP_QUESTIONS.get(qid)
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
        if not key or key in seen or key not in MVP_QUESTIONS:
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
        spec = MVP_QUESTIONS.get(qid)
        payload = answers.get(qid) if isinstance(answers.get(qid), dict) else {}
        payload = payload or {}
        value = payload.get("value")
        pending = value in (None, "", "unknown")
        interrupted = bool(payload.get("safety_interrupt")) or str(
            payload.get("source") or ""
        ) == "safety_interrupt_trigger"
        feature = payload.get("feature") or (spec.feature if spec else "")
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
    report = build_diagnosis_report(answers)
    mde = report["criteria"]["major_depressive_episode"]
    mania = report["criteria"]["manic_episode"]
    hypo = report["criteria"]["hypomanic_episode"]
    exclusions = report["criteria"].get("exclusions") or exclusion_gate_criteria(features)
    primary = report["primary"]
    engine_key = report.get("engine_key") or primary
    engine_result = report.get("engine_result") or _ENGINE_RESULTS.get(
        engine_key, _DIRECTION_LABELS.get(primary, primary)
    )
    statuses = report.get("statuses") or {}

    # Current state (episode framing, not the lifetime label).
    if primary == "Causality hold":
        current_state = "Mood intake — causality review required"
    elif primary == "Evaluate mania":
        current_state = "Activated episode with psychosis — evaluate mania"
    elif primary == "Complete bipolar assessment":
        current_state = "Depressive episode — bipolar assessment incomplete"
    elif primary == "Longitudinal review":
        current_state = "Hypomanic episode history — longitudinal review needed"
    elif primary == "Criteria not established":
        current_state = "Subthreshold mood findings — criteria not established"
    elif primary == "Incomplete assessment":
        current_state = "Mood intake — incomplete assessment"
    elif mania.get("met") or statuses.get("mania") == "met":
        current_state = "Manic episode (historical or current screen)"
    elif mde.get("symptom_met") and hypo.get("met"):
        current_state = "Depressive episode (with historical hypomania)"
    elif mde.get("symptom_met") or mde.get("met"):
        current_state = "Depressive episode"
    elif hypo.get("met"):
        current_state = "Hypomanic episode history"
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
    finalized = primary in {"MDD", "Bipolar I", "Bipolar II"}
    if completeness >= 0.9 and finalized:
        confidence = "High evidence completeness"
    elif completeness >= 0.6:
        confidence = "Moderate evidence completeness"
    else:
        confidence = "Limited evidence completeness"

    # --- MDE checklist ---
    duration_days = _as_int_days(features.get("current_mood_duration_days"))
    duration_text = (
        f"~{duration_days} days"
        if duration_days
        else ("≥14 days affirmed" if mde.get("duration_two_weeks") else "not established")
    )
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
            exclusions.get("status") == "cleared",
            {
                "cleared": "Major causality screens currently negative",
                "possible_causal": (
                    "Causality screen positive — substance / medication / medical"
                ),
                "unsure": "Causality screens answered but still uncertain",
                "unknown": "Causality screens not yet answered",
            }.get(
                exclusions.get("status"),
                "Causality screens not established",
            ),
        ),
    ]

    # --- Historical activation checklist ---
    activation_items: list[dict[str, Any]] = []
    if report.get("bipolar_block_open") or hypo["met"] or mania["met"]:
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
        activation_items.append(
            _status_row(
                core_mood and energy,
                "Elevated/irritable mood + increased energy/activity",
            )
        )
        for key, label in _ACTIVATION_DOMAIN_LABELS.items():
            activation_items.append(_status_row(_present(features, key), label))
        activation_items.append(
            _status_row(
                features.get("activation_baseline_change") == "YES",
                "Observable baseline change",
            )
        )
        activation_items.append(
            _status_row(
                _present(features, "activation_marked_impairment"),
                "Marked impairment",
            )
        )
        activation_items.append(
            _status_row(
                _present(features, "activation_hospitalization"),
                "Hospitalization",
            )
        )
        activation_items.append(
            _status_row(
                _present(features, "activation_psychosis"),
                "Psychosis",
            )
        )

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
    def _rule_out_line(feature: str) -> str:
        v = features.get(feature)
        if v == "YES":
            return "possible — needs clinician review"
        if v == "NO":
            return "no current evidence"
        if v == "UNSURE":
            return "uncertain"
        return "not asked / not established"

    rule_outs = {
        "substance": _rule_out_line("possible_substance_contribution"),
        "medication": _rule_out_line("possible_medication_contribution"),
        "medical": _rule_out_line("possible_medical_condition_contribution"),
    }

    unresolved: list[str] = []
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
        if report.get("bipolar_block_open") and not (
            isinstance(answers.get("B03"), dict) and answers["B03"].get("value") not in (None, "")
        ):
            unresolved.append("Exact historical activation duration may need verification")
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
            "possible_causal": "POSSIBLE CAUSAL",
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
            "met": bool(mde.get("met")),
            "symptom_met": bool(mde.get("symptom_met")),
            "status": mde.get("status"),
            "domain_count": mde.get("domain_count", 0),
            "items": mde_items,
            "domains": domain_rows,
        },
        "activation": {
            "shown": bool(activation_items),
            "items": activation_items,
            "mania_status": mania.get("status"),
            "hypomania_status": hypo.get("status"),
        },
        "statuses": {
            "mde": statuses.get("mde") or mde.get("status"),
            "mania": statuses.get("mania") or mania.get("status"),
            "hypomania": statuses.get("hypomania") or hypo.get("status"),
            "exclusions": statuses.get("exclusions") or exclusions.get("status"),
        },
        "rule_result": {
            "hypomanic_episode": _status_label(hypo.get("status")),
            "manic_episode": (
                "MET"
                if mania.get("status") == "met"
                else "CANDIDATE"
                if mania.get("status") == "candidate"
                else "NOT ESTABLISHED"
            ),
            "lifetime_mania": (
                "MET"
                if mania.get("status") == "met"
                else "CANDIDATE"
                if mania.get("status") == "candidate"
                else "NOT ESTABLISHED"
            ),
            "current_mde": _status_label(mde.get("status")),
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

