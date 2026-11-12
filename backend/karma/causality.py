"""Exposure evidence and clinician-adjudicated causation for the assessed period.

Patient timelines inform review; they never assign likely causation themselves.
Reviews are bound to the exact structured evidence the clinician reviewed.
"""

from hashlib import sha256
import json
from typing import Any


SOURCES = {
    "substance": ("SUB01", "possible_substance_contribution", (
        ("SUB05", "substance_exposure_details"), ("SUB02", "substance_onset_sequence"),
        ("SUB03", "substance_independent_episodes"), ("SUB04", "substance_cessation_response"),
    )),
    "medication": ("MED01", "possible_medication_contribution", (
        ("MED05", "medication_exposure_details"), ("MED02", "medication_onset_after_change"),
        ("MED03", "medication_cessation_response"), ("MED04", "medication_independent_episodes"),
    )),
    "medical": ("MEDC01", "possible_medical_condition_contribution", (
        ("MEDC06", "medical_condition_details"), ("MEDC02", "medical_condition_history"),
        ("MEDC03", "neurological_symptoms"), ("MEDC04", "medical_treatment_changed_mood"),
        ("MEDC05", "first_mood_episode"),
    )),
}
DECISIONS = {"LIKELY", "UNLIKELY", "UNRESOLVED"}


def evidence_hash(answers: dict[str, Any]) -> str:
    # Hash persisted clinical evidence, not transient UI annotations. This must
    # remain stable through notes._compact_answers and save/reload.
    snapshot = {}
    for qid, payload in answers.items():
        value = payload.get("value") if isinstance(payload, dict) else payload
        if value in (None, "", "unknown"):
            continue
        item = {"value": value}
        if isinstance(payload, dict):
            for key in ("feature", "asked", "evidence", "raw", "source"):
                if payload.get(key):
                    item[key] = str(payload[key])[:400] if key in {"asked", "evidence", "raw"} else payload[key]
            if payload.get("confidence") is not None:
                item["confidence"] = payload["confidence"]
        snapshot[qid] = item
    return sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def effective_reviews(answers: dict[str, Any], reviews: dict[str, Any] | None) -> dict[str, Any]:
    snapshot = evidence_hash(answers)
    result = {}
    for source, review in (reviews or {}).items():
        if source not in SOURCES or not isinstance(review, dict):
            continue
        valid = (
            review.get("source") == "clinician" and bool(review.get("clinician_id"))
            and bool(str(review.get("rationale") or "").strip())
            and review.get("decision") in DECISIONS and review.get("evidence_hash") == snapshot
        )
        result[source] = {**review, "valid": bool(valid), "stale": review.get("evidence_hash") != snapshot}
    return result


def evaluate_exclusions(
    features: dict[str, Any], reviews: dict[str, Any] | None = None,
    *, scope: str | None = None,
) -> dict[str, Any]:
    evidence_scope = "assessed_activation" if str(features.get("lifetime_activation_history")).upper() in {"YES", "UNSURE"} else "assessed_depression"
    scope = scope or evidence_scope
    if scope != evidence_scope:
        # The interview asks one set of health questions for one selected
        # period. Neither a negative screen nor a clinician's adjudication
        # of that period can resolve contributors to a different period.
        reason = "Contributors to the depressive period not assessed; health answers and clinician reviews cover the assessed activation period only"
        details = {
            source: {
                "exposure": None, "state": "unresolved", "reason": reason,
                "follow_up_findings": {}, "temporal_association_evidence": [],
                "independence_evidence": [], "review": None,
                "missing_information": [f"{source.capitalize()}: {reason}"],
            }
            for source in SOURCES
        }
        return {
            "status": "unknown", "blocks_primary_mood_diagnosis": False,
            "rule_out_excluded": False, "possible_causal": False,
            "cleared": False, "unsure": False,
            **{source: None for source in SOURCES},
            "details": details, "unresolved": list(SOURCES),
            "missing_information": [reason], "scope": scope,
            "evidence_scope": evidence_scope,
        }
    details, missing = {}, []
    raw_screens = []
    for source, (screen_qid, feature, followups) in SOURCES.items():
        raw = features.get(feature)
        screen = str(raw).upper() if raw is not None else None
        screen = screen if screen in {"YES", "NO", "UNSURE"} else None
        raw_screens.append(screen)
        review = (reviews or {}).get(source) or {}
        decision = review.get("decision") if review.get("valid") else None
        findings = {qid: features.get(key) for qid, key in followups}
        association, independence = [], []
        sequence = features.get(f"{source}_onset_sequence")
        if sequence == "AFTER" or features.get("medication_onset_after_change") == "YES" and source == "medication":
            association.append("Symptoms reported after exposure/change; chronology alone does not prove cause")
        if sequence == "BEFORE":
            independence.append("Symptoms reported before substance exposure")
        if features.get(f"{source}_independent_episodes") == "YES":
            independence.append("Similar episodes reported without this exposure")
        response = features.get(f"{source}_cessation_response")
        if response in {"RESOLVED", "IMPROVED"}:
            association.append("Improvement after previous cessation/reduction reported; requires clinical interpretation")
        elif response in {"UNCHANGED", "WORSE"}:
            independence.append("Symptoms did not improve after previous cessation/reduction")

        source_missing = []
        if decision == "LIKELY":
            state = "likely_causal"
            reason = "Clinician judged causation likely for the assessed period"
        elif decision == "UNLIKELY":
            state = "cleared"
            reason = "Clinician judged primary causal attribution unlikely for the assessed period"
        elif review or screen != "NO":
            state = "unresolved"
            if review.get("stale"):
                reason = "Evidence changed since clinician review; causation needs re-review"
            elif screen == "YES":
                reason = "Exposure/associated condition reported; causation not established"
            elif screen == "UNSURE":
                reason = "Exposure/associated condition uncertain; causation unresolved"
            elif screen is None:
                reason = "Exposure/associated condition not assessed; causation unresolved"
            else:
                reason = "Clinician left causation unresolved"
            source_missing.append(f"{source.capitalize()} causation ({screen_qid}): {reason}; clinician determination needed")
            if screen in {"YES", "UNSURE"}:
                for qid, key in followups:
                    if features.get(key) in (None, "", "UNSURE", "UNCERTAIN"):
                        source_missing.append(f"{source.capitalize()} follow-up {qid}: not assessed or uncertain")
        else:
            state = "cleared"
            reason = "Screen negative — no current evidence of this causal alternative in the assessed period"

        details[source] = {
            "exposure": screen, "state": state, "reason": reason,
            "follow_up_findings": findings, "temporal_association_evidence": association,
            "independence_evidence": independence, "review": review or None,
            "missing_information": source_missing,
        }
        missing.extend(source_missing)
    blocked = any(item["state"] == "likely_causal" for item in details.values())
    unresolved = [key for key, item in details.items() if item["state"] == "unresolved"]
    status = "likely_causal" if blocked else "unknown" if None in raw_screens and unresolved else "unsure" if unresolved else "cleared"
    return {
        "status": status, "blocks_primary_mood_diagnosis": blocked,
        "rule_out_excluded": blocked, "possible_causal": blocked,
        "cleared": not blocked and not unresolved, "unsure": status == "unsure",
        **{key: value["exposure"] for key, value in details.items()},
        "details": details, "unresolved": unresolved, "missing_information": missing,
        "scope": scope, "evidence_scope": evidence_scope,
    }
