"""Mixed-feature assessment confined to one identified mood episode."""

from .mood_mvp_questions import MIXED_QUESTIONS, MIXED_SYMPTOMS


def _value(answers: dict, qid: str):
    payload = answers.get(qid)
    return payload.get("value") if isinstance(payload, dict) else payload


def _existing_overlap_hint(answers: dict, scope: str) -> bool:
    if scope == "assessed_depression":
        from .depressive_details import collect_details
        energy = collect_details(answers)["D03"]["findings"]["energy_direction"]
        return energy["value"] == "INCREASED" and not energy["conflict"]
    if _value(answers, "B23") == "CURRENT" and _value(answers, "D21") == "CURRENT":
        return any(_value(answers, qid) == "PRESENT" for qid in MIXED_SYMPTOMS["ACT"])
    return False


def derive_mixed_features(answers: dict, scope: str | None) -> dict:
    suffix = "DEP" if scope == "assessed_depression" else "ACT"
    items = []
    if scope:
        for base in MIXED_SYMPTOMS[suffix]:
            qid = f"MX_{base}_{suffix}"
            payload = answers.get(qid) or {}
            evidence = ""
            if isinstance(payload, dict):
                evidence = payload.get("evidence") or payload.get("raw") or ""
            state = {"PRESENT": "present", "ABSENT": "absent", "UNCERTAIN": "uncertain"}.get(_value(answers, qid), "not_assessed")
            items.append({
                "question_id": qid, "base_question_id": base,
                "question": MIXED_QUESTIONS[qid].text, "state": state,
                "evidence": evidence,
            })
    confirmed = sum(item["state"] == "present" for item in items)
    possible = sum(item["state"] != "absent" for item in items)
    gate_id, observable_id = f"MX01_{suffix}", f"MX03_{suffix}"
    gate, observable = _value(answers, gate_id), _value(answers, observable_id)
    branch_open = bool(scope) and (
        gate in {"YES", "UNSURE"} or confirmed > 0 or _existing_overlap_hint(answers, scope)
    )
    conflicts = []
    if gate == "NO" and confirmed >= 3:
        conflicts.append("Overlap was denied, but at least three episode-specific opposite-pole symptoms were endorsed. Clarify the discrepancy.")
    status = (
        "episode_not_identified" if scope is None
        else "not_assessed" if gate is None and not branch_open
        else "screen_negative" if not branch_open
        else "insufficient_evidence" if conflicts
        else "not_supported" if possible < 3 or observable == "NO"
        else "supported" if confirmed >= 3 and observable == "YES"
        else "insufficient_evidence"
    )
    missing = []
    if scope and gate is None:
        missing.append(gate_id)
    if branch_open:
        missing.extend(item["question_id"] for item in items if item["state"] in {"uncertain", "not_assessed"})
        if possible >= 3 and observable not in {"YES", "NO"}:
            missing.append(observable_id)
        if suffix == "DEP" and possible >= 3 and _value(answers, "MX02_DEP") not in {"YES", "NO"}:
            missing.append("MX02_DEP")
    return {
        "status": status, "episode_scope": scope, "branch_open": branch_open,
        "overlap_response": gate, "observable_change": observable,
        "distinct_activation_history": _value(answers, "MX02_DEP") if scope == "assessed_depression" else None,
        "confirmed_count": confirmed, "possible_count": possible, "required_count": 3,
        "items": items, "missing_question_ids": missing, "conflicts": conflicts,
    }


def mixed_question_route(answers: dict, scope: str) -> list[str]:
    suffix = "DEP" if scope == "assessed_depression" else "ACT"
    result = derive_mixed_features(answers, scope)
    route = [f"MX01_{suffix}"]
    if result["branch_open"]:
        route.extend(item["question_id"] for item in result["items"])
        if result["possible_count"] >= 3 or _value(answers, f"MX03_{suffix}") is not None:
            route.append(f"MX03_{suffix}")
        if suffix == "DEP" and (result["possible_count"] >= 3 or _value(answers, "MX02_DEP") is not None):
            route.append("MX02_DEP")
    return route
