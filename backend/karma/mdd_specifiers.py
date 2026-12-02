"""A common projection of existing specifier assessments, without new criteria."""
from copy import deepcopy

LABELS = {
    "anxious_distress": "with anxious distress", "mixed_features": "with mixed features",
    "psychotic_features": "with psychotic features", "seasonal_pattern": "with seasonal pattern",
    "peripartum_onset": "with peripartum onset",
}
STATUS = {
    "deferred": "deferred",
    "supported": "supported", "not_supported": "not_supported", "screen_negative": "not_supported",
    "not_triggered": "not_supported", "not_applicable": "not_applicable", "not_assessed": "not_assessed",
    "episode_not_identified": "insufficient_evidence", "insufficient_evidence": "insufficient_evidence",
    "requires_clinician_assessment": "requires_clinician_review", "requires_clinician_review": "requires_clinician_review",
    "held_for_competing_explanation_review": "requires_clinician_review",
}


def build_mdd_specifiers(report, answers):
    statuses = report.get("statuses") or {}
    applicable = bool((report.get("criteria", {}).get("major_depressive_episode") or {}).get("symptom_met")
        and statuses.get("lifetime_mania") == "not_met" and statuses.get("hypomania") == "not_met")
    temporal = (report.get("episode_context") or {}).get("depression_timing", "not_assessed")
    temporal = {"uncertain": "unresolved", "not_assessed": "unresolved"}.get(temporal, temporal)
    rows = []
    labels = {**LABELS}
    for identifier in ("melancholic_features", "atypical_features", "catatonia"):
        if identifier in (report.get("additional_specifiers") or {}):
            labels[identifier] = "with " + identifier.replace("_", " ")
    for identifier, label in labels.items():
        source = ((report.get("additional_specifiers") or {}).get(identifier) if identifier in (report.get("additional_specifiers") or {})
            else (report.get("context_specifiers") or {}).get(identifier) if identifier in {"seasonal_pattern", "peripartum_onset"} else report.get(identifier))
        source = source or {}
        original_status = source.get("status", "not_assessed")
        status = STATUS.get(original_status, "insufficient_evidence")
        scope = source.get("episode_scope") or "assessed_depression"
        missing = list(source.get("missing_information") or [])
        missing_ids = list(source.get("missing_question_ids") or [])
        evidence = []
        seen = set()

        def patient(qid, item=None):
            if not qid or qid in seen:
                return
            payload = answers.get(qid)
            item = item or {}
            if not isinstance(payload, dict) and not item:
                return
            payload = payload if isinstance(payload, dict) else {}
            evidence.append({"question_id": qid, "source": "patient",
                "value": payload.get("value", item.get("value", item.get("state"))),
                "evidence": item.get("evidence") or payload.get("evidence") or payload.get("raw") or ""})
            seen.add(qid)

        for item in source.get("items") or []:
            patient(item.get("question_id"), item)
        for item in (source.get("evidence") or []) + (source.get("episode_history_evidence") or []):
            patient(item.get("question_id"), item)
        for qid in source.get("evidence_question_ids") or []:
            patient(qid)
        if identifier == "mixed_features":
            suffix = "DEP" if scope == "assessed_depression" else "ACT"
            for qid in (f"MX01_{suffix}", f"MX03_{suffix}", "MX02_DEP" if suffix == "DEP" else None):
                patient(qid)
            if status == "supported" and scope == "assessed_depression" and source.get("distinct_activation_history") not in {"YES", "NO"}:
                status = "requires_clinician_review"
                missing.append("Clarify independent lifetime activation history (MX02_DEP) before applying the MDD mixed-features label")
        reviews = []
        if source.get("review"):
            reviews.append((source["review"], "CLINICIAN_" + identifier.upper() + "_ASSESSMENT", None))
        if identifier == "psychotic_features":
            if source.get("effective_timing_review"):
                reviews.append((source["effective_timing_review"], "PSYCHOSIS_COMPETING_EXPLANATION", None))
            congruence = source.get("mood_congruence") or {}
            if congruence.get("review"):
                reviews.append((congruence["review"], "MOOD_CONGRUENCE", "P04"))
        for review, review_id, qid in reviews:
            evidence.append({"question_id": qid, "review_id": review_id, "source": "clinician",
                "value": review.get("finding", review.get("decision")), "evidence": review.get("rationale") or "",
                "clinician_id": review.get("clinician_id"), "valid": review.get("valid", False),
                "stale": review.get("stale", False), "findings": {
                    key: deepcopy(review[key]) for key in ("timing_findings", "onset_phase", "onset_interval", "onset_unit", "onset_timing") if key in review
                }})
            if isinstance(review.get("findings"), dict):
                evidence[-1]["clinical_findings"] = deepcopy(review["findings"])
        if original_status == "deferred":
            status = "deferred"
        elif not applicable or scope != "assessed_depression" and not (identifier == "seasonal_pattern" and scope == "longitudinal" and source.get("target_disorder") == "MDD"):
            status = "not_applicable"
        elif status == "supported" and report.get("primary") != "MDD":
            status = "requires_clinician_review"
            missing.append("Primary MDD formulation is held or unresolved; do not apply this as an established MDD specifier")
        missing.extend(source.get("conflicts") or [])
        if missing_ids:
            missing.append("Unresolved question items: " + ", ".join(missing_ids))
        row = {"id": identifier, "label": label, "status": status, "criteria_status": original_status,
            "episode_scope": scope, "temporal_status": source.get("temporal_status", temporal) if scope == "longitudinal" else temporal,
            "evidence": evidence, "evidence_question_ids": list(dict.fromkeys(item["question_id"] for item in evidence if item.get("question_id"))),
            "missing_information": list(dict.fromkeys(missing)), "missing_question_ids": missing_ids,
            "requires_clinician_validation": True}
        if identifier == "psychotic_features":
            row["mood_congruence"] = deepcopy(source.get("mood_congruence"))
        rows.append(row)
    return {"schema_version": "mdd_specifiers_v1", "applicable": applicable,
        "episode_scope": "assessed_depression", "temporal_status": temporal,
        "assessments": rows, "supported": [deepcopy(row) for row in rows if row["status"] == "supported"],
        "unresolved": [deepcopy(row) for row in rows if row["status"] in {"insufficient_evidence", "requires_clinician_review", "not_assessed"}]}
