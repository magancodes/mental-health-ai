"""Mixed-feature assessment confined to one identified mood episode."""

from .mood_mvp_questions import MIXED_QUESTIONS, MIXED_SYMPTOMS


def pdd_enabled(version, config):
    from .mood_mvp_questions import EXTENDED_SPECIFIER_ROUTE
    policy = (config or {}).get("specifiers", {}).get("mixed_features", {})
    return version == EXTENDED_SPECIFIER_ROUTE and policy.get("enabled") and "PDD" in policy.get("implemented_attachments", {})


def pdd_applicable(answers, version, config):
    if not pdd_enabled(version, config):
        return False
    from .chronic_mood import pdd_context_applicable
    return pdd_context_applicable(answers, version)


def pdd_period_hash(answers):
    from .causality import evidence_hash
    from .chronic_course import EPISODE_IDS
    return evidence_hash({qid: answers.get(qid) for qid in ("PDD01", "PDD02", *EPISODE_IDS)})


def pdd_relation(answers, reviews=None):
    payload = answers.get("MX01_DEP") or {}
    if (payload.get("mixed_pdd_context_hash") == pdd_period_hash(answers)
            and (payload.get("mixed_pdd_period") or {}).get("value") in {"YES", "NO", "UNSURE"}):
        return payload["mixed_pdd_period"]
    from .chronic_course import course_current
    if (_value(answers, "D21") == "CURRENT" and course_current(answers)
            and _value(answers, "PDD04") in {"PERSISTENT_MDE", "INTERMITTENT_CURRENT", "SHORT_OR_UNCLEAR_BREAKS"}):
        payload = answers["PDD04"]
        return {"value": "YES", "evidence": payload.get("period_answer_text") or payload.get("evidence") or payload.get("raw") or "",
            "source_question_id": "PDD04", "basis": "current_full_episode_within_assessed_chronic_course"}
    from .causality import evidence_hash
    for key in ("psychosis_congruence", "specifier_melancholic_features"):
        review = (reviews or {}).get(key) or {}
        relation = review.get("pdd_period_relation", (review.get("findings") or {}).get("pdd_period_relation"))
        if (review.get("source") == "clinician" and review.get("clinician_id") and str(review.get("rationale") or "").strip()
                and review.get("episode_scope") == "assessed_depression" and review.get("evidence_hash") == evidence_hash(answers)
                and relation in ("YES", "NO")):
            return {"value": relation, "evidence": review["rationale"], "source_review_id": key}
    return {"value": "UNSURE", "evidence": ""}


def pdd_period_form(qid, answers, version, config):
    if qid != "MX01_DEP" or not pdd_applicable(answers, version, config):
        return None
    from .mood_mvp_questions import anxious_episode_scope
    if anxious_episode_scope(answers, mood_route_version=version) != "assessed_depression":
        return None
    payload = answers.get(qid) or {}
    if pdd_relation(answers).get("source_question_id") == "PDD04":
        return None
    if payload.get("mixed_pdd_context_hash") == pdd_period_hash(answers) and (payload.get("mixed_pdd_period") or {}).get("value") in {"YES", "NO", "UNSURE"}:
        return None
    options = [{"label": "Yes", "value": "YES"}, {"label": "No", "value": "NO"}, {"label": "Not sure", "value": "UNSURE"}]
    fields = []
    if payload.get("value") not in {"YES", "NO", "UNSURE"}:
        fields.append({"id": "episode", "label": MIXED_QUESTIONS[qid].text, "options": options})
    fields.append({"id": "relation", "label": "The particular depressive episode we assessed occurred within the longer-term low-mood pattern", "options": options})
    return {"kind": "mixed_pdd_period", "question_id": qid, "context_hash": pdd_period_hash(answers),
        "question": "Consider the particular depressive episode and how it relates to your longer-term low-mood pattern.",
        "fields": fields, "preserve_primary": len(fields) == 1,
        "primary_value": payload.get("value", "UNSURE"), "primary_evidence": payload.get("evidence", "")}


