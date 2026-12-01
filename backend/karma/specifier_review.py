"""Validation for additional clinician assessments in the existing review store."""


def confirmation_errors(identifier, findings, context):
    if identifier == "rapid_cycling":
        from .rapid_cycling import confirmation_errors as validate
        return validate(findings, context)
    if identifier == "melancholic_features":
        from .melancholic_features import confirmation_errors as validate
        return validate(findings, context)
    if identifier == "atypical_features":
        from .atypical_features import confirmation_errors as validate
        return validate(findings, context)
    if identifier == "catatonia":
        from .catatonia import confirmation_errors as validate
        return validate(findings, context)
    if identifier == "seasonal_pattern":
        from .seasonal_pattern import confirmation_errors as validate
        return validate(findings, context)
    if identifier == "peripartum_onset":
        from .peripartum_onset import confirmation_errors as validate
        return validate(findings, context)
    return ["This clinician assessment is not implemented."]


SUPPORTED = {"rapid_cycling", "melancholic_features", "atypical_features", "catatonia"}


def determination_errors(identifier, decision, findings, context):
    if decision == "CONFIRM":
        return confirmation_errors(identifier, findings, context)
    if decision == "NOT_SUPPORTED":
        errors = []
        if identifier == "catatonia":
            from .catatonia import negative_errors
            errors.extend(negative_errors(findings, context))
        if not confirmation_errors(identifier, findings, context):
            errors.append("The negative determination conflicts with the supplied qualifying findings; reconcile the assessment.")
        return errors
    return []


def field_errors(findings, fields):
    errors = []
    for field in fields:
        value = findings.get(field["id"])
        if value is None:
            continue
        kind = field.get("kind")
        if kind == "boolean" and type(value) is not bool:
            errors.append("Clinical criteria must be established, absent or unresolved.")
        elif kind == "choice" and value not in [option["value"] for option in field["options"]]:
            errors.append("Invalid clinical finding option.")
        elif kind == "number" and (type(value) is not int or not 0 <= value <= 10000):
            errors.append("Episode counts must be non-negative whole numbers.")
        elif kind == "text" and (not isinstance(value, str) or len(value) > 2000):
            errors.append("Clinical descriptions must be text of at most 2000 characters.")
    return errors
