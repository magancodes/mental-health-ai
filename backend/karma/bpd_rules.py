"""Borderline personality pattern gate.

Uses the Mood MVP status vocabulary (met | not_met | unknown_incomplete).
Section II profile: enduring course, at least 5 of 9 criteria, pervasiveness,
and impairment. This is provisional screening, not a personality diagnosis.
"""

from __future__ import annotations

from typing import Any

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


def _symptom_state(features: dict[str, Any], key: str) -> str:
    raw = features.get(key)
    if raw is None:
        return "not_assessed"
    value = str(raw).strip().upper()
    if value in {"PRESENT", "YES"}:
        return "present"
    if value in {"ABSENT", "NO"}:
        return "absent"
    if value in {"UNCERTAIN", "UNSURE"}:
        return "uncertain"
    return "uncertain"


def _count_present(features: dict[str, Any], keys: tuple[str, ...]) -> tuple[int, int, bool]:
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


def _gate_tri(features: dict[str, Any], key: str) -> str | None:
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


def bpd_gate_criteria(features: dict[str, Any]) -> dict[str, Any]:
    """Section II borderline pattern from the L-block features."""
    gate = _gate_tri(features, "bpd_enduring_pattern")
    crit_n, crit_possible, crit_unresolved = _count_present(features, _BPD_CRITERIA)
    pervasive = features.get("bpd_pervasiveness") == "YES"
    impair_raw = features.get("bpd_impairment")
    if impair_raw is None:
        impair: bool | None = None
    else:
        impair_value = str(impair_raw).strip().upper()
        if impair_value in _IMPAIRMENT_OK:
            impair = True
        elif impair_value in {"NONE_OR_MINIMAL", "UNCERTAIN"}:
            impair = False
        else:
            impair = None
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
