"""Shared symptom turns with independent episode and chronic evidence."""
import re

from .causality import evidence_hash
from .chronic_duration import assess_duration

DOMAINS = {
    "appetite": ("D10", "Poor appetite or overeating"),
    "sleep": ("D04", "Insomnia or excessive sleep"),
    "energy": ("D03", "Low energy or fatigue"),
    "self_esteem": ("D14", "Low self-esteem"),
    "concentration": ("D12", "Poor concentration or difficulty deciding"),
    "hopelessness": ("D14", "Hopelessness"),
}
STATES = ("PRESENT", "ABSENT", "UNCERTAIN")
CHRONIC_OPTIONS = [
    {"label": "Present while feeling low", "value": "PRESENT"},
    {"label": "Absent during that pattern", "value": "ABSENT"},
    {"label": "Not sure", "value": "UNCERTAIN"},
]


def context_hash(answers, age=None):
    # Demographic evidence is also stored on the chronic anchors.
    return evidence_hash({"PDD01": answers.get("PDD01"), "PDD02": answers.get("PDD02")})


def chronic_established(answers, age=None):
    return assess_duration(answers, enabled=True, patient_age=age)["status"] == "met"


def chronic_mood_phrase(answers,version,age=None):
    from .mood_mvp_questions import PDD_REVIEW_ROUTES
    if age is None:
        age=(answers.get("PDD01") or {}).get("age_at_assessment")
    return "low mood or persistent irritability" if version in PDD_REVIEW_ROUTES and type(age) is int and 0<=age<18 else "low mood"


def symptom_form(qid, answers, version, age=None, *, episode_only=False):
    from .mood_mvp_questions import PDD_FEATURES_ROUTES
    domains = [key for key, (source, _) in DOMAINS.items() if source == qid]
    if not episode_only and (version not in PDD_FEATURES_ROUTES or not domains or not chronic_established(answers, age)):
        return None
    if episode_only:
        domains = []
    standard = [("Present nearly every day", "PRESENT"),
                ("Absent or not nearly every day", "ABSENT"), ("Not sure", "UNCERTAIN")]
    choices = {
        "D03": [("Low energy nearly every day", "LOW"), ("Usual energy", "NORMAL"), ("Unusually high energy", "HIGH"), ("Not sure", "UNKNOWN")],
        "D04": [("Less sleep nearly every day", "REDUCED"), ("Trouble falling asleep nearly daily", "ONSET"),
                ("Waking often nearly every night", "NIGHT"), ("Waking too early nearly every day", "EARLY"),
                ("Excessive sleep nearly every day", "INCREASED"), ("Less and more sleep, nearly daily", "MIXED"),
                ("No such problem nearly every day", "NONE"), ("Not sure", "UNKNOWN")],
        "D10": [("Poor appetite nearly every day", "DECREASED"), ("Overeating nearly every day", "INCREASED"),
                ("Both patterns, nearly every day", "MIXED"), ("No such problem nearly every day", "NONE"), ("Not sure", "UNKNOWN")],
    }.get(qid, standard)
    episode_labels = {"D01": "Particular low-mood period — depressed mood", "D02": "Particular low-mood period — interest or enjoyment", "D03": "Particular low-mood period — energy", "D04": "Particular low-mood period — sleep",
        "D10": "Particular low-mood period — appetite", "D12": "Particular low-mood period — concentration or decisions",
        "D14": "Particular low-mood period — worthlessness or excessive guilt"}
    def episode_value(value):
        return "PRESENT" if value in {"LOW", "REDUCED", "ONSET", "NIGHT", "EARLY", "INCREASED", "MIXED", "DECREASED", "PRESENT"} else "ABSENT" if value in {"NORMAL", "HIGH", "NONE", "ABSENT"} else "UNCERTAIN"
    fields = [{"id": "episode", "label": episode_labels[qid],
        "options": [{"label": label, "value": value, "episode_value": episode_value(value)} for label, value in choices]}]
    for domain in domains:
        phrase=chronic_mood_phrase(answers,version,age)
        options=[{**o,"label":o["label"].replace("feeling low","feeling low or persistently irritable")} for o in CHRONIC_OPTIONS] if phrase!="low mood" else CHRONIC_OPTIONS
        fields.append({"id": domain, "label": "Longer-term "+phrase+" — " + DOMAINS[domain][1].lower(), "options": options})
    subjects = {"D01": "low, sad, empty or hopeless mood", "D02": "loss of interest or enjoyment", "D03": "low energy or fatigue", "D04": "trouble sleeping or excessive sleep",
        "D10": "poor appetite or overeating", "D12": "difficulty concentrating or making everyday decisions",
        "D14": "worthlessness or excessive guilt in the particular low-mood period, and low self-esteem or hopelessness during longer-term "+chronic_mood_phrase(answers,version,age)}
    return {"question_id": qid, "context_hash": context_hash(answers),
        "question": (f"Which descriptions fit your experience of {subjects[qid]} during the particular low-mood period?" if episode_only else f"Which descriptions fit your experience of {subjects[qid]}? Consider the particular low-mood period and the longer-term pattern separately, using the periods shown below."),
        "fields": fields}


