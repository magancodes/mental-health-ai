"""Deterministic gate criteria for GAD, panic disorder, PTSD, and BPD.

Provisional screening only — mirrors mood_rules status vocabulary
(met | not_met | unknown_incomplete | candidate). Screening instruments
(GAD-7, PDSS, PCL-5) are never consulted here.
"""

from __future__ import annotations

from typing import Any

# Priority when comorbidity is the primary label (no established mood disorder).
COMORBID_PRIMARY_ORDER: tuple[str, ...] = (
    "PTSD",
    "Panic disorder",
    "GAD",
    "Borderline PD",
)

_GAD_ASSOCIATED = (
    "gad_restlessness",
    "gad_fatigability",
    "gad_concentration",
    "gad_irritability",
    "gad_muscle_tension",
    "gad_sleep_disturbance",
)

_PANIC_SYMPTOM_FEATURES = (
    "panic_autonomic",
    "panic_cardiorespiratory",
    "panic_dizziness_derealization",
    "panic_fear_dying_or_losing_control",
)

_BPD_CRITERIA = (
    "bpd_abandonment_fear",
    "bpd_unstable_relationships",
    "bpd_identity_disturbance",
    "bpd_impulsivity",
    "bpd_self_harm_or_suicidality",
    "bpd_affective_instability",
    "bpd_chronic_emptiness",
    "bpd_intense_anger",
    "bpd_stress_paranoia_or_dissociation",
)

_IMPAIRMENT_OK = {"CLEAR_BUT_MANAGEABLE", "MAJOR_DISRUPTION"}


def _present(features: dict[str, Any], key: str) -> bool:
    return features.get(key) == "PRESENT"


def _yes(features: dict[str, Any], key: str) -> bool:
    return features.get(key) == "YES"


def _symptom_state(features: dict[str, Any], key: str) -> str:
    raw = features.get(key)
    if raw is None:
        return "not_assessed"
    value = str(raw).strip().upper()
    if value == "PRESENT":
        return "present"
    if value == "ABSENT":
        return "absent"
    if value in {"UNCERTAIN", "UNSURE"}:
        return "uncertain"
    if value in {"YES"}:
        return "present"
    if value in {"NO"}:
        return "absent"
    return "uncertain"


def _count_present(features: dict[str, Any], keys: tuple[str, ...]) -> tuple[int, int, bool]:
    """Return (present_count, possible_count, unresolved)."""
    present = 0
    possible = 0
    unresolved = False
    for key in keys:
        state = _symptom_state(features, key)
        if state == "present":
            present += 1
            possible += 1
        elif state in {"uncertain", "not_assessed"}:
            possible += 1
            unresolved = True
    return present, possible, unresolved


def _impairment_met(features: dict[str, Any], key: str) -> bool | None:
    raw = features.get(key)
    if raw is None:
        return None
    value = str(raw).strip().upper()
    if value in _IMPAIRMENT_OK:
        return True
    if value in {"NONE_OR_MINIMAL", "UNCERTAIN"}:
        return False
    return None


def _gate_tri(features: dict[str, Any], key: str) -> str | None:
    """Return YES / NO / UNSURE / None for a TRI_STATE gate feature."""
    raw = features.get(key)
    if raw is None:
        return None
    value = str(raw).strip().upper()
    if value in {"YES", "PRESENT"}:
        return "YES"
    if value in {"NO", "ABSENT"}:
        return "NO"
    if value in {"UNSURE", "UNCERTAIN"}:
        return "UNSURE"
    return None


def gad_gate_criteria(features: dict[str, Any]) -> dict[str, Any]:
    gate = _gate_tri(features, "excessive_worry_multiple_domains")
    control = _present(features, "worry_difficult_to_control")
    duration = _yes(features, "worry_duration_six_months")
    assoc_n, assoc_possible, assoc_unresolved = _count_present(features, _GAD_ASSOCIATED)
    impair = _impairment_met(features, "gad_impairment")
    opened = gate in {"YES", "UNSURE"}
    endorsed = gate == "YES"

    if gate == "NO":
        status = "not_met"
        met = False
    elif gate is None:
        status = "not_met"
        met = False
    else:
        core_ok = endorsed and control and duration and assoc_n >= 3 and impair is True
        if core_ok:
            status = "met"
            met = True
        elif opened and (
            assoc_unresolved
            or impair is None
            or features.get("worry_difficult_to_control") in {None, "UNCERTAIN"}
            or features.get("worry_duration_six_months") in {None, "UNSURE"}
            or gate == "UNSURE"
        ):
            status = "unknown_incomplete" if assoc_possible >= 3 or gate == "UNSURE" else "not_met"
            met = False
        else:
            status = "not_met"
            met = False

    return {
        "met": met,
        "status": status,
        "excessive_worry": endorsed,
        "difficult_to_control": control,
        "duration_six_months": duration,
        "associated_count": assoc_n,
        "possible_associated_count": assoc_possible,
        "associated_threshold": 3,
        "impairment": impair is True,
        "count_unresolved": assoc_unresolved,
    }


