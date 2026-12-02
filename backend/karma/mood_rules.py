"""DSM-aligned Mood MVP diagnostic rules (provisional screening only)."""

from __future__ import annotations

from typing import Any

from .causality import SOURCES, evaluate_exclusions, effective_reviews, evidence_hash, scoped_evidence_hash
from .comorbidity_rules import comorbidity_bundle, comorbidity_labels_met
from .psychosis import evaluate_psychosis_timing, evaluate_episode_psychosis
from .chronic_impact import combine_distress_or_impairment

ASSESSMENT_VERSION = "mood-specifier-comorbidity-1"

from .mood_mvp_questions import (
    ACTIVATION_ASSOCIATED_DOMAINS,
    MDE_DOMAINS,
    MVP_QUESTIONS,
    KNOWN_QUESTIONS,
    LEGACY_MOOD_ROUTE,
    HYPOMANIA_ROUTES,
    EPISODE_REVIEW_ROUTES,
    EPISODE_TIMING_ROUTES,
    ANXIOUS_DISTRESS_ROUTES,
    MIXED_FEATURES_ROUTES,
    DIAGNOSTIC_BOUNDARY_ROUTE,
    DIAGNOSTIC_BOUNDARY_ROUTES,
    CAUSAL_TIMELINE_ROUTES,
    MDD_COURSE_ROUTES,
    MDD_DISTRESS_ROUTES,
    MDD_DETAILS_ROUTES,
    MDD_CONTEXT_ROUTES,
    MOOD_EPISODE_ROUTES,
    PDD_FREQUENCY_ROUTES,
    PDD_DURATION_ROUTES,
    PDD_FEATURES_ROUTES,
    PDD_GAPS_ROUTES,
    PDD_IMPACT_ROUTES,
    PDD_COURSE_ROUTE,
    PDD_COURSE_ROUTES,
    PDD_RESULT_ROUTE,
    PDD_RESULT_ROUTES,
    PDD_REVIEW_ROUTES,
    MANIA_SCREEN_ROUTES,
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


def mde_gate_criteria(features: dict[str, Any], causality_reviews: dict[str, Any] | None = None, *, allow_distress: bool = True) -> dict[str, Any]:
    """Breakdown of Major Depressive Episode criteria (for packet / debug)."""
    domain_count = count_mde_domains(features)
    possible_domains = _possible_domain_count(features, MDE_DOMAINS)
    count_unresolved = domain_count < 5 <= possible_domains
    depressed = features.get("depressed_mood") == "PRESENT"
    anhedonia = features.get("anhedonia") == "PRESENT"
    core = depressed or anhedonia
    core_findings = {
        qid: _symptom_state(features.get(feature))
        for qid, feature in (("D01", "depressed_mood"), ("D02", "anhedonia"))
    }
    core_status = "met" if core else "not_met" if all(
        state == "absent" for state in core_findings.values()
    ) else "unresolved"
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
    impairment_finding = impairment if impairment_answered else None
    distress_raw = _tri_state(features, "depressive_distress")
    distress = {"YES": True, "NO": False}.get(distress_raw)
    # Three-valued OR: either positive resolves the criterion; both must be
    # explicitly negative before it can be considered absent.
    distress_or_impairment = combine_distress_or_impairment(impairment_finding, distress)
    eligibility = distress_or_impairment if allow_distress else impairment_finding
    exclusions = evaluate_exclusions(features, causality_reviews, scope="assessed_depression")
    excluded = exclusions["rule_out_excluded"]

    symptom_met = (
        domain_count >= 5
        and core
        and same_period
        and two_weeks
        and eligibility is True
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
        or eligibility is None
    )

    if core_status == "not_met":
        # This mandatory gate is definitively false even if other criteria
        # remain unknown. Preserve those unknown findings; do not call this
        # assessed period an unresolved MDE decision.
        status = "not_met"
    elif symptom_met:
        status = "met"
    elif count_unresolved or critical_missing:
        status = "unknown_incomplete"
    elif core and 2 <= domain_count <= 4 and not gates_incomplete:
        status = "subthreshold"
    elif (
        core
        and domain_count >= 5
        and not gates_incomplete
        and (not same_period or not two_weeks or eligibility is False)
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
        "core_status": core_status,
        "core_findings": core_findings,
        "core_explanation": (
            "The assessed period does not meet major depressive episode criteria because neither depressed mood nor loss of interest was reported."
            if core_status == "not_met" else None
        ),
        "same_period": same_period,
        "duration_two_weeks": two_weeks,
        "impairment": impairment,
        "impairment_finding": impairment_finding,
        "distress": distress,
        "distress_or_impairment": distress_or_impairment,
        "eligibility_policy": "distress_or_impairment" if allow_distress else "legacy_impairment_only",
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
    - clinically significant distress (F08) or functional impairment (F07)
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
    if _tri_state(features, "lifetime_mania_period_identified") == "YES":
        return "open"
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
    scope = "selected_activation_period"
    if legacy in {"NO", "UNSURE", "UNCERTAIN"}:
        scope = "legacy_clustering_needs_review"
    elif (
        _tri_state(features, "lifetime_mania_period_identified") == "YES"
        and not _feature_present(features, "lifetime_mania_period_description")
    ):
        scope = "lifetime_mania_period_not_described"
    return {
        "evidence_scope": scope,
        "period_scope_resolved": scope == "selected_activation_period",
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


def hypomanic_gate_criteria(
    features: dict[str, Any], *, require_functional_change: bool = False,
) -> dict[str, Any]:
    severity_findings = _activation_severity(features)
    elevated, irritable, increased_energy = _activation_core(features)
    core = (elevated or irritable) and increased_energy
    duration = _as_int_days(features.get("activation_duration_days"))
    duration_ok = duration >= 4
    # Observable change from usual self (B04).
    observable = features.get("activation_baseline_change") == "YES"
    functional_change = _tri_state(features, "activation_functional_change")
    functioning_met = not require_functional_change or functional_change == "YES"
    mood_threshold_unresolved = (
        require_functional_change and irritable and not elevated
        and _symptom_state(features.get("elevated_or_expansive_mood")) != "absent"
    )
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
    met = bool(
        core and duration_ok and observable and functioning_met and assoc_ok
        and not mood_threshold_unresolved and severity_absent and period_scope["period_scope_resolved"]
    )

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
    elif require_functional_change and functional_change == "NO":
        status = "not_met"
    elif require_functional_change and (functional_change != "YES" or mood_threshold_unresolved):
        status = "unknown_incomplete"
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
        "functional_change": functional_change,
        "functional_change_required": require_functional_change,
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
    """A selected early episode or an open B01 gate enables activation assessment."""
    return _activation_block_state(features_from_answers(answers)) == "open"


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
    "Psychosis review": "Mood formulation held pending psychosis review",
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


def _episode_bundle(
    features: dict[str, Any],
    causality_reviews: dict[str, Any] | None = None,
    *,
    mood_route_version: str = LEGACY_MOOD_ROUTE,
) -> dict[str, Any]:
    if mood_route_version in EPISODE_REVIEW_ROUTES:
        features = {**features, "_scoped_causality": True}
    if mood_route_version in CAUSAL_TIMELINE_ROUTES:
        features = {**features, "_causal_timeline": True}
    mde = mde_gate_criteria(features, causality_reviews, allow_distress=mood_route_version in MDD_DISTRESS_ROUTES)
    mania = manic_gate_criteria(features)
    hypomania = hypomanic_gate_criteria(
        features, require_functional_change=mood_route_version in HYPOMANIA_ROUTES,
    )
    exclusions = exclusion_gate_criteria(features, causality_reviews)
    return {
        "mde": mde,
        "mania": mania,
        "hypomania": hypomania,
        "exclusions": exclusions,
        "lifetime_mania": _lifetime_mania_status(features, mania, mood_route_version),
    }


def _lifetime_mania_status(features: dict[str, Any], mania: dict[str, Any], mood_route_version: str) -> str:
    """One assessed period cannot clear an unassessed lifetime history."""
    if mania.get("status") == "met":
        return "met"
    if mood_route_version in MANIA_SCREEN_ROUTES:
        screen = _tri_state(features, "lifetime_mania_boundary_screen")
        identified = _tri_state(features, "lifetime_mania_period_identified") == "YES"
        if (
            screen is None or mania["severity_state"] == "present"
            or (screen in {"YES", "UNSURE"} and not identified)
            or (screen == "YES" and mania["severity_state"] == "absent")
        ):
            return "unknown_incomplete"
    if _activation_block_state(features) == "closed":
        return "not_met"
    if (
        mania.get("status") == "not_met"
        and mania.get("period_scope_resolved")
        and features.get("other_activation_periods") == "NO"
    ):
        return "not_met"
    return "unknown_incomplete"


def _mania_review(features: dict[str, Any], mania: dict[str, Any]) -> dict[str, Any]:
    screen = _tri_state(features, "lifetime_mania_boundary_screen")
    findings = [
        {"question_id": qid, "label": label}
        for qid, _, label in _ACTIVATION_SEVERITY_ITEMS
        if mania["severity_findings"][qid] == "present"
    ]
    missing = []
    conflicts = []
    if screen in {"YES", "UNSURE"} and not features.get("lifetime_mania_period_description"):
        missing.append("Identify the activation period raised by the lifetime mania screen (B26–B28)")
    if not mania["met"] and _tri_state(features, "other_activation_periods") in {"YES", "UNSURE"}:
        missing.append("Clarify the other activation periods reported or left uncertain (B25)")
    if screen == "YES" and _tri_state(features, "lifetime_mania_period_identified") == "YES" and mania["severity_state"] == "absent":
        conflicts.append("Lifetime mania screen was positive (B26), but the selected period's boundary findings were denied (B20–B22). Clarify which period or finding prompted the screen.")
    if screen == "NO" and findings:
        conflicts.append("The lifetime mania screen was negative (B26), but the episode-specific assessment recorded a mania-boundary finding. Review the reported discrepancy.")
    if findings and not mania["met"]:
        for key, detail in (
            ("core", "Establish unusually elevated or irritable mood with increased energy/activity in the same period (B05, B16, B07)"),
            ("duration_gate", "Establish mania duration or an applicable hospitalization or psychosis exception (B03, B21, B22)"),
            ("associated_ok", f"Establish the associated symptom threshold ({mania['associated_count']} confirmed, {mania['required_associated_count']} required)"),
            ("observable_change", "Establish observable change from baseline (B04)"),
            ("period_scope_resolved", "Resolve which period the activation findings describe"),
        ):
            if not mania[key]:
                missing.append(detail)
    return {
        "screen": screen,
        "period_description": features.get("lifetime_mania_period_description"),
        "period_timing": mania["timing"],
        "findings": findings,
        "requires_review": bool(missing or conflicts or (findings and not mania["met"])),
        "remaining_criteria": missing,
        "conflicts": conflicts,
    }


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


def mood_route_is_complete(
    answers: dict[str, Any], *, mood_route_version: str = LEGACY_MOOD_ROUTE,
    core_only: bool = False,
    assessment_config: dict | None = None,
) -> bool:
    """
    True when every Mood MVP route item for this answer set has a stored value.

    core_only excludes optional specifier/course questions, using the same
    routing and answer-validity checks as the full interview.

    Only applies to question-id answer payloads (session shape). Flat feature
    maps used in unit tests return False so Incomplete assessment can still be
    asserted on partial feature fixtures.
    """
    from karma.mood_mvp_questions import is_answered, mvp_required_ids, mvp_core_required_ids

    if not answers:
        return False
    has_qid_payload = any(
        isinstance(v, dict) and "value" in v for v in answers.values()
    )
    if not has_qid_payload:
        return False
    required = (mvp_core_required_ids(answers, mood_route_version=mood_route_version) if core_only
        else mvp_required_ids(answers, mood_route_version=mood_route_version, assessment_config=assessment_config))
    return bool(required) and all(is_answered(answers, qid, mood_route_version=mood_route_version,
        assessment_config=assessment_config) for qid in required)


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
    if mde.get("core_status") == "not_met" and bipolar_cleared:
        return ["Criteria not established"]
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


def determine_diagnosis(
    answers: dict[str, Any],
    causality_reviews: dict[str, Any] | None = None,
    *,
    mood_route_version: str = LEGACY_MOOD_ROUTE,
) -> list[str]:
    """
    Provisional screening labels from the diagnostic decision table.

    Priority (highest first):
      1. Causality hold for clinician-adjudicated likely cause (not exposure alone)
      2. Mania-boundary findings during activation → evaluate mania when full criteria are unresolved
      3. Mania met → Bipolar I (longitudinal precedence if hypomania also)
      4. Unassessed lifetime activation history → complete bipolar assessment
      5. Hypomania + MDE with mania excluded → Bipolar II
      5. Hypomania without MDE → longitudinal review
      6. MDE met + bipolar unknown → complete bipolar assessment
      7. MDE met + bipolar cleared negative → MDD
      8. Subthreshold MDE → criteria not established
      9. Incomplete poles / unanswered exclusions → incomplete assessment
         (only while the core diagnostic route is not yet 100% answered)
      10. Else → None

    When the core route is fully answered, Incomplete assessment is remapped to a
    final label (Criteria not established / Causality hold / None / …).

    Met GAD / panic / PTSD / BPD labels append after an established mood
    primary, or become primary when mood is None / criteria not established.
    """
    return _merge_comorbidity_labels(
        answers, _determine_mood_diagnosis(
            answers, causality_reviews, mood_route_version=mood_route_version,
        )
    )


def _determine_mood_diagnosis(
    answers: dict[str, Any],
    causality_reviews: dict[str, Any] | None = None,
    *,
    mood_route_version: str = LEGACY_MOOD_ROUTE,
) -> list[str]:
    features = features_from_answers(answers)
    bundle = _episode_bundle(
        features, effective_reviews(answers, causality_reviews), mood_route_version=mood_route_version,
    )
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
    route_complete = mood_route_is_complete(answers, mood_route_version=mood_route_version,
        core_only=mood_route_version in DIAGNOSTIC_BOUNDARY_ROUTES)

    # A likely-cause hold requires a valid clinician adjudication.
    if excl_status == "likely_causal":
        return ["Causality hold"]

    if (
        mood_route_version in EPISODE_REVIEW_ROUTES and has_hypo and mde_symptom
        and bundle["lifetime_mania"] == "not_met"
    ):
        depression_causes = mde["exclusions"]
        if not excl["cleared"] or not depression_causes["cleared"]:
            return ["Causality hold"]
        psychosis = evaluate_episode_psychosis(features, answers, (causality_reviews or {}).get("psychosis"))
        if psychosis["blocks_bipolar_ii"]:
            return ["Psychosis review"]

    if mood_route_version in MANIA_SCREEN_ROUTES and not has_mania and mania["severity_state"] == "present":
        return ["Evaluate mania"]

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
        if _activation_block_state(features) == "open" or (
            mood_route_version in MANIA_SCREEN_ROUTES
            and _tri_state(features, "lifetime_mania_boundary_screen") in {"YES", "UNSURE"}
        ):
            return ["Complete bipolar assessment"]

    if mood_route_version in DIAGNOSTIC_BOUNDARY_ROUTES or mood_route_version in MIXED_FEATURES_ROUTES:
        from .activation_history import assess_activation_history
        history = assess_activation_history(answers, features, bundle, mood_route_version=mood_route_version)
        if history["blocks_primary"]:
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

    if mood_route_version in EPISODE_REVIEW_ROUTES and mde_symptom and bipolar_cleared_negative:
        psychosis = evaluate_episode_psychosis(features, answers, (causality_reviews or {}).get("psychosis"))
        if psychosis["blocks_mdd"]:
            return ["Psychosis review"]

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

    # A failed mandatory depressive core is a known negative finding, not an
    # unanswered assessment. Lifetime bipolar/causal precedence remains above.
    if mde.get("core_status") == "not_met" and bipolar_cleared_negative:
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


def _episode_exclusion_views(
    answers: dict[str, Any], bundle: dict[str, Any], mood_route_version: str,
) -> dict[str, Any]:
    if mood_route_version not in EPISODE_REVIEW_ROUTES:
        return {}
    from .mood_mvp_questions import causal_scopes_for_answers
    views = {}
    for scope in causal_scopes_for_answers(answers):
        result = bundle["mde"]["exclusions"] if scope == "assessed_depression" else bundle["exclusions"]
        views[scope] = {**result, "evidence_hash": scoped_evidence_hash(answers, scope)}
    return views


def _module_routes(episode_exclusions: dict[str, Any], psychosis: dict[str, Any], mood_route_version: str) -> list[dict[str, Any]]:
    if mood_route_version not in EPISODE_REVIEW_ROUTES:
        return []
    routes = []
    for result in episode_exclusions.values():
        if result["status"] in {"likely_causal", "unsure", "unknown"}:
            task = {
                "module": "Substance/Medical", "episode_scope": result["scope"],
                "status": result["status"], "missing_information": result["missing_information"],
                "evidence": result["details"],
            }
            routes.append(task)
    if psychosis.get("blocks_bipolar_ii") or psychosis["outside_mood_state"] == "present":
        routes.append({
            "module": "Psychosis", "status": psychosis["competing_explanation_status"],
            "missing_information": psychosis["missing_information"],
            "next_discriminator": "Assess whether a competing psychotic disorder better explains the presentation",
        })
    return routes


def _subthreshold_bipolar_differential(
    features: dict[str, Any], bundle: dict[str, Any], mood_route_version: str,
) -> list[dict[str, Any]]:
    hypo = bundle["hypomania"]
    if (
        mood_route_version not in HYPOMANIA_ROUTES
        or bundle["lifetime_mania"] != "not_met"
        or not bundle["mde"]["symptom_met"]
        or not bundle["exclusions"]["cleared"]
        or not hypo["core"] or not hypo["observable_change"]
        or hypo["functional_change"] != "YES" or not hypo["mania_severity_absent"]
        or not hypo["period_scope_resolved"]
        or hypo["status"] == "unknown_incomplete"
    ):
        return []
    short_duration = 1 <= hypo["duration_days"] < 4 and hypo["associated_ok"]
    too_few = (
        hypo["duration_ok"] and 1 <= hypo["associated_count"] < hypo["required_associated_count"]
        and hypo["possible_associated_count"] == hypo["associated_count"]
    )
    if not (short_duration or too_few):
        return []
    reason = (
        "A distinct activated period has the associated-feature threshold but lasts fewer than four consecutive days."
        if short_duration else
        "A distinct activated period lasts at least four consecutive days but has too few associated features."
    )
    return [{
        "diagnosis": "Other specified bipolar and related disorder",
        "priority": 2,
        "status": "CONSIDERATION_ONLY",
        "criteria_established": False,
        "requires_clinician_validation": True,
        "reason": reason,
        "module": "Mood",
        "evidence_question_ids": ["B03", "B04", "B29", "B05", "B16", "B07", "B20", "B21", "B22"],
        "next_discriminators": [
            "Review the selected activation period and lifetime depressive episode together",
            "Verify competing explanations, including contributors to the depressive period",
            "Clinician assessment of the specific subthreshold bipolar presentation",
        ],
    }]


def build_diagnosis_report(
    answers: dict[str, Any],
    causality_reviews: dict[str, Any] | None = None,
    *,
    mood_route_version: str = LEGACY_MOOD_ROUTE,
    patient_age: int | None = None,
    assessment_config: dict | None = None,
) -> dict[str, Any]:
    """
    Full provisional report for the clinician packet / session state.
    """
    from .specifier_config import resolve_config, enabled, deferred_finding, coverage, assessment_summary
    config = resolve_config(assessment_config, mood_route_version)
    full_complete = mood_route_is_complete(answers, mood_route_version=mood_route_version, assessment_config=config)
    features = features_from_answers(answers)
    bundle = _episode_bundle(
        features, effective_reviews(answers, causality_reviews), mood_route_version=mood_route_version,
    )
    mde = bundle["mde"]
    mania = bundle["mania"]
    hypomania = bundle["hypomania"]
    exclusions = bundle["exclusions"]
    psychosis_timing = (
        evaluate_episode_psychosis(features, answers, (causality_reviews or {}).get("psychosis"))
        if mood_route_version in EPISODE_REVIEW_ROUTES else evaluate_psychosis_timing(features)
    )
    mania_review = _mania_review(features, mania) if mood_route_version in MANIA_SCREEN_ROUTES else None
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
    if mood_route_version in HYPOMANIA_ROUTES and bipolar_block_should_open(features):
        if hypomania["functional_change"] not in {"YES", "NO"}:
            clinical_missing.append("Unequivocal functional change during the selected activation period (B29) not assessed or uncertain")
        if (
            features.get("irritable_mood") == "PRESENT"
            and _symptom_state(features.get("elevated_or_expansive_mood")) in {"uncertain", "not_assessed"}
        ):
            clinical_missing.append("Clarify elevated mood (B05) before applying the irritable-only associated-feature threshold")
    if mania_review:
        clinical_missing.extend(mania_review["remaining_criteria"])
        clinical_missing.extend(mania_review["conflicts"])
    if mania["evidence_scope"] == "legacy_clustering_needs_review":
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
        ):
            if features.get(feature) not in known:
                clinical_missing.append(f"Depressive criterion {qid} not assessed or uncertain; further review required")
        if mde["eligibility_policy"] == "distress_or_impairment":
            if mde["distress_or_impairment"] is None:
                clinical_missing.append("Clinically significant distress or impairment remains unresolved; clarify F08 distress and/or F07 functioning for the assessed depressive period")
        elif mde["impairment_finding"] is None:
            clinical_missing.append("Depressive criterion F07 not assessed or uncertain; further review required")
    # Pass original answers (not flattened features) so route-completeness
    # can suppress Incomplete assessment after 100% coverage.
    labels = determine_diagnosis(answers, causality_reviews, mood_route_version=mood_route_version)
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
        assessment_status = (
            "CAUSALITY_REVIEW_REQUIRED" if primary == "Causality hold"
            else "PSYCHOSIS_REVIEW_REQUIRED" if primary == "Psychosis review"
            else "INSUFFICIENT_EVIDENCE"
        )
    episode_exclusions = _episode_exclusion_views(answers, bundle, mood_route_version)
    episode_classification = None
    anxious_distress = None
    mixed_features = None
    mixed_differential = []
    diagnosis_label = {
        "Bipolar II": "Bipolar II disorder",
        "Bipolar I": "Bipolar I disorder",
        "MDD": "Major depressive disorder",
    }.get(storage_primary, storage_primary)
    primary_diagnosis_label = diagnosis_label
    from .activation_history import assess_activation_history
    activation_history = assess_activation_history(answers, features, bundle, mood_route_version=mood_route_version)
    if mood_route_version in DIAGNOSTIC_BOUNDARY_ROUTES:
        clinical_missing.extend(activation_history["missing_information"])
    if mood_route_version in EPISODE_TIMING_ROUTES:
        from .episode_timing import derive_episode_classification
        episode_classification = derive_episode_classification(features, bundle)
        if episode_classification["reason"] in {
            "missing_or_uncertain_end_dates", "overlapping_or_indistinguishable_end_dates",
        }:
            clinical_missing.append("Most recent episode unresolved: clarify the end dates of the assessed depressive and activation periods (D22, B30)")
        if storage_primary == "Bipolar II" and episode_classification["temporal_status"] != "unresolved":
            prefix = "current episode" if episode_classification["temporal_status"] == "current" else "most recent episode"
            diagnosis_label += f", {prefix} {episode_classification['type']}"
        if storage_primary == "MDD" and episode_classification["temporal_status"] == "historical":
            diagnosis_label += ", assessed depressive episode historical"
    if mood_route_version in MIXED_FEATURES_ROUTES and enabled(config, "mixed_features"):
        from .mixed_features import derive_mixed_features
        scope = None
        if episode_classification["temporal_status"] != "unresolved":
            scope = "assessed_depression" if episode_classification["type"] == "depressed" else "assessed_activation"
        mixed_features = derive_mixed_features(answers, scope)
        if mixed_features["missing_question_ids"]:
            clinical_missing.append("Mixed-features evidence remains unresolved: " + ", ".join(mixed_features["missing_question_ids"]))
        clinical_missing.extend(mixed_features["conflicts"])
        pattern = mixed_features["distinct_activation_history"]
        if mood_route_version not in DIAGNOSTIC_BOUNDARY_ROUTES:
            # Saved routes retain their original review-item ordering. New
            # routes surface this core clarification before optional findings.
            clinical_missing.extend(activation_history["missing_information"])
        if mixed_features["status"] == "supported":
            source_cleared = (episode_exclusions.get(scope) or {}).get("cleared", False)
            if source_cleared and storage_primary in {"Bipolar II", "Bipolar I", "MDD"}:
                if scope == "assessed_activation" or pattern in {"YES", "NO"}:
                    diagnosis_label += ", with mixed features"
            if scope == "assessed_depression" and pattern == "NO" and not mania["met"]:
                mixed_differential.append({
                    "diagnosis": "Major depressive disorder with mixed features",
                    "priority": 1, "status": "CONSIDERATION_ONLY", "criteria_established": False,
                    "requires_clinician_validation": True, "module": "Mood",
                    "reason": "Qualifying opposite-pole symptoms during depression; activation reported as confined to depression.",
                    "evidence_question_ids": [item["question_id"] for item in mixed_features["items"]] + ["MX02_DEP", "MX03_DEP"],
                    "next_discriminators": ["Verify the absence of qualifying independent lifetime hypomania or mania", "Review causal explanations and confirm the episode timeline"],
                })
    if not enabled(config, "mixed_features"):
        mixed_features = deferred_finding("mixed_features")
    if mood_route_version in ANXIOUS_DISTRESS_ROUTES and enabled(config, "anxious_distress"):
        from .anxious_distress import derive_anxious_distress
        anxious_distress = derive_anxious_distress(answers, episode_classification)
        if anxious_distress["status"] == "supported" and storage_primary in {"Bipolar II", "Bipolar I", "MDD"}:
            diagnosis_label += ", with anxious distress"
        if anxious_distress["missing_question_ids"]:
            clinical_missing.append(
                "Anxious-distress items remain uncertain or unassessed for the identified episode: "
                + ", ".join(anxious_distress["missing_question_ids"])
            )
        if anxious_distress["status"] == "episode_not_identified":
            clinical_missing.append(
                "Clarify whether the assessed depressive period is current or historical (D21) before assessing episode-specific specifiers"
                if mde["symptom_met"] and not mania["met"] and not hypomania["met"]
                else "Identify the current or most recent episode before assessing anxious distress"
            )
    if not enabled(config, "anxious_distress"):
        anxious_distress = deferred_finding("anxious_distress")
    course_assessment = None
    psychotic_features = None
    if mood_route_version in EPISODE_REVIEW_ROUTES and enabled(config, "psychotic_features"):
        from .psychosis import derive_mdd_psychotic_features
        if "Bipolar I" in config["specifiers"]["psychotic_features"]["implemented_attachments"]:
            from .psychosis import derive_extended_psychotic_features
            psychotic_features = derive_extended_psychotic_features(answers, causality_reviews, psychosis_timing,
                episode_classification, bundle, storage_primary)
        else:
            psychotic_features = derive_mdd_psychotic_features(
                answers, causality_reviews, psychosis_timing,
                applicable=mde["symptom_met"] and bundle["lifetime_mania"] == "not_met" and hypomania["status"] == "not_met",
                held=storage_primary == "Psychosis review",
            )
        psychosis_timing["mood_congruence"] = psychotic_features["mood_congruence"]
        clinical_missing.extend(psychotic_features["missing_information"])
    if not enabled(config, "psychotic_features"):
        psychotic_features = deferred_finding("psychotic_features")
        psychosis_timing["mood_congruence"] = None
    depressive_details = None
    if mood_route_version in MDD_DETAILS_ROUTES:
        from .depressive_details import collect_details
        depressive_details = collect_details(answers)
        for parent, group in depressive_details.items():
            if group["missing_fields"]:
                clinical_missing.append(f"{parent} details unresolved for the assessed depressive period: " + ", ".join(group["missing_fields"]))
            clinical_missing.extend(group["conflicts"])
    if mood_route_version in MDD_COURSE_ROUTES:
        from .mdd_course import derive_mdd_course
        course_assessment = derive_mdd_course(answers, eligible=storage_primary == "MDD")
        clinical_missing.extend(course_assessment["missing_information"])
        if storage_primary == "MDD" and course_assessment["course"] != "not_yet_determined":
            diagnosis_label += ", " + course_assessment["course"].replace("_", " ")
    if storage_primary in {"MDD", "Bipolar I", "Bipolar II"} and psychotic_features and psychotic_features["status"] == "supported":
        congruence = psychotic_features["mood_congruence"]["finding"]
        diagnosis_label += ", " + {
            "MOOD_CONGRUENT": "with mood-congruent psychotic features",
            "MOOD_INCONGRUENT": "with mood-incongruent psychotic features",
        }.get(congruence, "with psychotic features")
    context_specifiers = None
    module_routes = _module_routes(episode_exclusions, psychosis_timing, mood_route_version)
    if mood_route_version in MDD_CONTEXT_ROUTES and (enabled(config, "seasonal_pattern") or enabled(config, "peripartum_onset")):
        from .mdd_context_specifiers import assess_context_specifiers
        context_specifiers = assess_context_specifiers(answers, causality_reviews,
            applicable=mde["symptom_met"] and bundle["lifetime_mania"] == "not_met" and hypomania["status"] == "not_met",
            temporal_status=(episode_classification or {}).get("temporal_status", "unresolved"),
            enabled_specifiers={key for key in ("seasonal_pattern", "peripartum_onset") if enabled(config, key)})
        if enabled(config, "seasonal_pattern") and "Bipolar I" in config["specifiers"]["seasonal_pattern"]["implemented_attachments"]:
            from .seasonal_pattern import assess as assess_seasonal
            context_specifiers["seasonal_pattern"] = assess_seasonal(answers, causality_reviews, storage_primary)
        if enabled(config, "peripartum_onset") and "Bipolar I" in config["specifiers"]["peripartum_onset"]["implemented_attachments"]:
            from .peripartum_onset import assess as assess_peripartum
            context_specifiers["peripartum_onset"] = assess_peripartum(answers, causality_reviews, storage_primary,
                features, bundle, episode_classification, episode_exclusions)
        for specifier, finding in context_specifiers.items():
            clinical_missing.extend(finding["missing_information"])
            if storage_primary in {"MDD", "Bipolar I", "Bipolar II"} and finding["established"] is True:
                diagnosis_label += ", " + finding["label"]
            if finding["status"] in {"insufficient_evidence", "requires_clinician_review"}:
                module_routes.append({"module": "Mood", "route": "CLINICIAN_" + specifier.upper() + "_ASSESSMENT",
                    "specifier": specifier, "episode_scope": finding.get("episode_scope", "assessed_depression"), "status": finding["status"],
                    "missing_information": finding["missing_information"]})
    elif mood_route_version in MDD_CONTEXT_ROUTES:
        context_specifiers = {key: deferred_finding(key) for key in ("seasonal_pattern", "peripartum_onset")}
    from .episode_timing import assessed_activation_episode
    from .bipolar_remission import assess_remission
    assessed_activation = assessed_activation_episode(features, bundle)
    extended_remission = "MDD" in config["specifiers"]["remission"]["implemented_attachments"]
    remission = (assess_remission(answers, causality_reviews, features, bundle,
        enabled=mood_route_version in MOOD_EPISODE_ROUTES) if enabled(config, "remission") and not extended_remission
        else deferred_finding("remission"))
    clinical_missing.extend(remission["missing_information"])
    if remission["applicable"]:
        module_routes.append({"module": "Mood", "route": "CLINICIAN_BIPOLAR_REMISSION_ASSESSMENT",
            "status": remission["status"], "missing_information": remission["missing_information"]})
    if remission["remission"]:
        episode_classification = {"type": "remission", "temporal_status": "current",
            "remission": remission["remission"], "reason": "clinician_confirmed_remission",
            "evidence_question_ids": [item["question_id"] for item in remission["evidence"] if not item.get("stale")]}
        if storage_primary == "Bipolar I":
            # Episode-specific historical findings must not survive as
            # current specifier labels after selecting present remission.
            diagnosis_label = "Bipolar I disorder, in " + remission["remission"] + " remission"
        clinical_missing = [x for x in clinical_missing if x != "Identify the current or most recent episode before assessing anxious distress"]
        if anxious_distress and anxious_distress["status"] != "deferred":
            anxious_distress.update(status="not_applicable", episode_type="remission", temporal_status="current")
        if mixed_features and mixed_features["status"] != "deferred":
            mixed_features.update(status="not_applicable")
    elif storage_primary == "Bipolar I" and assessed_activation["temporal_status"] == "historical" and (episode_classification or {}).get("temporal_status") == "unresolved":
        diagnosis_label += ", assessed manic episode historical"
        clinical_missing.append("Qualifying past mania is established; current episode remains unresolved. Do not infer remission or automatically assess historical specifiers.")
    for identifier in ("seasonal_pattern", "peripartum_onset"):
        finding = (context_specifiers or {}).get(identifier) or {}
        if finding.get("established") is True and finding["label"] not in diagnosis_label:
            # Longitudinal patterns and verified onset of the most recent
            # episode can still be described during remission.
            diagnosis_label += ", " + finding["label"]
    from .chronic_mood import assess_chronic_mood
    chronic_mood = assess_chronic_mood(answers, enabled=mood_route_version in PDD_FREQUENCY_ROUTES,
        duration_enabled=mood_route_version in PDD_DURATION_ROUTES, patient_age=patient_age,
        features_enabled=mood_route_version in PDD_FEATURES_ROUTES, gaps_enabled=mood_route_version in PDD_GAPS_ROUTES,
        impact_enabled=mood_route_version in PDD_IMPACT_ROUTES,course_enabled=mood_route_version in PDD_COURSE_ROUTES)
    clinical_missing.extend(chronic_mood["missing_information"])
    from .pdd_result import assess_pdd
    from .adjustment import assess_adjustment
    result_enabled = mood_route_version in PDD_RESULT_ROUTES
    from .chronic_exclusions import assess_exclusions
    chronic_exclusions=assess_exclusions(answers,causality_reviews,enabled=mood_route_version in PDD_REVIEW_ROUTES,age=patient_age)
    pdd = assess_pdd(chronic_mood,enabled=result_enabled,bundle=bundle,episode_exclusions=episode_exclusions,
        psychosis=psychosis_timing,primary=storage_primary,route_complete=full_complete,
        chronic_exclusions=chronic_exclusions if mood_route_version in PDD_REVIEW_ROUTES else None)
    adjustment = assess_adjustment(answers,enabled=result_enabled,chronic=chronic_mood,mde=mde,primary=storage_primary,pdd_core_met=pdd["core_criteria_met"])
    if mood_route_version in PDD_REVIEW_ROUTES:
        from .adjustment import apply_adjustment_review
        adjustment=apply_adjustment_review(adjustment,answers,causality_reviews,enabled=True)
    if result_enabled:
        clinical_missing.extend(pdd["missing_information"])
        clinical_missing.extend(adjustment["missing_information"])
        pdd["alternative_reviews"] = ([{"pathway":"adjustment","status":adjustment["status"],
            "route_ready":adjustment.get("route_ready",False) and adjustment["chronic_reaction_supported"],"reason":"Review the stressor reaction, its chronicity and competing explanations before routing to an adjustment diagnosis."}]
            if answers.get("ST01",{}).get("value") == "YES" else [])
        pdd["missing_information"] = list(dict.fromkeys(pdd["missing_information"]+adjustment["missing_information"]))
        if adjustment.get("route_ready") and adjustment["chronic_reaction_supported"]:
            pdd["alternative_routes"].append({"pathway":"adjustment","reason":"Clinician supported the chronic stressor reaction and excluded a better explanation.","automatic_diagnosis":False})
    adjustment_differential = ([{"diagnosis":"Adjustment disorder","module":"Adjustment","priority":3,
        "status":"CLINICIAN_SUPPORTED" if adjustment.get("route_ready") else "CONSIDERATION_ONLY","criteria_established":adjustment.get("route_ready",False),"requires_clinician_validation":not adjustment.get("route_ready",False),
        "reason":"Clinician reviewed stressor timing, clinical significance and competing explanations." if adjustment.get("route_ready") else "Stressor timing and attributed impairment support review, not a diagnosis; competing explanations require clinician adjudication.",
        "evidence_question_ids":["ST01","ST02","ST03","ST04"],"next_discriminators":adjustment["missing_information"]}]
        if result_enabled and adjustment["status"] in {"possible_adjustment_requires_clinician_review","clinician_supported"} else [])
    from .menstrual_timing import assess_timing
    menstrual_context = assess_timing(answers, mood_route_version)
    clinical_missing.extend("Menstrual timing unresolved: " + item for item in menstrual_context["missing_information"])
    from .menstrual_symptoms import assess_symptoms
    menstrual_symptoms = assess_symptoms(answers, mood_route_version)
    clinical_missing.extend("Premenstrual symptom unresolved: " + item for item in menstrual_symptoms["missing_information"])
    from .menstrual_impact import assess_impact as assess_menstrual_impact
    menstrual_impact = assess_menstrual_impact(answers, mood_route_version)
    clinical_missing.extend(menstrual_impact["missing_information"])
    from .menstrual_differentiation import assess_differentiation
    menstrual_differentiation = assess_differentiation(answers,mood_route_version,bundle=bundle,
        chronic=chronic_mood,pdd=pdd,primary=storage_primary,episode_exclusions=episode_exclusions,timing=menstrual_context)
    clinical_missing.extend(menstrual_differentiation["missing_information"])
    menstrual_differential = ([{"diagnosis":"Premenstrual exacerbation of an underlying disorder","module":"Mood","priority":3,
        "status":"PATTERN_SUPPORTED_DIAGNOSIS_REQUIRES_REVIEW","criteria_established":False,"requires_clinician_validation":True,
        "reason":"Clinically important symptoms persist outside the menstrual symptom window and worsen premenstrually. Underlying disorder criteria and exclusions must be assessed separately.",
        "evidence_question_ids":sorted({source["question_id"] for row in menstrual_differentiation["symptom_comparisons"] if row["value"]=="PERSISTENT_WORSENING" for source in row["sources"]}),"next_discriminators":menstrual_differentiation["missing_information"]}]
        if menstrual_differentiation["premenstrual_exacerbation_pattern"] is True else [])
    from .menstrual_exclusions import assess_exclusions as assess_menstrual_exclusions
    menstrual_exclusions=assess_menstrual_exclusions(answers,mood_route_version,causality_reviews)
    clinical_missing.extend(menstrual_exclusions["missing_information"])
    from .pmdd_result import assess_pmdd
    pmdd = assess_pmdd(answers,mood_route_version,timing=menstrual_context,symptoms=menstrual_symptoms,
        impact=menstrual_impact,differentiation=menstrual_differentiation,episode_exclusions=episode_exclusions,
        menstrual_exclusions=menstrual_exclusions if menstrual_exclusions["applicable"] else None,
        route_complete=full_complete)
    clinical_missing.extend(pmdd["missing_information"])
    if pmdd["applicable"]:
        menstrual_differential.append({"diagnosis":"Premenstrual dysphoric disorder","module":"Reproductive/Mood","priority":3,
            "status":pmdd["status"],"criteria_established":False,"requires_clinician_validation":True,
            "reason":pmdd["label"],"evidence_question_ids":sorted({qid for row in pmdd["criteria"] for qid in row["evidence_question_ids"]}),
            "next_discriminators":pmdd["missing_information"]})
    report = {
        "menstrual_exclusions":menstrual_exclusions,
        "pmdd_assessment":pmdd,
        "menstrual_differentiation": menstrual_differentiation,
        "menstrual_impact": menstrual_impact,
        "menstrual_symptoms": menstrual_symptoms,
        "menstrual_context": menstrual_context,
        "chronic_exclusions":chronic_exclusions,
        "pdd_assessment":pdd,
        "adjustment_assessment":adjustment,
        "diagnostic_completion":{"interview_complete":pdd["interview_complete"],
            **({"core_questions_complete":mood_route_is_complete(answers, mood_route_version=mood_route_version, core_only=True)}
               if mood_route_version in DIAGNOSTIC_BOUNDARY_ROUTES else {}),
            "PDD_diagnosis_validated":False,
            **({"PMDD_diagnostically_complete":pmdd["diagnostically_complete"],"PMDD_diagnosis_validated":False} if pmdd["criteria"] else {}),
            "label":"Interview completion records answers; diagnostic certainty and clinician validation are separate."},
        "chronic_mood": chronic_mood,
        "primary": storage_primary,
        "primary_diagnosis_label": primary_diagnosis_label,
        "activation_history": activation_history,
        "context_specifiers": context_specifiers,
        "psychotic_features": psychotic_features,
        "course": course_assessment["course"] if course_assessment else "not_yet_determined",
        "course_assessment": course_assessment,
        "depressive_details": depressive_details,
        "depressive_period_explanation": mde.get("core_explanation"),
        "diagnosis_label": diagnosis_label,
        "episode_classification": episode_classification,
        "assessed_activation_episode": assessed_activation,
        "remission_assessment": remission,
        "anxious_distress": anxious_distress,
        "mixed_features": mixed_features,
        "assessment_version": ASSESSMENT_VERSION,
        "mood_route_version": mood_route_version,
        "assessment_status": assessment_status,
        "assessment_status_label": {
            "PROVISIONAL_DIAGNOSIS": "Provisional diagnosis — assessed-period exclusion screens/review cleared",
            "PROVISIONAL_WITH_UNRESOLVED_EXCLUSIONS": "Provisional — exclusions unresolved",
            "PROVISIONAL_WITH_PSYCHOSIS_DIFFERENTIAL": "Provisional — psychosis outside mood episodes requires clinician differential review",
            "PRIMARY_BIPOLAR_DIAGNOSIS_BLOCKED_BY_CAUSAL_ALTERNATIVE": "Primary bipolar diagnosis held — clinician judged a causal alternative likely",
            "CAUSALITY_REVIEW_REQUIRED": "Causality review required",
            "INSUFFICIENT_EVIDENCE": "Insufficient evidence",
            "PSYCHOSIS_REVIEW_REQUIRED": "Mood formulation held pending psychosis timing and competing-disorder review",
        }[assessment_status],
        "missing_information": list(dict.fromkeys(list(exclusions["missing_information"]) + depression_missing + clinical_missing + psychosis_timing["missing_information"])) if result_enabled else list(exclusions["missing_information"]) + depression_missing + clinical_missing + psychosis_timing["missing_information"],
        "psychosis_timing": psychosis_timing,
        "differential": psychosis_timing["differential"] + mixed_differential + _subthreshold_bipolar_differential(features, bundle, mood_route_version) + adjustment_differential + menstrual_differential,
        "contradictory_evidence": psychosis_timing["contradictory_evidence"] + (mania_review["conflicts"] if mania_review else []) + (mixed_features["conflicts"] if mixed_features else []),
        "mania_review": mania_review,
        "episode_exclusions": episode_exclusions,
        "module_routes": module_routes,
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
        "route_complete": full_complete,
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
            "psychosis_timing": ({key: value for key, value in psychosis_timing.items() if key != "mood_congruence"}
                if mood_route_version in DIAGNOSTIC_BOUNDARY_ROUTES else psychosis_timing),
            "gad": comorbid["gad"],
            "panic_disorder": comorbid["panic"],
            "ptsd": comorbid["ptsd"],
            "borderline_pd": comorbid["bpd"],
        },
    }
    from .mdd_specifiers import build_mdd_specifiers
    report["assessment_config"] = config
    if config["specifiers"]["rapid_cycling"]["implemented_attachments"]:
        from .rapid_cycling import assess
        rapid = assess(answers, causality_reviews, storage_primary) if enabled(config, "rapid_cycling") else deferred_finding("rapid_cycling")
        report["additional_specifiers"] = {"rapid_cycling": rapid}
        if rapid.get("established") is True:
            report["diagnosis_label"] += ", with rapid cycling"
    if config["specifiers"]["melancholic_features"]["implemented_attachments"]:
        from .melancholic_features import assess as assess_melancholic
        melancholic = assess_melancholic(answers, causality_reviews, storage_primary, episode_classification) if enabled(config, "melancholic_features") else deferred_finding("melancholic_features")
        report.setdefault("additional_specifiers", {})["melancholic_features"] = melancholic
        if melancholic.get("established") is True:
            report["diagnosis_label"] += ", with melancholic features"
    from .catatonia import safety_flags
    clinical_flags = safety_flags(answers)
    if clinical_flags:
        report["clinical_review_flags"] = clinical_flags
    if config["specifiers"]["catatonia"]["implemented_attachments"]:
        from .catatonia import assess as assess_catatonia
        catatonia = assess_catatonia(answers, causality_reviews, storage_primary, episode_classification) if enabled(config, "catatonia") else deferred_finding("catatonia")
        report.setdefault("additional_specifiers", {})["catatonia"] = catatonia
        if catatonia.get("established") is True:
            report["diagnosis_label"] += ", with catatonia"
    if config["specifiers"]["atypical_features"]["implemented_attachments"]:
        from .atypical_features import assess as assess_atypical
        atypical = assess_atypical(answers, causality_reviews, target="MDD",
            applicable=storage_primary == "MDD" and (episode_classification or {}).get("type") == "depressed",
            scope="assessed_depression", version=mood_route_version,
            excluded=any((report.get("additional_specifiers", {}).get(key) or {}).get("established") is True for key in ("melancholic_features", "catatonia"))) if enabled(config, "atypical_features") else deferred_finding("atypical_features")
        report.setdefault("additional_specifiers", {})["atypical_features"] = atypical
        if atypical.get("established") is True:
            report["diagnosis_label"] += ", with atypical features"
    from .anxious_distress import chronic_applicable, derive_anxious_distress
    if chronic_applicable(answers, mood_route_version, config):
        chronic_anxiety = derive_anxious_distress(answers, {"type": "chronic_depression", "temporal_status": "assessed_chronic_period"}, chronic=True)
        chronic_anxiety.update(id="anxious_distress", label="with anxious distress", requires_clinician_validation=True,
            diagnosis_confirmed=False, target_disorder="PDD")
        if pdd["status"] != "candidate_requires_clinician_review" and chronic_anxiety["status"] == "supported":
            chronic_anxiety.update(criteria_status="supported", status="requires_clinician_review")
        pdd["specifiers"] = {"anxious_distress": chronic_anxiety}
        report["disorder_specifiers"] = {"PDD": {"diagnosis_status": pdd["status"], "diagnosis_confirmed": False,
            "assessments": [chronic_anxiety]}}
    from .mixed_features import derive_pdd_mixed, pdd_relation
    pdd_mixed = derive_pdd_mixed(answers, episode_classification, pdd["status"], mood_route_version, config, causality_reviews)
    if pdd_mixed:
        pdd.setdefault("specifiers", {})["mixed_features"] = pdd_mixed
        pdd["deferred_assessments"] = [row for row in pdd["deferred_assessments"] if row["id"] not in {"PDD_specific_specifiers", "mixed_features"}]
        group = report.setdefault("disorder_specifiers", {}).setdefault("PDD", {
            "diagnosis_status": pdd["status"], "diagnosis_confirmed": False, "assessments": []})
        group["assessments"].append(pdd_mixed)
    if ("PDD" in config["specifiers"]["psychotic_features"]["implemented_attachments"] and enabled(config, "psychotic_features")
            and chronic_mood["status"] == "supported" and bundle["lifetime_mania"] == "not_met" and hypomania["status"] == "not_met"
            and all(chronic_mood[key]["status"] == "met" for key in ("duration", "associated_features", "persistence", "impact"))):
        from copy import deepcopy
        from .mixed_features import pdd_relation
        pdd_psychosis = deepcopy(psychotic_features)
        relation = pdd_relation(answers, causality_reviews)
        context = psychotic_features["mood_congruence"]
        context["pdd_relationship_required"] = context["episode_scope"] == "assessed_depression" and relation["value"] == "UNSURE"
        review = context.get("review") or {}
        if relation["value"] == "UNSURE" and review.get("valid") and review.get("pdd_period_relation") in {"YES", "NO"}:
            relation = {"value": review["pdd_period_relation"], "evidence": review["rationale"], "source_review_id": "P04"}
        if pdd_psychosis["episode_scope"] != "assessed_depression":
            pdd_psychosis.update(status="relevant_episode_not_identified", reason="Identify the associated depressive episode before attaching this package finding.")
        elif relation["value"] != "YES":
            pdd_psychosis.update(status="not_applicable" if relation["value"] == "NO" else "relevant_period_unresolved",
                reason="The episode is outside the chronic pattern." if relation["value"] == "NO" else "Clarify the episode relationship to the chronic presentation (P04).")
        elif pdd["status"] != "candidate_requires_clinician_review" and pdd_psychosis["status"] == "supported":
            pdd_psychosis.update(criteria_status="supported", status="requires_clinician_review")
        pdd_psychosis.update(target_disorder="PDD", label="Psychotic features in the associated depressive episode",
            diagnosis_confirmed=False, attachment_scope="relevant_depressive_episode", chronic_period_relation=relation,
            attachment_type="client_package_episode_finding", standard_pdd_specifier=False,
            clinical_scope_note="This package finding describes the associated depressive episode; psychotic features is not a formal DSM-5-TR PDD specifier. Clinician validation is required.")
        pdd.setdefault("specifiers", {})["psychotic_features"] = pdd_psychosis
        report.setdefault("disorder_specifiers", {}).setdefault("PDD", {
            "diagnosis_status": pdd["status"], "diagnosis_confirmed": False, "assessments": []})["assessments"].append(pdd_psychosis)
    if (config["specifiers"]["melancholic_features"]["implemented_attachments"] and enabled(config, "melancholic_features")
            and chronic_mood["status"] == "supported" and bundle["lifetime_mania"] == "not_met" and hypomania["status"] == "not_met"
            and all(chronic_mood[key]["status"] == "met" for key in ("duration", "associated_features", "persistence", "impact"))):
        from copy import deepcopy
        from .mixed_features import pdd_relation
        relation = pdd_relation(answers, causality_reviews)
        if relation["value"] == "UNSURE":
            melancholic["review_fields"].append({"id": "pdd_period_relation", "label": "This depressive episode occurred within the longer-term low-mood pattern", "kind": "choice",
                "options": [{"value": "YES", "label": "Yes"}, {"value": "NO", "label": "No"}, {"value": "UNSURE", "label": "Unresolved"}]})
        pdd_mel = deepcopy(melancholic)
        if (episode_classification or {}).get("type") != "depressed":
            pdd_mel.update(status="relevant_episode_not_identified", established=None, reason="Identify the associated depressive episode before attaching this package finding.")
        elif relation["value"] != "YES":
            pdd_mel.update(status="not_applicable" if relation["value"] == "NO" else "relevant_period_unresolved", established=None,
                reason="The episode is outside the chronic pattern." if relation["value"] == "NO" else "Clarify the episode relationship to the chronic presentation.")
        elif pdd["status"] != "candidate_requires_clinician_review" and pdd_mel["status"] == "supported":
            pdd_mel.update(criteria_status="supported", status="requires_clinician_review", established=None)
        pdd_mel.update(target_disorder="PDD", label="Melancholic features in the associated depressive episode", diagnosis_confirmed=False,
            attachment_scope="relevant_depressive_episode", chronic_period_relation=relation, attachment_type="client_package_episode_finding", standard_pdd_specifier=False,
            clinical_scope_note="This package finding describes the associated depressive episode; melancholic features is not a formal DSM-5-TR PDD specifier. Clinician validation is required.")
        pdd.setdefault("specifiers", {})["melancholic_features"] = pdd_mel
        report.setdefault("disorder_specifiers", {}).setdefault("PDD", {
            "diagnosis_status": pdd["status"], "diagnosis_confirmed": False, "assessments": []})["assessments"].append(pdd_mel)
    if (config["specifiers"]["atypical_features"]["implemented_attachments"] and enabled(config, "atypical_features")
            and chronic_mood["status"] == "supported" and bundle["lifetime_mania"] == "not_met" and hypomania["status"] == "not_met"
            and all(chronic_mood[key]["status"] == "met" for key in ("duration", "associated_features", "persistence", "impact"))):
        from .atypical_features import assess as assess_atypical
        pdd_mel_context = pdd.get("specifiers", {}).get("melancholic_features") or {}
        pdd_atypical = assess_atypical(answers, causality_reviews, target="PDD", applicable=True, scope="chronic_depression", version=mood_route_version,
            excluded=(pdd_mel_context.get("established") is True or pdd_mel_context.get("criteria_status") == "supported"
                or (report.get("additional_specifiers", {}).get("catatonia") or {}).get("established") is True and pdd_relation(answers, causality_reviews)["value"] == "YES"),
            underlying_ready=pdd["status"] == "candidate_requires_clinician_review")
        pdd.setdefault("specifiers", {})["atypical_features"] = pdd_atypical
        report.setdefault("additional_specifiers", {})["atypical_features_pdd"] = pdd_atypical
        report.setdefault("disorder_specifiers", {}).setdefault("PDD", {
            "diagnosis_status": pdd["status"], "diagnosis_confirmed": False, "assessments": []})["assessments"].append(pdd_atypical)
    if extended_remission:
        from .remission_extensions import candidates, assess as assess_extended_remission
        remission_contexts = (assess_extended_remission(answers, causality_reviews,
            candidates(answers, mood_route_version, storage_primary, features, bundle, episode_classification, episode_exclusions))
            if enabled(config, "remission") else [])
        report["remission_assessments"] = remission_contexts
        report["remission_assessment"] = next((c for c in remission_contexts if c["target_disorder"] == storage_primary),
            {**deferred_finding("remission"), "status": "not_applicable"} if enabled(config, "remission") else deferred_finding("remission"))
        for finding in remission_contexts:
            report["missing_information"].extend(finding["missing_information"])
            if finding["target_disorder"] == "PDD":
                pdd.setdefault("specifiers", {})["remission"] = finding
                report.setdefault("disorder_specifiers", {}).setdefault("PDD", {
                    "diagnosis_status": pdd["status"], "diagnosis_confirmed": False, "assessments": []})["assessments"].append(finding)
            elif finding["remission"]:
                report["diagnosis_label"] += ", " + finding["label"]
    if (report.get("disorder_specifiers") or {}).get("PDD"):
        pdd_policy_ids = {key for key, policy in config["specifiers"].items() if "PDD" in policy["target_attachments"]}
        pdd["deferred_assessments"] = [row for row in pdd["deferred_assessments"] if row["id"] not in pdd_policy_ids | {"PDD_specific_specifiers"}]
        pdd["deferred_assessments"].extend({"id": key, "state": "not_assessed", "reason": "Optional PDD assessment deferred"}
            for key, policy in config["specifiers"].items() if key in pdd_policy_ids
            and (not policy["enabled"] or "PDD" not in policy["implemented_attachments"]))
        chronic_mood["scope"] = "Chronic criteria and MDE course are assessed separately from the primary mood diagnosis. Causal exclusions and clinician validation remain required; optional specifiers supplement the assessment."
    # Additional assessments and PDD links are available to the common MDD view.
    report["specifiers"] = build_mdd_specifiers(report, answers)
    report["specifier_assessments"] = assessment_summary(report, answers, config)
    report["assessment_coverage"] = coverage(answers, mood_route_version=mood_route_version, assessment_config=config)
    from .pmdd_result import consolidate_formulation
    report["consolidated_formulation"] = consolidate_formulation(report)
    return report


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
    "Psychosis review": "Mood formulation held pending psychosis review",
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


def _findings_inventory(answers: dict[str, Any], *, mood_route_version: str, assessment_config=None) -> list[dict[str, Any]]:
    """Every stored structured answer — value, feature, evidence — for clinician scan."""
    from .mood_mvp_questions import mvp_required_ids, patient_facing_text

    order = mvp_required_ids(answers, mood_route_version=mood_route_version, assessment_config=assessment_config)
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
    if qid in {"PM01", "PM02", "PM03", "PM04"} and (payload or {}).get("menstrual_timing"):
        detail = payload["menstrual_timing"]
        decisions.append(f"Retrospective menstrual timing: {detail.get('value', 'UNSURE')}; exact timing evidence remains separate from the broad screen. Timing alone does not establish PMDD or PME.")
    if qid in {"PM_COMPARE","PM_DEP_REL","PM_ACT_REL","PM_CHRONIC_REL"}:
        decisions.append("Compares whole-cycle persistence/worsening or independence of the already assessed period. Existing disorder criteria and exclusions remain separate; no automatic diagnosis is assigned.")
    if (payload or {}).get("menstrual_impact"):
        decisions.append("Records clinically significant distress or interference attributable to the premenstrual symptoms, independently of episode/chronic impact; does not establish PMDD.")
    if (payload or {}).get("menstrual_symptoms"):
        decisions.append("Records independent premenstrual symptom domains and postmenstrual course; does not copy them into episode or chronic counts or establish PMDD.")
    if qid in {"PM05", "PM06", "PM07", "PM_REVIEW"}:
        decisions.append("Assesses qualifying premenstrual symptom content; each domain counts at most once and the full PMDD diagnosis remains unestablished.")
    if qid == "PM00":
        decisions.append({
            "YES": "Menstrual screening applies; opens PM01 without establishing a cyclical pattern",
            "NO": "Menstrual screening does not apply for the reported past year; skips PM01–PM04",
        }.get(str(value).upper(), "Menstrual applicability unresolved; opens PM01 without inferring absence"))
    elif qid == "PM01" and not (payload or {}).get("menstrual_timing"):
        decisions.append("Screens for repeated premenstrual worsening; YES or UNSURE opens PM02–PM04, NO skips those follow-ups. Screening alone does not establish PMDD.")
    elif qid in {"PM02", "PM03", "PM04"} and not (payload or {}).get("menstrual_timing"):
        decisions.append({
            "PM02": "Records reported improvement after menstruation begins for clinician review",
            "PM03": "Records reported postmenstrual symptom reduction; does not establish minimal symptoms or exclude an underlying disorder",
            "PM04": "Records recurrence screening; use versioned menstrual timing evidence for the previous-year criterion. Does not establish prospective confirmation",
        }[qid] + "; screening evidence only, no PMDD diagnosis assigned")
    if qid=="AGE01":
        decisions.append("Records completed age at assessment for the child/adolescent versus adult chronic-duration threshold and age-appropriate wording; unknown age is never treated as adult and does not add a depressive symptom")
    if qid == "PDD01":
        decisions.append("Records chronic mood frequency separately from D01 and MDE counts; childhood/adolescent irritability is age scoped. The frequency value alone does not establish duration or a PDD diagnosis")
    if qid == "PDD02":
        decisions.append("Records the confirmed chronic pattern's timeline; applies a one-year child/adolescent or two-year adult threshold without changing MDE counts or diagnosing PDD")
    if qid == "PDD03":
        decisions.append("Records the longest interval fully free of chronic mood and associated symptoms; two months exactly is allowed. Does not reuse E03's shortest interval without a full MDE or establish a PDD diagnosis")
    if qid == "PDD04":
        decisions.append("Records PDD-specific MDE course alongside the existing MDD course, using explicit two-year timing and current-MDE evidence; no MDE history or primary MDD label is required to open the branch")
    if qid in {"ST01","ST02","ST03","ST04"}:
        decisions.append("Records a conditional stressor reaction, onset, ongoing consequences or post-stressor persistence. Reuses attributed impact; never diagnoses adjustment disorder from a stressor alone. Competing explanations require clinician review")
    if qid in {"CAT01", "CAT02", "CAT03", "CAT04"}:
        decisions.append("Screens for possible catatonic experiences and their timing/mood relationship; never counts clinical signs or establishes catatonia. Current immobility or mutism remains flagged for clinical review independently of the optional specifier.")
    if qid in {"MEL01", "MEL02", "MEL03"}:
        decisions.append("Records possible melancholic features during the most severe phase; the complete qualifying feature count and temporal criteria require clinician establishment.")
    if qid in {"AT01", "AT04", "AT05"}:
        decisions.append("Records mood reactivity, heavy-limb experiences or longstanding impairing rejection sensitivity for atypical assessment; other qualifying features, frequency and exclusions still require review.")
    if qid in {"RC01", "E06"}:
        decisions.append("Records a rapid-cycling screen or episode-history timeline; only clinically qualified and separated episodes in the twelve-month window count, without changing the primary bipolar diagnosis.")
    if qid in {"REM01", "REM02"}:
        decisions.append("Records current residual symptoms/recovery or its duration relative to the assessed mood episode or chronic depressive period; remission requires clinician determination and leaves the underlying disorder separate")
    if qid in KNOWN_QUESTIONS and KNOWN_QUESTIONS[qid].metadata.get("context_specifier"):
        decisions.append("Collects seasonal or pregnancy/delivery onset evidence for clinician determination; screening alone does not establish a specifier")
    if qid in KNOWN_QUESTIONS and KNOWN_QUESTIONS[qid].metadata.get("detail_parent"):
        decisions.append("Adds quoted directional or quantitative detail to the same depressive-period finding; does not add a symptom domain")
    if qid == "F08":
        decisions.append("Assesses clinically significant distress in the same depressive period; distress OR functional impairment satisfies the MDE impact criterion, without changing the symptom count")
    if qid in {"E04", "E01", "E02", "E03"}:
        decisions.append({
            "E04": "Screens for previous depressive periods; a positive answer alone does not establish a prior major depressive episode",
            "E01": "Records qualifying depressive episodes including the assessed episode; uncertain prior criteria leave course unresolved",
            "E02": "Assesses recovery between depressive episodes; no recovery does not establish separate episodes",
            "E03": "Assesses the shortest recovery interval; recurrence requires at least two consecutive months without a full depressive episode",
        }[qid])
    if qid in {"D22", "B30"}:
        decisions.append("Records bounds for this episode's end date. Overlapping or uncertain dates leave episode recency unresolved.")
    if qid in KNOWN_QUESTIONS and KNOWN_QUESTIONS[qid].metadata.get("anxious_distress"):
        decisions.append("Assesses this anxious-distress symptom on most days of the identified mood episode")
    if qid == "MX02_DEP":
        decisions.append("Clarifies independent activation history for the primary mood diagnosis; the same evidence is reused by mixed features")
    elif qid in KNOWN_QUESTIONS and KNOWN_QUESTIONS[qid].metadata.get("mixed_features"):
        decisions.append("Assesses overlap, eligible opposite-pole symptoms, or distinct activation history for the identified episode")
    spec = KNOWN_QUESTIONS.get(qid)
    if spec and spec.metadata.get("episode_scope") and not (
        spec.metadata.get("anxious_distress") or spec.metadata.get("mixed_features")
    ):
        decisions.append(f"Contributor evidence for the {spec.metadata['episode_scope'].replace('_', ' ')} period only")
        qid = spec.metadata["base_question_id"]
    if qid in {"SUB06", "MED06", "MED07", "MEDC07", "MEDC08", "MEDC09"}:
        decisions.append("Adds exposure or illness timeline and independence evidence for clinician causal review")
    if qid == "MEDC10":
        decisions.append("Establishes whether illness treatment occurred before asking its effect on mood; no or uncertain treatment does not establish a treatment response")
    if qid == "MEDC11":
        decisions.append("Establishes whether illness improvement or recovery occurred before asking about mood persistence after recovery")
    if qid == "P06":
        decisions.append("Records psychotic experiences during the assessed depressive period separately from activation and outside-mood timing")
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
    elif qid == "B26":
        decisions.append(
            "Opens follow-up to identify the period and assess possible mania" if opens_bipolar_block(val_u)
            else "No mania-boundary finding reported on this screen. The lifetime activation screen still follows."
        )
    elif qid == "B27":
        decisions.append(
            "Identifies a period for the early activation assessment" if val_u == "YES"
            else "The period raised by the screen remains unidentified and needs lifetime history review"
        )
    elif qid == "B28":
        decisions.append("Anchors the following activation questions to the period the patient identified")
    elif qid == "B29":
        decisions.append({
            "YES": "Clear functional change confirmed separately from observable change (B04)",
            "NO": "Clear functional change denied; hypomania is not established for this period",
        }.get(val_u, "Functional change remains unresolved; observable change alone cannot establish it"))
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
    mood_route_version: str = LEGACY_MOOD_ROUTE,
    patient_age: int | None = None,
    assessment_config: dict | None = None,
) -> dict[str, Any]:
    """
    Clinician-facing Mood MVP clinical decision support overview.

    Deterministic — no LLM. Built from validated structured answers + mood_rules.
    """
    from .mood_mvp_questions import mvp_required_ids, is_answered

    features = features_from_answers(answers)
    # Pass answer payloads (not flattened features) so 100% route completion
    # can suppress Incomplete assessment.
    report = build_diagnosis_report(answers, causality_reviews, mood_route_version=mood_route_version, patient_age=patient_age,
        assessment_config=assessment_config)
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
    mania_review = report["mania_review"]
    mania_findings = ", ".join(item["label"].lower() for item in (mania_review or {}).get("findings", []))

    # Current state (episode framing, not the lifetime label).
    if primary == "Causality hold":
        current_state = "Mood intake — causality review required"
    elif primary == "Psychosis review":
        current_state = "Mood formulation held pending clinician psychosis review"
    elif primary == "Evaluate mania":
        current_state = f"Evaluate mania — {mania_findings or 'psychosis'} reported during activation"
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
    episode_classification = report["episode_classification"]
    if primary == "Bipolar II" and episode_classification is not None:
        direction = report["diagnosis_label"]
        current_state = (
            report["diagnosis_label"] if episode_classification["temporal_status"] != "unresolved"
            else "Bipolar II disorder — current or most recent episode not yet determined"
        )
    if (report["anxious_distress"] or {}).get("status") == "supported" and primary in {"Bipolar II", "Bipolar I", "MDD"}:
        direction = report["diagnosis_label"]
        current_state = report["diagnosis_label"]
    if (report["mixed_features"] or {}).get("status") == "supported" and primary in {"Bipolar II", "Bipolar I", "MDD"}:
        direction = report["diagnosis_label"]
        current_state = report["diagnosis_label"]

    required = mvp_required_ids(answers, mood_route_version=mood_route_version, assessment_config=report["assessment_config"])
    answered_n = sum(
        1
        for qid in required
        if is_answered(answers, qid, mood_route_version=mood_route_version, assessment_config=report["assessment_config"])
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
        *([_status_row(
            mde["distress_or_impairment"] is True,
            "Clinically significant distress or impairment (F08 / F07): "
            + ("distress present" if mde["distress"] is True else "distress denied" if mde["distress"] is False else "distress unresolved")
            + f"; functional impact: {func_text}",
            state="present" if mde["distress_or_impairment"] is True else "absent" if mde["distress_or_impairment"] is False else "uncertain",
        )] if mde["eligibility_policy"] == "distress_or_impairment" else [
            _status_row(mde.get("impairment"), f"Functional impact: {func_text}")
        ]),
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
        if hypo["functional_change_required"]:
            functional = hypo["functional_change"]
            activation_items.append(_status_row(
                functional == "YES",
                "Unequivocal functional change during this period (B29), assessed separately from observable change (B04)",
                state={"YES": "present", "NO": "absent", "UNSURE": "uncertain"}.get(functional, "not_assessed"),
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
            if not is_answered(answers, qid, mood_route_version=mood_route_version, assessment_config=report["assessment_config"])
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
        if primary in {"None", "Incomplete assessment", "Criteria not established"} and answered_n and mde.get("core_status") != "not_met":
            unresolved.append("Provisional direction not established — criteria incomplete")
        if primary == "Complete bipolar assessment":
            unresolved.append("Complete bipolar / activation assessment before finalizing MDD")
        if primary == "Causality hold":
            unresolved.append("Hold primary mood label pending clinician causality review")
        if primary == "Evaluate mania" or (mania_findings and not mania["met"]):
            unresolved.append(f"Evaluate mania — {mania_findings or 'psychosis'} reported during activation")
        if primary == "Longitudinal review":
            unresolved.append("Hypomania without MDE — needs longitudinal review for Bipolar II")
        if mde.get("depressed_mood_or_anhedonia") and periods["depression_timing"] in {"uncertain", "not_assessed"}:
            unresolved.append("Depressive period timing uncertain/not assessed (D21); do not infer current depression")

    if (report.get("remission_assessment") or {}).get("remission"):
        current_state = "Clinician-confirmed " + report["remission_assessment"]["remission"] + " remission; underlying disorder and assessed period retained"
        direction = report["diagnosis_label"]
    if report["consolidated_formulation"]["includes_menstrual_finding"]:
        direction = report["consolidated_formulation"]["summary"]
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
        "menstrual_differentiation": report.get("menstrual_differentiation"),
        "menstrual_impact": report.get("menstrual_impact"),
        "menstrual_symptoms": report.get("menstrual_symptoms"),
        "menstrual_context": report.get("menstrual_context"),
        "menstrual_exclusions":report.get("menstrual_exclusions"),
        "pmdd_assessment":report.get("pmdd_assessment"),
        "consolidated_formulation":report.get("consolidated_formulation"),
        "pdd_assessment":report.get("pdd_assessment"),
        "adjustment_assessment":report.get("adjustment_assessment"),
        "diagnostic_completion":report.get("diagnostic_completion"),
        "disclaimer": "Provisional result — clinician verification required",
        "current_state": current_state,
        "direction": direction,
        "engine_result": engine_result,
        "primary": primary,
        "primary_diagnosis_label": report["primary_diagnosis_label"],
        "activation_history": report["activation_history"],
        "engine_key": engine_key,
        "assessment_status": report["assessment_status"],
        "assessment_status_label": report["assessment_status_label"],
        "missing_information": list(report["missing_information"]),
        "causality_evidence_hash": report["causality_evidence_hash"],
        "exclusions": exclusions,
        "psychosis_timing": psychosis_timing,
        "mania_review": mania_review,
        "episode_exclusions": report["episode_exclusions"],
        "module_routes": report["module_routes"],
        "differential": report["differential"],
        "contradictory_evidence": report["contradictory_evidence"],
        "episode_context": periods,
        "episode_classification": episode_classification,
        "assessed_activation_episode": report.get("assessed_activation_episode"),
        "remission_assessment": report.get("remission_assessment"),
        "remission_assessments": report.get("remission_assessments"),
        "anxious_distress": report["anxious_distress"],
        "mixed_features": report["mixed_features"],
        "diagnosis_label": report["diagnosis_label"],
        "course": report["course"],
        "course_assessment": report["course_assessment"],
        "depressive_details": report["depressive_details"],
        "depressive_period_explanation": report.get("depressive_period_explanation"),
        "chronic_mood": report.get("chronic_mood"),
        "chronic_exclusions": report.get("chronic_exclusions"),
        "psychotic_features": report["psychotic_features"],
        "context_specifiers": report["context_specifiers"],
        "specifiers": report["specifiers"],
        "assessment_config": report["assessment_config"],
        "assessment_coverage": report["assessment_coverage"],
        "specifier_assessments": report["specifier_assessments"],
        "additional_specifiers": report.get("additional_specifiers"),
        "clinical_review_flags": report.get("clinical_review_flags", []),
        "disorder_specifiers": report.get("disorder_specifiers"),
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
            "core_status": mde.get("core_status"),
            "core_findings": mde.get("core_findings"),
            "distress": mde["distress"],
            "impairment_finding": mde["impairment_finding"],
            "distress_or_impairment": mde["distress_or_impairment"],
            "eligibility_policy": mde["eligibility_policy"],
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
        "findings": _findings_inventory(answers, mood_route_version=mood_route_version, assessment_config=report["assessment_config"]),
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

