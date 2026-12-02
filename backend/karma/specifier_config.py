"""Versioned optional assessment policies; clinical evaluators remain shared.

Only new diagnostic-boundary interviews use deployment overrides. A saved
snapshot is validated and reused, never merged with today's defaults.
"""
from copy import deepcopy
from functools import lru_cache
import json
import os

SCHEMA = "mood_specifier_config_v1"
EXTENDED_SCHEMA = "mood_specifier_config_v2"
RULESET = "existing_specifier_assessments_v1"


def _spec(targets, implemented, reuse, questions, *, clinician=False):
    return {"target_attachments": deepcopy(targets), "implemented_attachments": deepcopy(implemented),
        "reuse_question_ids": list(reuse), "additional_question_ids": list(questions),
        "reuse_requirements": "Reuse only valid evidence for the same assessed period and required qualifiers. Core timing/directional answers may establish scope or trigger clarification; they do not substitute for qualifying specifier symptom answers. Existing evaluators remain authoritative.",
        "clinician_establishment_required": clinician,
        "requires_clinician_validation": True,
        "ruleset_version": RULESET if implemented else None}


def registry(*, extended=False):
    from .mood_mvp_questions import ANXIOUS_QUESTIONS, MIXED_QUESTIONS
    episode = {"Bipolar I": ["depressed", "manic"], "Bipolar II": ["depressed", "hypomanic"], "MDD": ["depressed"]}
    depression = {"MDD": ["depressed"], "PDD": ["chronic_depression"]}
    targets_anxiety = {**episode, "PDD": ["chronic_depression"], "Cyclothymic disorder": ["chronic_pattern"]}
    targets_mixed = {**episode, "PDD": ["chronic_depression"]}
    specs = {
        "anxious_distress": _spec(targets_anxiety, episode, list(ANXIOUS_QUESTIONS), list(ANXIOUS_QUESTIONS)),
        "mixed_features": _spec(targets_mixed, episode, ["D03", "D21", "B23", "MX02_DEP"], [q for q in MIXED_QUESTIONS if q != "MX02_DEP"]),
        "psychotic_features": _spec({**episode, "Bipolar II": ["depressed"], "PDD": ["chronic_depression"]}, {"MDD": ["depressed"]}, ["P01", "P02", "P03", "P05", "P06", "B22"], ["P04"], clinician=True),
        "rapid_cycling": _spec({"Bipolar I": ["longitudinal"], "Bipolar II": ["longitudinal"]}, {}, ["D21", "B23", "D22", "B30"], [], clinician=True),
        "melancholic_features": _spec(depression, {}, ["D02", "D04", "D10", "D11", "D14", "D16"], []),
        "atypical_features": _spec(depression, {}, ["D04", "D10", "D11"], []),
        "catatonia": _spec({"MDD": ["depressed"]}, {}, [], [], clinician=True),
        "seasonal_pattern": _spec({"Bipolar I": ["longitudinal"], "Bipolar II": ["longitudinal"], "MDD": ["longitudinal"]}, {"MDD": ["longitudinal"]}, ["E04", "E01", "E02", "E03"], ["SEA01", "SEA02", "SEA03", "SEA04"], clinician=True),
        "peripartum_onset": _spec(episode, {"MDD": ["depressed"]}, ["D21"], ["PP01", "PP02", "PP03"], clinician=True),
        "remission": _spec({**episode, "PDD": ["chronic_depression"]}, {"Bipolar I": ["historical_mania"]}, ["B23", "D21"], ["REM01", "REM02"], clinician=True),
    }
    if extended:
        specs["anxious_distress"]["target_attachments"].pop("Cyclothymic disorder", None)
        specs["anxious_distress"]["implemented_attachments"] = {**episode, "PDD": ["chronic_depression"]}
        specs["anxious_distress"]["ruleset_version"] = "anxious_distress_episode_chronic_v2"
        specs["mixed_features"]["implemented_attachments"] = {**episode, "PDD": ["relevant_depressive_episode"]}
        specs["mixed_features"]["target_attachments"]["PDD"] = ["relevant_depressive_episode"]
        specs["mixed_features"]["reuse_question_ids"] += ["PDD01", "PDD02", "PDD04"]
        specs["mixed_features"]["ruleset_version"] = "mixed_features_pdd_relevant_episode_v2"
        specs["psychotic_features"]["implemented_attachments"] = {
            "Bipolar I": ["depressed", "manic"], "Bipolar II": ["depressed"], "MDD": ["depressed"],
            "PDD": ["relevant_depressive_episode"]}
        specs["psychotic_features"]["target_attachments"]["PDD"] = ["relevant_depressive_episode"]
        specs["psychotic_features"]["reuse_question_ids"] += ["PDD01", "PDD02", "PDD04", "MX01_DEP"]
        specs["psychotic_features"]["ruleset_version"] = "psychotic_features_scoped_clinician_detail_v2"
        specs["rapid_cycling"]["implemented_attachments"] = {"Bipolar I": ["longitudinal"], "Bipolar II": ["longitudinal"]}
        specs["rapid_cycling"]["additional_question_ids"] = ["RC01", "E06"]
        specs["rapid_cycling"]["ruleset_version"] = "qualified_rapid_cycling_v2"
        specs["melancholic_features"]["implemented_attachments"] = {"MDD": ["depressed"], "PDD": ["relevant_depressive_episode"]}
        specs["melancholic_features"]["target_attachments"]["PDD"] = ["relevant_depressive_episode"]
        specs["melancholic_features"]["additional_question_ids"] = ["MEL01", "MEL02", "MEL03"]
        specs["melancholic_features"]["reuse_question_ids"] += ["D17", "PDD04", "MX01_DEP"]
        specs["melancholic_features"]["clinician_establishment_required"] = True
        specs["melancholic_features"]["ruleset_version"] = "melancholic_episode_criteria_v2"
        specs["atypical_features"]["implemented_attachments"] = depression
        specs["atypical_features"]["additional_question_ids"] = ["AT01", "AT04", "AT05"]
        specs["atypical_features"]["reuse_question_ids"] += ["MEL01", "PDD01", "PDD02"]
        specs["atypical_features"]["clinician_establishment_required"] = True
        specs["atypical_features"]["ruleset_version"] = "atypical_episode_and_chronic_criteria_v2"
        specs["catatonia"]["implemented_attachments"] = {"MDD": ["depressed"]}
        specs["catatonia"]["reuse_question_ids"] = ["D16", "D17"]
        specs["catatonia"]["additional_question_ids"] = ["CAT01", "CAT02", "CAT03", "CAT04"]
        specs["catatonia"]["ruleset_version"] = "mdd_catatonia_screen_and_clinician_assessment_v2"
        specs["seasonal_pattern"]["implemented_attachments"] = {key: ["longitudinal"] for key in ("Bipolar I", "Bipolar II", "MDD")}
        specs["seasonal_pattern"]["reuse_question_ids"] += ["E06", "D21", "B23", "D22", "B30", "RC01"]
        specs["seasonal_pattern"]["ruleset_version"] = "seasonal_pattern_longitudinal_v2"
        for identifier in ("anxious_distress", "mixed_features"):
            specs[identifier]["target_attachments"]["Bipolar I"] = ["depressed", "manic", "hypomanic"]
            specs[identifier]["implemented_attachments"]["Bipolar I"] = ["depressed", "manic", "hypomanic"]
        peripartum = {"Bipolar I": ["depressed", "manic", "hypomanic"], "Bipolar II": ["depressed", "hypomanic"], "MDD": ["depressed"]}
        specs["peripartum_onset"]["target_attachments"] = deepcopy(peripartum)
        specs["peripartum_onset"]["implemented_attachments"] = deepcopy(peripartum)
        specs["peripartum_onset"]["reuse_question_ids"] += ["B23", "B30", "D22"]
        specs["peripartum_onset"]["ruleset_version"] = "peripartum_episode_onset_v2"
        specs["remission"]["implemented_attachments"] = {**deepcopy(peripartum), "PDD": ["chronic_depression"]}
        specs["remission"]["target_attachments"] = deepcopy(specs["remission"]["implemented_attachments"])
        specs["remission"]["ruleset_version"] = "disorder_remission_v2"
    return specs