def period_answer_form(qid, answers, version, age=None, assessment_config=None):
    from .mood_mvp_questions import EXTENDED_SPECIFIER_ROUTE, ANXIOUS_QUESTIONS
    if version == EXTENDED_SPECIFIER_ROUTE and qid == "MX01_DEP":
        from .mixed_features import pdd_period_form
        from .specifier_config import resolve_config
        mixed = pdd_period_form(qid, answers, version, resolve_config(assessment_config, version))
        if mixed:
            return mixed
    anxious = None
    if version == EXTENDED_SPECIFIER_ROUTE and qid in ANXIOUS_QUESTIONS:
        from .specifier_config import resolve_config
        from .anxious_distress import chronic_form
        anxious = chronic_form(qid, answers, version, resolve_config(assessment_config, version))
    if anxious:
        from .menstrual_symptoms import shared_form
        result = shared_form(qid, answers, version, anxious)
        if anxious.get("preserve_primary"):
            result["preserve_primary"] = True
        return result
    from .chronic_exclusions import exposure_form
    from .adjustment import stressor_form
    from .chronic_course import course_form
    from .chronic_impact import impact_form
    from .menstrual_timing import timing_form
    from .menstrual_differentiation import comparison_form
    from .menstrual_exclusions import details_form
    details = details_form(qid,answers,version)
    if details:
        return details
    comparison = comparison_form(qid,answers,version)
    if comparison:
        return comparison
    timing = timing_form(qid, answers, version)
    if timing:
        return timing
    base = exposure_form(qid,answers,version,age) or stressor_form(qid,answers,version,age) or course_form(qid,answers,version,age) or impact_form(qid, answers, version, age) or symptom_form(qid, answers, version, age)
    from .menstrual_impact import impact_form as menstrual_impact_form
    base = menstrual_impact_form(qid, answers, version, age, base)
    from .menstrual_exclusions import exposure_form as menstrual_exposure_form
    base = menstrual_exposure_form(qid,answers,version,base)
    from .menstrual_symptoms import shared_form
    return shared_form(qid, answers, version, base)


def serialize_form(form, selections):
    return "\n".join(f"{field['label']}: " + (str(selections[field['id']]).strip().replace('\n',' ') if field.get('type') == 'text' else
        next(option['label'] for option in field['options'] if option['value'] == selections[field['id']])) for field in form["fields"])


def parse_form_reply(form, reply):
    if form.get("kind") == "mixed_pdd_period":
        from .mixed_features import parse_pdd_form
        return parse_pdd_form(form, reply)
    if form.get("kind") == "anxious_chronic":
        from .anxious_distress import parse_form
        return parse_form(form, reply)
    if form.get("kind") in {"shared_exposure","menstrual_exposure_details"}:
        from .menstrual_exclusions import parse_selection
        return parse_selection(form,reply)
    if form.get("kind") == "menstrual_comparison":
        from .menstrual_differentiation import parse_selection
        return parse_selection(form,reply)
    if form.get("kind") == "shared_impact":
        from .menstrual_impact import parse_selection
        return parse_selection(form, reply)
    if form.get("kind") == "shared_symptoms":
        from .menstrual_symptoms import parse_shared_selection
        return parse_shared_selection(form, reply)
    if form.get("kind") == "menstrual_timing":
        from .menstrual_timing import parse_timing_selection
        return parse_timing_selection(form, reply)
    lines = reply.strip().splitlines()
    if len(lines) != len(form["fields"]):
        return None
    selections, quotes = {}, {}
    for field, line in zip(form["fields"], lines):
        if field.get("type") == "text":
            prefix = field["label"] + ": "
            if not line.startswith(prefix) or not line[len(prefix):].strip():
                return None
            selections[field["id"]],quotes[field["id"]] = {"value":line[len(prefix):].strip()},line.strip()
            continue
        options = {f"{field['label']}: {o['label']}": o for o in field["options"]}
        option = options.get(line.strip())
        if option is None:
            return None
        selections[field["id"]], quotes[field["id"]] = option, line.strip()
    if form.get("kind") == "adjustment":
        return {"question_id":form["question_id"],"normalized":reply,"evidence":reply,
            "adjustment_details":{key:{"value":item["value"],"evidence":quotes[key]} for key,item in selections.items()}}
    if form.get("kind") == "exposure":
        return {"question_id":form["question_id"],"normalized":selections["episode"]["value"],"evidence":quotes["episode"],
            "chronic_exposure":{key:{"value":item["value"],"evidence":quotes[key]} for key,item in selections.items() if key!="episode"}}
    if form.get("kind") == "course":
        return {"question_id":form["question_id"],"normalized":selections["course"]["value"],"evidence":quotes["course"]}
    episode = selections["episode"]
    if form.get("kind") == "impact":
        return {"question_id": form["question_id"], "normalized": episode["episode_value"], "evidence": quotes["episode"],
            "chronic_impact": {key: {"value": value["value"], "evidence": quotes[key]} for key, value in selections.items() if key != "episode"}}
    result = {"question_id": form["question_id"], "normalized": episode["episode_value"], "evidence": quotes["episode"],
        "chronic_features": {key: {"state": value["value"], "evidence": quotes[key]} for key, value in selections.items() if key != "episode"}}
    qid, value, quote = form["question_id"], episode["value"], quotes["episode"]
    details = {}
    if qid == "D03" and value in {"LOW", "NORMAL", "HIGH"}:
        details = {"energy_direction": {"value": {"LOW": "DECREASED", "NORMAL": "UNCHANGED", "HIGH": "INCREASED"}[value], "evidence": quote}}
    if qid == "D04" and value in {"REDUCED", "INCREASED", "MIXED", "NONE"}:
        details = {"sleep_direction": {"value": {"REDUCED": "DECREASED", "INCREASED": "INCREASED", "MIXED": "MIXED", "NONE": "UNCHANGED"}[value], "evidence": quote},
            "sleep_patterns": {"value": {"REDUCED": ["REDUCED_SLEEP"], "INCREASED": ["INCREASED_SLEEP"], "MIXED": ["REDUCED_SLEEP", "INCREASED_SLEEP"], "NONE": ["UNCHANGED"]}[value], "evidence": quote}}
    if qid == "D04" and value in {"ONSET", "NIGHT", "EARLY"}:
        details = {"sleep_patterns": {"value": [{"ONSET": "SLEEP_ONSET_DIFFICULTY", "NIGHT": "NIGHT_WAKING", "EARLY": "EARLY_WAKING"}[value]], "evidence": quote}}
    if qid == "D10" and value in {"DECREASED", "INCREASED", "MIXED", "NONE"}:
        details = {"appetite_direction": {"value": "UNCHANGED" if value == "NONE" else value, "evidence": quote}}
    result["details"] = details
    return result


