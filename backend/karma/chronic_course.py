"""PDD course overlay, independent of the primary MDD label.

Definitions follow the client-requested course patterns and the SCID instrument
hosted by the US government: https://www.reginfo.gov/public/do/DownloadDocument?objectID=163084301
The two-year MDE review window is distinct from age-adjusted PDD duration and
from PDD03's longest fully symptom-free interval. No ICD code is assigned here.
"""
import calendar
from datetime import date
import re

from .causality import evidence_hash
from .chronic_duration import assess_duration, reference_date,parse_timeline
from .chronic_gaps import gap_parent_hash

PATTERNS = {
    "PURE_DYSTHYMIC": ("with_pure_dysthymic_syndrome", "Pure dysthymic pattern", "absent"),
    "PERSISTENT_MDE": ("with_persistent_major_depressive_episode", "Persistent full MDE pattern", "present"),
    "INTERMITTENT_CURRENT": ("with_intermittent_major_depressive_episodes_current", "Intermittent MDEs, with current episode", "present"),
    "INTERMITTENT_NO_CURRENT": ("with_intermittent_major_depressive_episodes_without_current", "Intermittent MDEs, without current episode", "absent"),
}
COURSE_OPTIONS = [
    {"value":"PURE_DYSTHYMIC", "label":"No full depressive episode at any time in the last two years"},
    {"value":"PERSISTENT_MDE", "label":"Full depressive episode throughout the last two years, including now"},
    {"value":"INTERMITTENT_CURRENT", "label":"Full episode now, with at least eight weeks below that threshold in the last two years"},
    {"value":"INTERMITTENT_NO_CURRENT", "label":"At least one full episode in the last two years, but none now"},
    {"value":"SHORT_OR_UNCLEAR_BREAKS", "label":"Full episode now, but lower-symptom stretches were shorter than eight weeks or unclear"},
    {"value":"EARLIER_WINDOW", "label":"The chronic period was earlier, or I cannot describe this full two-year window"},
    {"value":"UNSURE", "label":"Not sure"},
]
EPISODE_IDS = ("D01","D02","D03","D04","D10","D11","D12","D14","D16","D17","D18","D19","D20","D21","F07","F08")
HISTORY_IDS = ("E04","E01","E02","E03")


def _payload(answers,qid):
    item = answers.get(qid)
    return item if isinstance(item,dict) else {}


def course_parent_hash(answers):
    return evidence_hash({**{qid:answers.get(qid) for qid in (*EPISODE_IDS,*HISTORY_IDS)},
        "chronic_context":{"value":gap_parent_hash(answers)}})


def course_current(answers):
    item = _payload(answers,"PDD04")
    return bool(item) and item.get("course_parent_hash") == course_parent_hash(answers)


def current_mde(answers):
    from .mood_rules import features_from_answers, mde_gate_criteria
    features = features_from_answers(answers)
    episode = mde_gate_criteria(features)
    timing = features.get("depressive_period_timing")
    state = "not_assessed"
    if timing == "CURRENT":
        state = "present" if episode["symptom_met"] else "absent" if episode["status"] in {"not_met","subthreshold"} else "uncertain"
    return {"state":state, "assessed_period_timing":timing or "not_assessed", "assessed_mde_status":episode["status"],
        "assessment_basis":"existing_MDE_evaluator" if state in {"present","absent"} else "current_MDE_not_established_by_selected_period",
        "evidence_question_ids":[qid for qid in EPISODE_IDS if qid in answers]}


def course_form(qid,answers,version,age=None):
    from .mood_mvp_questions import PDD_COURSE_ROUTES,get_question_text
    if qid != "PDD04" or version not in PDD_COURSE_ROUTES or assess_duration(answers,enabled=True,patient_age=age)["status"] != "met":
        return None
    current = current_mde(answers)["state"]
    excluded = {"PURE_DYSTHYMIC","INTERMITTENT_NO_CURRENT"} if current == "present" else {"PERSISTENT_MDE","INTERMITTENT_CURRENT","SHORT_OR_UNCLEAR_BREAKS"} if current == "absent" else set()
    from .chronic_features import chronic_mood_phrase
    question=get_question_text("PDD04").replace("longer-term low mood","longer-term "+chronic_mood_phrase(answers,version,age))
    return {"kind":"course", "question_id":"PDD04", "context_hash":course_parent_hash(answers),
        "question":question, "fields":[{"id":"course", "label":"Full depressive episode course during the last two years",
            "options":[item for item in COURSE_OPTIONS if item["value"] not in excluded]}]}


def pdd_course_question_route(answers):
    return ["PDD04"] if assess_duration(answers,enabled=True)["status"] == "met" else []