def make_config(mood_route_version, overrides=None, *, deployment_defaults=False):
    from .mood_mvp_questions import DIAGNOSTIC_BOUNDARY_ROUTES, EXTENDED_SPECIFIER_ROUTE
    extended = mood_route_version == EXTENDED_SPECIFIER_ROUTE
    specs = registry(extended=extended)
    for spec in specs.values():
        spec["enabled"] = bool(spec["implemented_attachments"])
    flags = {}
    if deployment_defaults and mood_route_version in DIAGNOSTIC_BOUNDARY_ROUTES:
        raw = os.getenv("MOOD_SPECIFIER_OVERRIDES", "")
        if raw:
            flags = json.loads(raw)
            if not isinstance(flags, dict):
                raise ValueError("MOOD_SPECIFIER_OVERRIDES must be a JSON object of boolean flags")
    if overrides is not None:
        if not isinstance(overrides, dict):
            raise ValueError("Specifier overrides must be a mapping")
        flags = {**flags, **overrides}
    for identifier, flag in flags.items():
        if identifier not in specs or type(flag) is not bool:
            raise ValueError("Unknown specifier or non-boolean assessment flag")
        specs[identifier]["enabled"] = flag
    return validate_config({"schema_version": EXTENDED_SCHEMA if extended else SCHEMA, "specifiers": specs}, mood_route_version)