def features_schema(form):
    return {"type": "object", "additionalProperties": False,
        "required": [f["id"] for f in form["fields"] if f["id"] != "episode"],
        "properties": {f["id"]: {"type": "object", "additionalProperties": False,
            "required": ["state", "evidence"], "properties": {"state": {"type": "string", "enum": list(STATES)}, "evidence": {"type": "string"}}}
            for f in form["fields"] if f["id"] != "episode"}}


def validate_features(form, findings, reply):
    if not isinstance(findings, dict):
        return {}
    result = {}
    # Unqualified 'yes' cannot establish which period or which self-view item.
    for field in form["fields"]:
        if field["id"] == "episode":
            continue
        item = findings.get(field["id"], {})
        if not isinstance(item, dict):
            continue
        state, quote = item.get("state"), item.get("evidence")
        if state == "UNCERTAIN" and isinstance(quote, str) and quote.strip() and quote in reply:
            result[field["id"]] = {"state": state, "evidence": quote}
            continue
        scoped = isinstance(quote, str) and bool(re.search(r"longer.term|chronic|throughout|over the years|both", quote, re.I))
        if scoped and form["question_id"] == "D14":
            terms = r"self.esteem|confidence|respect (?:for )?myself|think.*(?:of|about) myself|feel.*about myself" if field["id"] == "self_esteem" else r"hopeless|future|(?:nothing|never).*better"
            scoped = bool(re.search(terms, quote, re.I))
        if scoped and state in STATES and quote.strip() and quote in reply:
            result[field["id"]] = {"state": state, "evidence": quote}
    return result


def assess_features(answers, *, enabled, age=None):
    applicable = enabled and chronic_established(answers, age)
    rows = []
    for domain, (qid, label) in DOMAINS.items():
        payload = answers.get(qid)
        payload = payload if isinstance(payload, dict) else {}
        current = payload.get("chronic_context_hash") == context_hash(answers)
        stale = bool(payload.get("chronic_features")) and not current
        finding = (payload.get("chronic_features") or {}).get(domain, {}) if current and applicable else {}
        finding = finding if isinstance(finding, dict) else {}
        state = {"PRESENT": "present", "ABSENT": "absent", "UNCERTAIN": "uncertain"}.get(finding.get("state"), "not_assessed")
        rows.append({"id": domain, "label": label, "state": state, "question_id": qid,
            "evidence": finding.get("evidence", ""), "stale": stale})
    confirmed = sum(r["state"] == "present" for r in rows)
    possible = sum(r["state"] != "absent" for r in rows)
    status = "not_applicable" if not applicable else "met" if confirmed >= 2 else "not_met" if possible < 2 else "unresolved"
    missing = ["Chronic associated features remain unresolved: establish at least two of the six domains during chronic low mood."] if status == "unresolved" else []
    return {"applicable": applicable, "status": status, "confirmed_count": confirmed, "possible_count": possible if applicable else None,
        "required_count": 2, "domains": rows if applicable else [], "missing_information": missing, "requires_clinician_validation": True}