def below_threshold_interval_supported(quote):
    """Validate a reported continuous below-MDE interval, not total illness duration."""
    below=r"(?:below (?:the |that |full )?(?:full )?(?:episode |MDE )?threshold|below full MDE|without (?:a )?full (?:depressive )?episode|during which (?:I )?did not meet (?:the )?full (?:MDE |episode )?(?:criteria|threshold))"
    words={"twelve":"12","eleven":"11","thirteen":"13","fourteen":"14","fifteen":"15","sixteen":"16","twenty":"20","fifty-six":"56","fifty six":"56"}
    text=quote.lower().replace("–","-").replace("—","-")
    for word,number in words.items():
        text=re.sub(r"\b"+re.escape(word)+r"\b",number,text)
    number=r"(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten)"
    duration=rf"(?:(?:at least|more than|over|less than|shorter than|under|up to) )?{number}(?:\s*(?:-|to)\s*{number})?\s+(?:weeks?|days?|months?|years?)"
    qualifying=[]
    for match in re.finditer(duration,text,re.I):
        before,after=text[:match.start()],text[match.end():]
        linked=bool(re.match(r"\s*(?:of (?:being )?)?(?:consecutive(?:ly)?\s+)?"+below,after,re.I) or re.search(below+r"\s+(?:for|during)\s*$",before,re.I))
        if not linked:
            continue
        if re.search(r"(?:not|never|about|around|roughly|approximately|nearly|not as long as)\s*$",before,re.I):
            return False
        if re.search(r"(?:before that window|outside (?:the |that )?(?:two.year|2.year) window)",after[:90],re.I):
            return False
        interval=parse_timeline(match.group().replace("shorter than","less than"))
        if not interval or interval["kind"]!="duration":
            return False
        # Minimum day lengths are conservative for calendar units. We never
        # turn a range crossing 56 days into a qualifying interval.
        minimum=interval["lower"]*{"day":1,"week":7,"month":28,"year":365}[interval["unit"]]
        qualifying.append(minimum>=56)
    return any(qualifying)


def guard_reported_pattern(value,quote):
    if value not in PATTERNS:
        return value
    # Exact approved choices are handled deterministically before model use.
    # Natural-language course claims need explicit window and full-MDE scope.
    if not re.search(r"(?:last|past|preceding|entire|whole) (?:two|2) years?",quote,re.I) or not re.search(r"full (?:depressive |major depressive )?episode|major depressive episode|\bmde\b",quote,re.I):
        return "UNSURE"
    if value == "INTERMITTENT_CURRENT":
        if not below_threshold_interval_supported(quote):
            return "UNSURE"
    return value


def assess_course(answers,*,enabled,age=None):
    duration = assess_duration(answers,enabled=True,patient_age=age)
    applicable = enabled and duration["status"] == "met"
    current = current_mde(answers) if applicable else {"state":"not_assessed","assessment_basis":"not_applicable"}
    payload = _payload(answers,"PDD04")
    fresh = course_current(answers)
    value = payload.get("value") if applicable and fresh else None
    pattern = PATTERNS.get(value)
    conflicts,missing = [],[]
    if pattern and current["state"] in {"present","absent"} and current["state"] != pattern[2]:
        conflicts.append("Reported course conflicts with the independently assessed current MDE status; retain both findings for clinician review.")
    # A lifetime count or shortest recovery interval has no reliable two-year
    # window. Preserve those answers as supporting history, never synthesize a
    # PDD continuity result from them or use a historical MDE as a current one.
    history = [{"question_id":qid,"value":_payload(answers,qid).get("value"),
        "quote":_payload(answers,qid).get("evidence") or _payload(answers,qid).get("raw") or ""}
        for qid in HISTORY_IDS if qid in answers]
    status = "not_assessed" if not enabled else "not_applicable" if not applicable else "unresolved"
    if pattern and not conflicts:
        status = "supported" if current["state"] == pattern[2] else "reported_requires_clinician_review"
        if status != "supported":
            missing.append("Validate the current full-MDE state: the selected period does not independently establish it. The course choice remains a patient report.")
    if applicable and not pattern:
        missing.append("Clarify the two-year PDD-specific MDE course (PDD04); single/recurrent MDD history alone cannot establish it.")
    if value == "EARLIER_WINDOW":
        missing.append("The reported chronic period is historical or the full two-year course window is unavailable; clarify its dates rather than infer a current course.")
    if value == "SHORT_OR_UNCLEAR_BREAKS":
        missing.append("A full current episode with short or uncertain below-threshold intervals does not establish persistent or intermittent course; clarify continuity and eight-week periods.")
    missing.extend(conflicts)
    ref = payload.get("course_reference_date") or reference_date()
    try:
        end = date.fromisoformat(ref)
        start = end.replace(year=end.year-2,day=min(end.day,calendar.monthrange(end.year-2,end.month)[1]))
        window = {"start":start.isoformat(),"end":end.isoformat(),"years":2}
    except (ValueError,TypeError):
        window = {"start":None,"end":None,"years":2}
        if applicable:
            status = "unresolved"
            missing.append("The saved course reference date is invalid; re-establish the review window.")
    return {"applicable":applicable,"status":status,
        "pattern":pattern[0] if pattern and not conflicts else "not_yet_determined",
        "label":pattern[1] if pattern and not conflicts else "Course not yet determined",
        "reported_choice":value,"reported_current_mde":pattern[2] if pattern else None,
        "current_mde":current,"review_window":window,
        "basis":"existing_current_MDE_assessment_and_reported_longitudinal_course" if status == "supported" else "patient_report_requiring_targeted_validation" if pattern else "insufficient_evidence",
        "history_evidence":history,
        "evidence":[{"question_id":"PDD04","value":payload.get("value"),"quote":payload.get("period_answer_text") or payload.get("evidence") or payload.get("raw") or "",
            "question":payload.get("asked") or "","stale":not fresh}] if payload else [],
        "stale":bool(payload) and not fresh,"conflicts":conflicts,"missing_information":missing,
        "requires_clinician_validation":True,"establishes_PDD_diagnosis":False}
