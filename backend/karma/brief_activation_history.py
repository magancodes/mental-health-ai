"""Brief review of a different activation period; never establishes mania."""

FIELDS = (
    ("change", "Clear change from your usual self, noticeable to others"),
    ("disruption", "Serious disruption to work, relationships or daily life"),
    ("hospitalization", "Hospital admission because of that period"),
    ("psychosis", "Hearing or seeing things others did not, or strongly held beliefs others said were untrue"),
)
QUESTION = (
    "Thinking only about the most significant OTHER similar period, which of these happened? "
    "Use the same period you just gave the duration for."
)


def history_form(qid, version):
    from .mood_mvp_questions import PRIMARY_DIAGNOSIS_ROUTE
    if qid != "B33" or version != PRIMARY_DIAGNOSIS_ROUTE:
        return None
    return {"kind": "brief_activation_history", "question_id": qid,
            "question": QUESTION, "fields": [
                {"id": key, "label": label, "options": [
                    {"label": "Yes", "value": "YES"},
                    {"label": "No", "value": "NO"},
                    {"label": "Not sure", "value": "UNSURE"},
                ]} for key, label in FIELDS]}


def parse_findings(reply):
    """Only explicit, independently selected fields may resolve this screen."""
    if not isinstance(reply, str):
        return {}
    lines = reply.strip().splitlines()
    if len(lines) != len(FIELDS):
        return {}
    choices = {"Yes": "YES", "No": "NO", "Not sure": "UNSURE"}
    findings = {}
    for (key, label), line in zip(FIELDS, lines):
        prefix = label + ": "
        if not line.startswith(prefix) or line[len(prefix):] not in choices:
            return {}
        findings[key] = choices[line[len(prefix):]]
    return findings


def assess_history(features):
    findings = parse_findings(features.get("other_activation_impact"))
    days = features.get("other_activation_duration_days")
    known_duration = isinstance(days, int) and not isinstance(days, bool) and days > 0
    # A brief negative screen can clear the mania boundary, but never supplies
    # associated symptoms or causal exclusions for a separate historical episode.
    negative = (
        features.get("other_activation_periods") == "YES"
        and known_duration
        and findings.get("change") in {"YES", "NO"}
        and all(findings.get(key) == "NO" for key in ("disruption", "hospitalization", "psychosis"))
    )
    possible = any(findings.get(key) == "YES" for key in ("disruption", "hospitalization", "psychosis"))
    return {"duration_days": days, "findings": findings,
            "status": "negative_boundary_screen" if negative else "possible_past_mania" if possible else "unresolved",
            "mania_established": False}
