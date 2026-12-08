"""Provisional MDD course from four scoped history questions.

E04 screens for earlier low spells; it never establishes a prior MDE by itself.
E01 explicitly asks for qualifying episodes, including the assessed episode.
Recurrence additionally requires an established interval without a full MDE.
The two-consecutive-month boundary follows DSM-5-TR, Depressive Disorders:
https://cpcglobal.org/publications/DSM%205%20TR.pdf
"""


def _value(answers, qid):
    payload = answers.get(qid)
    return payload.get("value") if isinstance(payload, dict) else payload


def _count(value):
    # Never coerce unknowns, booleans or fractional counts into evidence.
    return value if type(value) is int and value >= 1 else None


def course_question_route(answers, *, mood_route_version):
    from .mood_rules import _episode_bundle, features_from_answers

    bundle = _episode_bundle(features_from_answers(answers), mood_route_version=mood_route_version)
    # A course branch belongs to an otherwise qualifying unipolar presentation.
    # Positive exposure screens may await a clinician review; course evidence
    # remains useful and does not clear causal exclusions.
    from .mood_mvp_questions import PRIMARY_DIAGNOSIS_ROUTE
    unipolar = (not bundle["mania"]["met"] and not bundle["hypomania"]["met"]
                and bundle["mania"]["severity_state"] != "present") if mood_route_version == PRIMARY_DIAGNOSIS_ROUTE else (
        bundle["lifetime_mania"] == "not_met" and bundle["hypomania"]["status"] == "not_met")
    if not (bundle["mde"]["symptom_met"] and unipolar):
        return []
    route = ["E04"]
    if _value(answers, "E04") in {"YES", "UNSURE"}:
        route.append("E01")
        if (_count(_value(answers, "E01")) or 0) >= 2:
            route.append("E02")
            if _value(answers, "E02") in {"YES", "UNSURE"}:
                route.append("E03")
    return route


def derive_mdd_course(answers, *, eligible):
    previous = _value(answers, "E04")
    reported_count = _count(_value(answers, "E01"))
    recovery = _value(answers, "E02")
    interval = _value(answers, "E03")
    course = "not_yet_determined"
    missing, conflicts = [], []
    if eligible:
        if previous == "NO":
            if reported_count is not None and reported_count != 1:
                conflicts.append("Earlier depressive periods denied (E04), but multiple qualifying episodes reported (E01)")
            else:
                course = "single_episode"
        elif previous in {"YES", "UNSURE"}:
            if reported_count is None:
                missing.append("Qualifying depressive episode count, including the assessed episode (E01), remains uncertain")
            elif reported_count == 1:
                # E04 asks about low spells, not established MDEs. An explicit
                # count of one qualifying episode can coexist with earlier
                # subthreshold spells; uncertainty about qualification is UNSURE.
                course = "single_episode"
            elif recovery == "YES" and interval == "AT_LEAST_TWO_MONTHS":
                course = "recurrent"
            else:
                missing.append("Establish separation of qualifying depressive episodes: recovery (E02) and at least two consecutive months without a full episode (E03)")
        else:
            missing.append("Previous depressive episode history (E04) not assessed or uncertain")
    missing.extend(conflicts)
    return {
        "course": course, "applicable": eligible,
        "reported_qualifying_episode_count": reported_count,
        "distinct_major_depressive_episodes": 1 if course == "single_episode" else reported_count if course == "recurrent" else None,
        "episode_separation_established": True if course == "recurrent" else None,
        "requires_clinician_validation": True,
        "missing_information": missing, "conflicts": conflicts,
        "evidence": [{"question_id": qid, "value": _value(answers, qid),
            "quote": (answers[qid].get("evidence") or answers[qid].get("raw") or "") if isinstance(answers[qid], dict) else ""}
            for qid in ("E04", "E01", "E02", "E03") if qid in answers],
    }