def validate_config(config, mood_route_version):
    # Configuration is frozen per interview. Cache validation by the complete
    # JSON value, not object identity, so mutations still get validated and each
    # caller receives its own copy. No answers or clinical decisions are cached.
    try:
        snapshot = json.dumps(config, sort_keys=True, allow_nan=False)
    except (ValueError, TypeError) as exc:
        raise ValueError("Assessment configuration must be JSON data") from exc
    return json.loads(_validated_snapshot(snapshot, mood_route_version))


@lru_cache(maxsize=128)
def _validated_snapshot(snapshot, mood_route_version):
    config = json.loads(snapshot)
    from .mood_mvp_questions import DIAGNOSTIC_BOUNDARY_ROUTES, EXTENDED_SPECIFIER_ROUTE
    if not isinstance(config, dict) or config.get("schema_version") not in {SCHEMA, EXTENDED_SCHEMA} or set(config) != {"schema_version", "specifiers"}:
        raise ValueError("Unsupported assessment configuration schema")
    extended = config["schema_version"] == EXTENDED_SCHEMA
    if extended and mood_route_version != EXTENDED_SPECIFIER_ROUTE:
        raise ValueError("Extended assessment policy requires its versioned route")
    definitions = registry(extended=extended)
    specs = config["specifiers"]
    if not isinstance(specs, dict) or set(specs) != set(definitions):
        raise ValueError("Assessment configuration must include all ten specifiers")
    for identifier, definition in definitions.items():
        entry = specs[identifier]
        if not isinstance(entry, dict) or set(entry) != set(definition) | {"enabled"} or type(entry.get("enabled")) is not bool:
            raise ValueError("Invalid specifier configuration: " + identifier)
        # Policy definitions belong to this schema/ruleset. Changes require an
        # explicit version upgrade, rather than silently changing saved sessions.
        if any(entry[k] != v for k, v in definition.items()):
            raise ValueError("Unsupported specifier policy version: " + identifier)
        if entry["enabled"] and not entry["implemented_attachments"]:
            raise ValueError("Specifier evaluator is not implemented: " + identifier)
        if mood_route_version not in DIAGNOSTIC_BOUNDARY_ROUTES and entry["enabled"] != bool(definition["implemented_attachments"]):
            raise ValueError("Specifier switching requires the diagnostic-boundary route; legacy sessions retain their configuration")
    return snapshot


