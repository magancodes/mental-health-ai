"""One chronic-mood frequency finding, independent of episode diagnosis.

The frequency value alone establishes neither duration nor remaining PDD
criteria. Its quoted timeline may separately support chronic duration.
D01/M03 are not substitutes for this finding.
"""
import re


def pdd_context_applicable(answers, version):
    """Shared core eligibility for assessing findings in the chronic presentation."""
    from .mood_rules import _episode_bundle, features_from_answers
    bundle = _episode_bundle(features_from_answers(answers), mood_route_version=version)
    if bundle["lifetime_mania"] != "not_met" or bundle["hypomania"]["status"] != "not_met":
        return False
    chronic = assess_chronic_mood(answers, enabled=True, duration_enabled=True,
        patient_age=(answers.get("PDD01") or {}).get("age_at_assessment"),
        features_enabled=True, gaps_enabled=True, impact_enabled=True, course_enabled=True)
    return chronic["status"] == "supported" and all(chronic[key]["status"] == "met"
        for key in ("duration", "associated_features", "persistence", "impact"))


def guard_frequency_answer(spec, normalized, reply):
    if normalized != "YES":
        return normalized
    text = " ".join(reply.lower().replace("’", "'").split()).strip(" .!?")
    # A direct confirmation answers the whole displayed question. Descriptive
    # replies must establish both within-day and across-day frequency.
    if text in {"yes", "yeah", "yes that's right", "yes, that's right", "that describes me"}:
        return normalized
    if re.search(r"\b(?:not|never) (?:most|every|all)\b|\bonly (?:occasionally|sometimes|on weekends)\b|\bnot (?:for )?most\b", text):
        return "UNSURE"
    within_day = re.search(r"most of (?:the|each|every|my) day|(?:almost |nearly )?all day|throughout (?:the|each) day", text)
    across_days = re.search(r"more days than not|most days|most of the days|every day|daily", text)
    mood_text = re.sub(r"\b(?:not|never|don't|do not) (?:(?:feel|feeling|felt|been) )?(?:low|sad|empty|depressed|hopeless|irritable)\b", "", text)
    depressed = re.search(r"\b(low|sad|empty|depressed)\b", mood_text)
    irritable = spec.metadata.get("allow_irritability") is True and re.search(r"\b(irritable|irritability)\b", mood_text)
    return "YES" if within_day and across_days and (depressed or irritable) else "UNSURE"


def assess_chronic_mood(answers, *, enabled, duration_enabled=False, patient_age=None, features_enabled=False, gaps_enabled=False, impact_enabled=False, course_enabled=False):
    payload = answers.get("PDD01")
    payload = payload if isinstance(payload, dict) else {}
    value = payload.get("value")
    status = {"YES": "supported", "NO": "absent", "UNSURE": "uncertain"}.get(value, "not_assessed")
    missing = []
    if enabled and status in {"uncertain", "not_assessed"}:
        missing.append("Chronic mood frequency remains unresolved: establish most of the day, more days than not throughout the reported period (PDD01).")
    from .chronic_duration import assess_duration
    duration = assess_duration(answers, enabled=duration_enabled, patient_age=patient_age)
    missing.extend(duration["missing_information"])
    from .chronic_features import assess_features
    associated = assess_features(answers, enabled=features_enabled, age=patient_age)
    missing.extend(associated["missing_information"])
    from .chronic_gaps import assess_gap
    persistence = assess_gap(answers, enabled=gaps_enabled, patient_age=patient_age)
    missing.extend(persistence["missing_information"])
    from .chronic_impact import assess_impact
    impact = assess_impact(answers,enabled=impact_enabled,age=patient_age)
    missing.extend(impact["missing_information"])
    from .chronic_course import assess_course
    course = assess_course(answers,enabled=course_enabled,age=patient_age)
    missing.extend(course["missing_information"])
    return {
        "course_assessment":course,
        "impact": impact,
        "persistence": persistence,
        "associated_features": associated,
        "duration": duration,
        "status": status,
        "frequency_met": {"YES": True, "NO": False}.get(value),
        "mood_scope": payload.get("mood_scope", "depressed_only"),
        "age_at_assessment": payload.get("age_at_assessment"),
        "evidence": [{"question_id": "PDD01", "value": value,
            "quote": payload.get("evidence") or payload.get("raw") or "",
            "question": payload.get("asked") or ""}] if payload else [],
        "missing_information": missing,
        "scope": ("Chronic criteria and full-MDE course are assessed separately from the primary mood diagnosis. Onset, severity, remission, supported specifiers, exclusions and clinician validation remain required before a PDD conclusion."
            if course_enabled else "Chronic mood frequency, duration, associated features, symptom-free intervals and attributable distress/impairment are assessed separately. Full course, exclusions and clinician validation are still required before a PDD conclusion."
            if impact_enabled else "Chronic mood frequency, duration, associated features and symptom-free intervals are assessed separately. Chronic impairment, course and exclusions still require assessment before a PDD conclusion."
            if gaps_enabled else "Chronic mood frequency, duration and associated features are assessed separately. Symptom-free gaps, chronic impairment and exclusions still require assessment before a PDD conclusion."
            if features_enabled else "Mood frequency and age-adjusted duration only; associated features, gaps, impairment and exclusions still require assessment before a PDD conclusion."
            if duration_enabled else "Mood frequency only; chronic duration, associated features, gaps and other PDD criteria are not established by this finding."),
        "requires_clinician_validation": True,
    }