def pdd_form_schema(form):
    return {"type": "object", "additionalProperties": False,
        "required": [field["id"] for field in form["fields"]], "properties": {
            field["id"]: {"type": "object", "additionalProperties": False, "required": ["value", "evidence"],
                "properties": {"value": {"type": "string", "enum": ["YES", "NO", "UNSURE"]},
                    "evidence": {"type": "string"}}} for field in form["fields"]}}


def parse_pdd_form(form, reply, findings=None):
    import re
    result = {}
    if findings is None:
        lines = reply.strip().splitlines()
        if len(lines) != len(form["fields"]):
            return None
        for field, line in zip(form["fields"], lines):
            option = next((o for o in field["options"] if line.strip() == field["label"] + ": " + o["label"]), None)
            if option is None:
                return None
            result[field["id"]] = {"value": option["value"], "evidence": line.strip()}
    else:
        findings = findings if isinstance(findings, dict) else {}
        for field in form["fields"]:
            item = findings.get(field["id"]) or {}
            quote = item.get("evidence", "")
            valid = isinstance(quote, str) and bool(quote.strip()) and quote in reply
            valid = valid and bool(re.search(r"episode|particular.*period", quote, re.I))
            if field["id"] == "relation":
                valid = valid and bool(re.search(r"longer.term|chronic", quote, re.I)) and bool(re.search(r"within|during|part of|outside|before|after", quote, re.I))
                if valid:
                    denied = bool(re.search(r"\bnot\s+(?:occur(?:red)?\s+)?(?:within|during|part of)\b|\b(?:outside|before|after)\b", quote, re.I))
                    positive = bool(re.search(r"\b(?:within|during|part of)\b", quote, re.I))
                    if item.get("value") == "YES":
                        valid = positive and not denied
                    elif item.get("value") == "NO":
                        valid = denied and not re.search(r"\bnot\s+(?:outside|before|after)\b", quote, re.I)
            result[field["id"]] = {"value": item.get("value") if valid and item.get("value") in {"YES", "NO", "UNSURE"} else "UNSURE", "evidence": quote if valid else ""}
    episode = result.get("episode")
    return {"question_id": form["question_id"], "normalized": episode["value"] if episode else form["primary_value"],
        "evidence": episode["evidence"] if episode else form["primary_evidence"], "mixed_pdd_period": result["relation"]}


def derive_pdd_mixed(answers, episode, pdd_status, version, config, reviews=None):
    if not pdd_applicable(answers, version, config):
        return None
    identified = bool(episode and episode["type"] == "depressed" and episode["temporal_status"] != "unresolved")
    finding = derive_mixed_features(answers, "assessed_depression" if identified else None)
    relation = pdd_relation(answers, reviews)
    if not identified:
        finding.update(status="relevant_episode_not_identified", missing_question_ids=[],
            reason="Identify a qualifying depressive episode within the chronic presentation before attaching episode-specific mixed features.")
    elif relation["value"] != "YES":
        finding.update(status="not_applicable" if relation["value"] == "NO" else "relevant_period_unresolved",
            reason="The assessed depressive episode is outside the chronic pattern." if relation["value"] == "NO" else "Clarify whether this episode belongs to the chronic presentation.")
        if relation["value"] != "NO":
            finding["missing_question_ids"] = list(dict.fromkeys(["MX01_DEP", *finding["missing_question_ids"]]))
    if finding["status"] == "supported" and pdd_status != "candidate_requires_clinician_review":
        finding.update(criteria_status="supported", status="requires_clinician_review")
    finding.update(id="mixed_features", label="Mixed features in the associated depressive episode", target_disorder="PDD",
        diagnosis_confirmed=False, requires_clinician_validation=True,
        attachment_type="client_package_episode_finding", standard_pdd_specifier=False,
        clinical_scope_note="This package finding describes the associated depressive episode; mixed features is not a formal DSM-5-TR PDD specifier. Clinician validation is required.",
        attachment_scope="relevant_depressive_episode", relevant_period=episode if identified else None,
        chronic_period_relation=relation)
    return finding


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