def panic_gate_criteria(features: dict[str, Any]) -> dict[str, Any]:
    gate = _gate_tri(features, "recurrent_unexpected_panic")
    symptom_n, symptom_possible, symptom_unresolved = _count_present(
        features, _PANIC_SYMPTOM_FEATURES
    )
    peak = _yes(features, "panic_peak_minutes")
    month = _yes(features, "panic_month_concern_or_change")
    opened = gate in {"YES", "UNSURE"}
    endorsed = gate == "YES"

    if gate == "NO" or gate is None:
        status = "not_met"
        met = False
    else:
        # ≥2 of 4 symptom groups (compact operationalization of multi-symptom attacks)
        core_ok = endorsed and symptom_n >= 2 and peak and month
        if core_ok:
            status = "met"
            met = True
        elif opened and (
            symptom_unresolved
            or features.get("panic_peak_minutes") in {None, "UNSURE"}
            or features.get("panic_month_concern_or_change") in {None, "UNSURE"}
            or gate == "UNSURE"
        ):
            status = "unknown_incomplete" if symptom_possible >= 2 or gate == "UNSURE" else "not_met"
            met = False
        else:
            status = "not_met"
            met = False

    return {
        "met": met,
        "status": status,
        "recurrent_unexpected": endorsed,
        "symptom_count": symptom_n,
        "possible_symptom_count": symptom_possible,
        "symptom_threshold": 2,
        "peak_minutes": peak,
        "month_concern_or_change": month,
        "agoraphobic_avoidance": _present(features, "agoraphobic_avoidance"),
        "count_unresolved": symptom_unresolved,
    }


def ptsd_gate_criteria(features: dict[str, Any]) -> dict[str, Any]:
    gate = _gate_tri(features, "qualifying_traumatic_event")
    reexp = _present(features, "ptsd_reexperiencing")
    avoid = _present(features, "ptsd_avoidance")
    numb = _present(features, "ptsd_numbing")
    arousal = _present(features, "ptsd_arousal")
    duration = _yes(features, "ptsd_duration_one_month")
    impair = _impairment_met(features, "ptsd_impairment")
    opened = gate in {"YES", "UNSURE"}
    endorsed = gate == "YES"

    clusters = (reexp, avoid, numb, arousal)
    cluster_n = sum(1 for c in clusters if c)

    if gate == "NO" or gate is None:
        status = "not_met"
        met = False
    else:
        core_ok = endorsed and all(clusters) and duration and impair is True
        if core_ok:
            status = "met"
            met = True
        elif opened and (
            gate == "UNSURE"
            or any(
                features.get(k) in {None, "UNCERTAIN", "UNSURE"}
                for k in (
                    "ptsd_reexperiencing",
                    "ptsd_avoidance",
                    "ptsd_numbing",
                    "ptsd_arousal",
                    "ptsd_duration_one_month",
                    "ptsd_impairment",
                )
            )
        ):
            status = "unknown_incomplete"
            met = False
        else:
            status = "not_met"
            met = False

    return {
        "met": met,
        "status": status,
        "trauma_event": endorsed,
        "reexperiencing": reexp,
        "avoidance": avoid,
        "numbing": numb,
        "arousal": arousal,
        "cluster_count": cluster_n,
        "duration_one_month": duration,
        "impairment": impair is True,
    }


def bpd_gate_criteria(features: dict[str, Any]) -> dict[str, Any]:
    gate = _gate_tri(features, "bpd_enduring_pattern")
    crit_n, crit_possible, crit_unresolved = _count_present(features, _BPD_CRITERIA)
    pervasive = _yes(features, "bpd_pervasiveness")
    impair = _impairment_met(features, "bpd_impairment")
    opened = gate in {"YES", "UNSURE"}
    endorsed = gate == "YES"

    if gate == "NO" or gate is None:
        status = "not_met"
        met = False
    else:
        core_ok = endorsed and crit_n >= 5 and pervasive and impair is True
        if core_ok:
            status = "met"
            met = True
        elif opened and (
            crit_unresolved
            or features.get("bpd_pervasiveness") in {None, "UNSURE"}
            or impair is None
            or gate == "UNSURE"
        ):
            status = "unknown_incomplete" if crit_possible >= 5 or gate == "UNSURE" else "not_met"
            met = False
        else:
            status = "not_met"
            met = False

    return {
        "met": met,
        "status": status,
        "enduring_pattern": endorsed,
        "criterion_count": crit_n,
        "possible_criterion_count": crit_possible,
        "criterion_threshold": 5,
        "pervasiveness": pervasive,
        "impairment": impair is True,
        "count_unresolved": crit_unresolved,
    }


def comorbidity_bundle(features: dict[str, Any]) -> dict[str, Any]:
    return {
        "gad": gad_gate_criteria(features),
        "panic": panic_gate_criteria(features),
        "ptsd": ptsd_gate_criteria(features),
        "bpd": bpd_gate_criteria(features),
    }


def comorbidity_labels_met(features: dict[str, Any]) -> list[str]:
    """Met comorbidity labels in COMORBID_PRIMARY_ORDER."""
    bundle = comorbidity_bundle(features)
    mapping = {
        "PTSD": bundle["ptsd"],
        "Panic disorder": bundle["panic"],
        "GAD": bundle["gad"],
        "Borderline PD": bundle["bpd"],
    }
    return [label for label in COMORBID_PRIMARY_ORDER if mapping[label].get("met")]
