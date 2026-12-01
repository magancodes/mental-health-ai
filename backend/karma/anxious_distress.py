"""Anxious-distress evidence for one identified mood episode."""

from .mood_mvp_questions import ANXIOUS_QUESTIONS
from .causality import evidence_hash


def chronic_enabled(version, config):
    from .mood_mvp_questions import EXTENDED_SPECIFIER_ROUTE
    policy = (config or {}).get("specifiers", {}).get("anxious_distress", {})
    return version == EXTENDED_SPECIFIER_ROUTE and policy.get("enabled") and "PDD" in policy.get("implemented_attachments", {})


def chronic_applicable(answers, version, config):
    if not chronic_enabled(version, config):
        return False
    from .chronic_mood import pdd_context_applicable
    return pdd_context_applicable(answers, version)


def chronic_hash(answers):
    return evidence_hash({qid: answers.get(qid) for qid in ("PDD01", "PDD02")})


def chronic_question_ids(answers, version, config):
    return [q for q in ANXIOUS_QUESTIONS if q.endswith("_DEP")] if chronic_applicable(answers, version, config) else []


def chronic_answered(answers, qid):
    payload = answers.get(qid) or {}
    return (payload.get("anxious_chronic_context_hash") == chronic_hash(answers)
        and (payload.get("anxious_chronic") or {}).get("value") in {"PRESENT", "ABSENT", "UNCERTAIN"})


def chronic_form(qid, answers, version, config):
    if qid not in ANXIOUS_QUESTIONS or not qid.endswith("_DEP"):
        return None
    if qid not in chronic_question_ids(answers, version, config) or chronic_answered(answers, qid):
        return None
    from .mood_mvp_questions import anxious_episode_scope
    old = answers.get(qid) or {}
    fields = []
    if anxious_episode_scope(answers, mood_route_version=version) == "assessed_depression" and old.get("value") not in {"PRESENT", "ABSENT", "UNCERTAIN"}:
        fields.append({"id": "episode", "label": "Particular depressive period — on most days", "options": [
            {"label": "Present on most days", "value": "PRESENT"}, {"label": "Absent or not on most days", "value": "ABSENT"}, {"label": "Not sure", "value": "UNCERTAIN"}]})
    fields.append({"id": "chronic", "label": "Longer-term low-mood pattern — on most days", "options": [
        {"label": "Present on most days of the longer-term pattern", "value": "PRESENT"},
        {"label": "Absent or not on most days of the longer-term pattern", "value": "ABSENT"}, {"label": "Not sure", "value": "UNCERTAIN"}]})
    topics = {"A01_DEP": "feeling keyed up or tense", "A02_DEP": "fearing something awful might happen",
        "A03_DEP": "feeling unusually restless because of anxiety", "A04_DEP": "feeling you might lose control of yourself because of anxiety",
        "A05_DEP": "difficulty concentrating because of worry"}
    return {"kind": "anxious_chronic", "question_id": qid, "context_hash": chronic_hash(answers),
        "question": f"Which descriptions fit {topics[qid]}? Use each period shown below separately.",
        "fields": fields, "preserve_primary": not any(f["id"] == "episode" for f in fields),
        "primary_value": old.get("value", "RECORDED"), "primary_evidence": old.get("evidence", "")}


def form_schema(form):
    return {"type": "object", "additionalProperties": False, "required": [f["id"] for f in form["fields"]],
        "properties": {f["id"]: {"type": "object", "additionalProperties": False, "required": ["value", "evidence"],
            "properties": {"value": {"type": "string", "enum": ["PRESENT", "ABSENT", "UNCERTAIN"]}, "evidence": {"type": "string"}}} for f in form["fields"]}}


def parse_form(form, reply, findings=None):
    import re
    values = {}
    if findings is None:
        lines = reply.strip().splitlines()
        if len(lines) != len(form["fields"]):
            return None
        for field, line in zip(form["fields"], lines):
            option = next((o for o in field["options"] if line.strip() == field["label"] + ": " + o["label"]), None)
            if option is None:
                return None
            values[field["id"]] = {"value": option["value"], "evidence": line.strip()}
    else:
        findings = findings if isinstance(findings, dict) else {}
        for field in form["fields"]:
            item = findings.get(field["id"]) or {}
            quote = item.get("evidence", "")
            scoped = isinstance(quote, str) and quote.strip() and quote in reply
            if field["id"] == "chronic":
                scoped = scoped and bool(re.search(r"longer.term|chronic|over the years", quote, re.I))
            else:
                scoped = scoped and bool(re.search(r"particular|episode|depressive period", quote, re.I))
            frequent = isinstance(quote, str) and bool(re.search(r"most days|nearly every day|every day|daily", quote, re.I))
            if form["question_id"] == "A05_DEP":
                frequent = frequent and bool(re.search(r"worr|anxi", quote, re.I)) and bool(re.search(r"concentrat|focus", quote, re.I))
            if form["question_id"] in {"A03_DEP", "A04_DEP"}:
                frequent = frequent and bool(re.search(r"worr|anxi", quote, re.I))
            value = item.get("value")
            if value == "PRESENT" and (not scoped or not frequent):
                value = "UNCERTAIN"
            if value == "ABSENT" and not scoped:
                value = "UNCERTAIN"
            values[field["id"]] = {"value": value if value in {"PRESENT", "ABSENT", "UNCERTAIN"} else "UNCERTAIN",
                "evidence": quote if scoped else ""}
    episode = values.get("episode")
    return {"question_id": form["question_id"], "normalized": episode["value"] if episode else form["primary_value"],
        "evidence": episode["evidence"] if episode else form["primary_evidence"], "anxious_chronic": values["chronic"]}


def derive_anxious_distress(answers: dict, episode: dict, *, chronic=False) -> dict:
    scope = None
    if chronic:
        scope = "assessed_depression"
    elif episode["temporal_status"] != "unresolved":
        scope = "assessed_depression" if episode["type"] == "depressed" else "assessed_activation"
    items = []
    for qid, spec in ANXIOUS_QUESTIONS.items():
        if spec.metadata["episode_scope"] != scope:
            continue
        payload = answers.get(qid) or {}
        if chronic:
            payload = payload.get("anxious_chronic", {}) if chronic_answered(answers, qid) else {}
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
        "status": status, "episode_scope": "chronic_depression" if chronic else scope, "episode_type": episode["type"],
        "temporal_status": episode["temporal_status"], "confirmed_count": confirmed,
        "possible_count": possible, "required_count": 2, "items": items,
        "missing_question_ids": [
            item["question_id"] for item in items if item["state"] in {"uncertain", "not_assessed"}
        ],
    }
