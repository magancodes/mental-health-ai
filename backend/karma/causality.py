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
SCOPES = ("assessed_activation", "assessed_depression", "menstrual_pattern")
EXTRA_FOLLOWUPS = {
    "substance": (("SUB06", "substance_persistence_beyond_effects"),),
    "medication": (
        ("MED06", "medication_persistence_beyond_effects"),
        ("MED07", "medication_onset_sequence"),
    ),
    "medical": (
        ("MEDC07", "medical_onset_sequence"), ("MEDC08", "medical_persistence_after_recovery"),
        ("MEDC09", "medical_independent_episodes"),
    ),
}


def scoped_evidence_hash(answers: dict[str, Any], scope: str) -> str:
    if scope == "menstrual_pattern":
        from .menstrual_exclusions import review_hash
        return review_hash(answers)
    if scope not in {"assessed_activation","assessed_depression"}:
        raise ValueError("Unsupported causal scope: "+str(scope))
    from .mood_mvp_questions import MVP_QUESTIONS, QuestionBlock
    blocks = (
        {QuestionBlock.BIPOLAR, QuestionBlock.BIPOLAR_GATE} if scope == "assessed_activation"
        else {QuestionBlock.DEPRESSION}
    )
    scoped = {
        qid: {k:v for k,v in payload.items() if not k.startswith("menstrual_exposure") and k!="menstrual_reused_records"} if isinstance(payload,dict) else payload for qid, payload in answers.items()
        if qid in MVP_QUESTIONS and (
            MVP_QUESTIONS[qid].metadata.get("episode_scope") == scope
            or MVP_QUESTIONS[qid].block in blocks
            or (scope == "assessed_depression" and qid == "P06")
        )
    }
    return evidence_hash(scoped)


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
            for key in ("menstrual_exposure","menstrual_exposure_context_hash","menstrual_reused_records","details", "detail_parent_hash", "remission_parent_hash", "menstrual_comparison", "menstrual_comparison_context_hash", "menstrual_impact", "menstrual_impact_context_hash", "menstrual_impact_question", "menstrual_impact_answer_text", "menstrual_symptoms", "menstrual_symptom_context_hash", "menstrual_timing", "menstrual_timing_context_hash", "menstrual_timing_reference_date"):
                if key in payload:
                    item[key] = payload[key]
        snapshot[qid] = item
    return sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def effective_reviews(answers: dict[str, Any], reviews: dict[str, Any] | None) -> dict[str, Any]:
    snapshot = evidence_hash(answers)
    result = {}
    for source, review in (reviews or {}).items():
        if source in SCOPES and isinstance(review, dict):
            snapshot_scope = scoped_evidence_hash(answers, source)
            result[source] = {
                key: {
                    **value,
                    "valid": bool(
                        value.get("source") == "clinician" and value.get("clinician_id")
                        and str(value.get("rationale") or "").strip()
                        and value.get("decision") in DECISIONS
                        and value.get("episode_scope") == source
                        and value.get("evidence_hash") == snapshot_scope
                    ),
                    "stale": value.get("evidence_hash") != snapshot_scope,
                }
                for key, value in review.items() if key in SOURCES and isinstance(value, dict)
            }
            continue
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
    if features.get("_scoped_causality"):
        scope = scope or (
            "assessed_activation" if features.get("lifetime_mania_period_identified") == "YES"
            or str(features.get("lifetime_activation_history")).upper() in {"YES", "UNSURE"}
            else "assessed_depression"
        )
        prefix = f"{scope}__"
        projected = {
            key.removeprefix(prefix): value
            for key, value in features.items() if key.startswith(prefix)
        }
        projected["_causal_episode_scope"] = scope
        projected["_causal_timeline"] = features.get("_causal_timeline", False)
        result = evaluate_exclusions(projected, (reviews or {}).get(scope), scope=scope)
        result["missing_information"] = [
            f"{scope.replace('_', ' ')}: {item}" for item in result["missing_information"]
        ]
        return result
    activation_selected = (
        features.get("lifetime_mania_period_identified") == "YES"
        or str(features.get("lifetime_activation_history")).upper() in {"YES", "UNSURE"}
    )
    evidence_scope = features.get("_causal_episode_scope") or ("assessed_activation" if activation_selected else "assessed_depression")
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
        not_applicable = []
        if features.get("_causal_episode_scope"):
            followups = (*followups, *EXTRA_FOLLOWUPS[source])
        if features.get("_causal_timeline"):
            if source == "medication":
                followups = tuple(item for item in followups if item[0] != "MED02")
            if source in {"substance", "medication"} and features.get(f"{source}_cessation_response") not in {"RESOLVED", "IMPROVED", "UNCHANGED", "WORSE"}:
                persistence_id = "SUB06" if source == "substance" else "MED06"
                followups = tuple(item for item in followups if item[0] != persistence_id)
                if features.get(f"{source}_cessation_response") == "NOT_STOPPED":
                    not_applicable.append(persistence_id)
            if source == "medical":
                followups = (*followups, ("MEDC10", "medical_treatment_received"), ("MEDC11", "medical_illness_improved"))
                if features.get("medical_treatment_received") != "YES":
                    followups = tuple(item for item in followups if item[0] != "MEDC04")
                    if features.get("medical_treatment_received") == "NO":
                        not_applicable.append("MEDC04")
                if features.get("medical_illness_improved") != "YES":
                    followups = tuple(item for item in followups if item[0] != "MEDC08")
                    if features.get("medical_illness_improved") == "NO":
                        not_applicable.append("MEDC08")
            followups = tuple(item for item in followups if item[0] not in not_applicable)
        raw = features.get(feature)
        screen = str(raw).upper() if raw is not None else None
        screen = screen if screen in {"YES", "NO", "UNSURE"} else None
        raw_screens.append(screen)
        review = (reviews or {}).get(source) or {}
        decision = review.get("decision") if review.get("valid") else None
        findings = {qid: features.get(key) for qid, key in followups}
        association, independence = [], []
        sequence = features.get(f"{source}_onset_sequence")
        legacy_after = features.get("medication_onset_after_change") if source == "medication" else None
        if sequence == "AFTER" or legacy_after == "YES" and sequence is None:
            association.append("Symptoms reported after exposure/change; chronology alone does not prove cause")
        if sequence == "BEFORE":
            independence.append(f"Symptoms reported before the {source} exposure or illness")
        if features.get(f"{source}_independent_episodes") == "YES":
            independence.append("Similar episodes reported without this exposure")
        response = features.get(f"{source}_cessation_response")
        if response in {"RESOLVED", "IMPROVED"}:
            association.append("Improvement after previous cessation/reduction reported; requires clinical interpretation")
        elif response in {"UNCHANGED", "WORSE"}:
            independence.append("Symptoms did not improve after previous cessation/reduction")
        persistence = features.get(f"{source}_persistence_beyond_effects")
        if source == "medical":
            persistence = features.get("medical_persistence_after_recovery")
        if features.get("_causal_timeline") and (
            source in {"substance", "medication"} and features.get(f"{source}_cessation_response") not in {"RESOLVED", "IMPROVED", "UNCHANGED", "WORSE"}
            or source == "medical" and features.get("medical_illness_improved") != "YES"
        ):
            persistence = None
        if persistence == "YES":
            independence.append("Symptoms reportedly persisted beyond exposure effects or illness recovery; clinician interpretation required")
        elif persistence == "NO":
            association.append("Symptoms reportedly did not persist beyond exposure effects or illness recovery")
        conflicts = []
        if source == "medication" and (
            sequence == "BEFORE" and legacy_after == "YES"
            or sequence == "AFTER" and legacy_after == "NO"
        ):
            conflicts.append("Medication onset findings conflict: MED02 and MED07 disagree about whether symptoms began after the medication change")
        if features.get("_causal_timeline"):
            if source in {"substance", "medication"} and features.get(f"{source}_cessation_response") == "NOT_STOPPED" and features.get(f"{source}_persistence_beyond_effects") in {"YES", "NO"}:
                conflicts.append("Persistence after exposure effects was recorded although no reduction or cessation was reported; clarify the timeline")
            if source == "medical":
                if features.get("medical_treatment_received") == "NO" and features.get("medical_treatment_changed_mood") in {"YES", "NO"}:
                    conflicts.append("Treatment response was recorded although the illness was reported untreated")
                if features.get("medical_illness_improved") == "NO" and features.get("medical_persistence_after_recovery") in {"YES", "NO"}:
                    conflicts.append("Persistence after recovery was recorded although illness improvement or recovery was denied")
        details_key = "medical_condition_details" if source == "medical" else f"{source}_exposure_details"
        reported_details = features.get(details_key)
        if features.get("_causal_episode_scope") and screen == "NO" and (
            sequence == "AFTER" or persistence == "YES"
            or (source == "medication" and features.get("medication_onset_after_change") == "YES")
            or reported_details not in (None, "", "UNSURE", "Not sure", "Discuss with my clinician")
        ):
            conflicts.append("Negative exposure screen conflicts with retained exposure or timeline findings; clinician clarification required")

        source_missing = []
        if decision == "LIKELY":
            state = "likely_causal"
            reason = "Clinician judged causation likely for the assessed period"
        elif decision == "UNLIKELY":
            state = "cleared"
            reason = "Clinician judged primary causal attribution unlikely for the assessed period"
        elif review or screen != "NO" or conflicts:
            state = "unresolved"
            if review.get("stale"):
                reason = "Evidence changed since clinician review; causation needs re-review"
            elif conflicts:
                reason = "Exposure screen and retained timeline findings conflict"
            elif screen == "YES":
                reason = "Exposure/associated condition reported; causation not established"
            elif screen == "UNSURE":
                reason = "Exposure/associated condition uncertain; causation unresolved"
            elif screen is None:
                reason = "Exposure/associated condition not assessed; causation unresolved"
            else:
                reason = "Clinician left causation unresolved"
            source_missing.append(f"{source.capitalize()} causation ({screen_qid}): {reason}; clinician determination needed")
            source_missing.extend(conflicts)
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
            "contradictory_evidence": conflicts,
            "not_applicable_question_ids": not_applicable,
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
