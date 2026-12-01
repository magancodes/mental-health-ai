"""Core activation-history clarification, also reused by mixed features.

MX02_DEP keeps its existing identity and evidence. Neither a mixed-features
count nor its supported/not-supported status decides the primary diagnosis.
"""

from .mood_mvp_questions import DIAGNOSTIC_BOUNDARY_ROUTES, MIXED_FEATURES_ROUTES, MIXED_SYMPTOMS


def assess_activation_history(answers, features, bundle, *, mood_route_version):
    def value(qid):
        payload = answers.get(qid)
        return payload.get("value") if isinstance(payload, dict) else payload

    pattern = value("MX02_DEP")
    # Explicit opposite-pole evidence warrants clarification even below the
    # optional three-symptom specifier threshold. Do not infer an episode.
    overlap = value("MX01_DEP") in {"YES", "UNSURE"} or any(
        value(f"MX_{base}_DEP") == "PRESENT" for base in MIXED_SYMPTOMS["DEP"]
    )
    from .depressive_details import collect_details
    energy = collect_details(answers)["D03"]["findings"]["energy_direction"]
    overlap = overlap or (energy["value"] == "INCREASED" and not energy["conflict"])
    core_enabled = mood_route_version in DIAGNOSTIC_BOUNDARY_ROUTES
    applicable = bool(
        bundle["mde"]["symptom_met"] and not bundle["mania"]["met"]
        and (bundle["hypomania"]["met"] or overlap or pattern is not None)
    )
    # Older saved routes keep their original question sequence. Previously
    # recorded clarification remains diagnostic evidence, not a specifier flag.
    legacy_depression = False
    if not core_enabled:
        from .episode_timing import derive_episode_classification
        episode = derive_episode_classification(features, bundle)
        legacy_depression = (mood_route_version in MIXED_FEATURES_ROUTES
            and episode["type"] == "depressed" and episode["temporal_status"] != "unresolved")
        applicable = legacy_depression and overlap
    required = applicable and core_enabled
    # Use the same gate semantics as the core evaluator, including early mania.
    from .mood_rules import bipolar_block_should_open
    activation_open = bipolar_block_should_open(features)
    blocks = applicable and (
        (required and pattern not in {"YES", "NO"})
        or (bundle["hypomania"]["met"] and pattern in {"NO", "UNSURE"})
        or (not bundle["hypomania"]["met"] and not activation_open and pattern in {"YES", "UNSURE"})
    )
    missing = []
    if required and pattern not in {"YES", "NO"}:
        missing.append("Clarify independent activation history outside depression (MX02_DEP); uncertainty does not exclude bipolar disorder")
    if core_enabled and blocks and pattern in {"YES", "NO"}:
        missing.append("Reconcile independent activation history with the assessed activation period before establishing the primary mood diagnosis")
    if legacy_depression and bundle["hypomania"]["met"] and pattern in {"NO", "UNSURE"}:
        missing.append("Clarify whether the assessed lifetime hypomanic period was distinct from depression before establishing Bipolar II")
    return {"applicable": applicable, "required": required,
        "distinct_activation_history": pattern, "blocks_primary": bool(blocks),
        "evidence_question_ids": ["MX02_DEP"] if pattern is not None else [],
        "missing_information": missing}
