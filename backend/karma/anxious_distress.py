"""Anxious-distress evidence for one identified mood episode."""

from .mood_mvp_questions import ANXIOUS_QUESTIONS


def derive_anxious_distress(answers: dict, episode: dict) -> dict:
    scope = None
    if episode["temporal_status"] != "unresolved":
        scope = "assessed_depression" if episode["type"] == "depressed" else "assessed_activation"
    items = []
    for qid, spec in ANXIOUS_QUESTIONS.items():
        if spec.metadata["episode_scope"] != scope:
            continue
        payload = answers.get(qid) or {}
        value = payload.get("value") if isinstance(payload, dict) else payload
        state = {
            "PRESENT": "present", "ABSENT": "absent", "UNCERTAIN": "uncertain",
        }.get(value, "not_assessed")
        evidence = ""
        if isinstance(payload, dict):
            evidence = payload.get("evidence") or payload.get("raw") or ""
        items.append({
            "question_id": qid, "criterion": spec.criterion, "state": state,
            "question": spec.text, "evidence": evidence,
        })
    confirmed = sum(item["state"] == "present" for item in items)
    possible = sum(item["state"] != "absent" for item in items)
    status = (
        "episode_not_identified" if scope is None
        else "supported" if confirmed >= 2
        else "insufficient_evidence" if possible >= 2
        else "not_supported"
    )
    return {
        "status": status, "episode_scope": scope, "episode_type": episode["type"],
        "temporal_status": episode["temporal_status"], "confirmed_count": confirmed,
        "possible_count": possible, "required_count": 2, "items": items,
        "missing_question_ids": [
            item["question_id"] for item in items if item["state"] in {"uncertain", "not_assessed"}
        ],
    }