def resolve_config(config, mood_route_version):
    return make_config(mood_route_version) if config is None else validate_config(config, mood_route_version)


def enabled(config, identifier):
    return config["specifiers"][identifier]["enabled"]


def deferred_finding(identifier):
    return {"id": identifier, "status": "deferred", "applicable": False,
        "established": None, "episode_scope": None, "temporal_status": "not_assessed",
        "confirmed_count": None, "possible_count": None, "items": [], "conflicts": [],
        "missing_information": [], "missing_question_ids": [], "evidence_question_ids": [],
        "evidence": [], "review": None, "remission": None, "mood_congruence": None,
        "reason": "Assessment deferred by configuration; saved evidence is retained"}


def question_ids(config, identifier):
    return set(config["specifiers"][identifier]["additional_question_ids"]) if enabled(config, identifier) else set()


def coverage(answers, *, mood_route_version, assessment_config, safety_only=False):
    from .mood_mvp_questions import mvp_route, is_answered
    full = mvp_route(answers, mood_route_version=mood_route_version, assessment_config=assessment_config, safety_only=safety_only)
    core = mvp_route(answers, mood_route_version=mood_route_version, include_specifiers=False, safety_only=safety_only)
    def measure(ids):
        ids = list(dict.fromkeys(ids))
        answered = sum(is_answered(answers, q, mood_route_version=mood_route_version, assessment_config=assessment_config) for q in ids)
        return {"status": "not_applicable" if not ids else "complete" if answered == len(ids) else "incomplete",
            "answered": answered, "required": len(ids),
            "percentage": round(100 * answered / len(ids), 1) if ids else None,
            "missing_question_ids": [q for q in ids if not is_answered(answers, q, mood_route_version=mood_route_version, assessment_config=assessment_config)]}
    by_specifier = {key: measure(q for q in full if q in question_ids(assessment_config, key)) for key in assessment_config["specifiers"]}
    optional = set().union(*(question_ids(assessment_config, key) for key in assessment_config["specifiers"]))
    return {"core": measure(core), "specifiers": measure(q for q in full if q in optional),
        "overall": measure(full), "by_specifier": by_specifier,
        "label": "Question coverage only; clinician establishment is assessed separately."}


def assessment_summary(report, answers, config):
    sources = {key: report.get(key) for key in ("anxious_distress", "mixed_features", "psychotic_features")}
    sources.update(report.get("context_specifiers") or {})
    sources.update(report.get("additional_specifiers") or {})
    sources["remission"] = report.get("remission_assessment")
    findings = {}
    for identifier, policy in config["specifiers"].items():
        source = sources.get(identifier) or {}
        findings[identifier] = {"id": identifier, "enabled": policy["enabled"],
            "status": source.get("status", "not_assessed") if policy["enabled"] else "deferred",
            "implemented_attachments": deepcopy(policy["implemented_attachments"]),
            "clinician_establishment_required": policy["clinician_establishment_required"],
            "saved_evidence_question_ids": [q for q in dict.fromkeys(policy["reuse_question_ids"] + policy["additional_question_ids"]) if q in answers],
            "missing_question_ids": source.get("missing_question_ids", []) if policy["enabled"] else [],
            "reason": "Evaluator/attachment deferred" if not policy["implemented_attachments"] else "Assessment deferred by configuration" if not policy["enabled"] else None}
        attachments = {target: next((a for a in group["assessments"] if a["id"] == identifier), None)
            for target, group in (report.get("disorder_specifiers") or {}).items()}
        if any(attachments.values()):
            findings[identifier]["attachments"] = {key: value for key, value in attachments.items() if value is not None}
            if source.get("status") == "not_applicable":
                relevant = next((value for value in attachments.values() if value and value.get("applicable") is True), None)
                if relevant:
                    findings[identifier]["status"] = relevant["status"]
                    findings[identifier]["target_disorder"] = relevant.get("target_disorder")
    return findings
