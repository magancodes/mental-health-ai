import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.chronic_course import PATTERNS, course_form, current_mde
from karma.chronic_features import parse_form_reply, serialize_form
from karma.clinical import cds_from_session
from karma.mood_mvp_questions import PDD_IMPACT_ROUTE, PMDD_EXCLUSIONS_ROUTE, get_question_spec, is_answered
from karma.normalizer import normalize_answer, parse_normalize_payload
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from tests.test_chronic_features import chronic_session


def course_session(full=True, timing="CURRENT"):
    s = chronic_session()
    s.mood_route_version = PMDD_EXCLUSIONS_ROUTE
    s.store_normalized_answer("D21", normalized=timing)
    if not full:
        for qid in ("D02", "D10", "D11", "D12", "D14", "D16", "D17"):
            s.store_normalized_answer(qid, normalized="ABSENT", raw="Absent", evidence="Absent")
    return s


def answer_course(s, value):
    form = course_form("PDD04", s.answers, s.mood_route_version, s.patient_age)
    text = serialize_form(form, {"course":value})
    result = parse_form_reply(form, text)
    s.store_normalized_answer("PDD04", normalized=result["normalized"], evidence=result["evidence"], raw=text, asked=form["question"])
    return text


class ChronicCourseTests(unittest.TestCase):
    def test_no_full_mde_required_and_mdd_course_remains_independent(self):
        for full, codes in ((False,("PURE_DYSTHYMIC","INTERMITTENT_NO_CURRENT")),
                            (True,("PERSISTENT_MDE","INTERMITTENT_CURRENT"))):
            for code in codes:
                with self.subTest(code=code):
                    s = course_session(full)
                    before = s.mood_assessment()
                    self.assertEqual(s.required_ids().count("PDD04"),1)
                    if not full:
                        self.assertNotIn("E04",s.required_ids())
                    answer_course(s,code)
                    report = s.mood_assessment()
                    course = report["chronic_mood"]["course_assessment"]
                    self.assertEqual(course["pattern"],PATTERNS[code][0])
                    self.assertEqual(course["status"],"supported")
                    self.assertTrue(course["requires_clinician_validation"])
                    self.assertFalse(course["establishes_PDD_diagnosis"])
                    for key in ("primary","diagnosis_label","course","course_assessment"):
                        self.assertEqual(report[key],before[key])

    def test_choices_follow_current_mde_evaluator(self):
        for full, present, absent in ((True,"INTERMITTENT_CURRENT","PURE_DYSTHYMIC"),
                                      (False,"PURE_DYSTHYMIC","PERSISTENT_MDE")):
            s = course_session(full)
            values = {o["value"] for o in course_form("PDD04",s.answers,s.mood_route_version,30)["fields"][0]["options"]}
            self.assertIn(present,values)
            self.assertNotIn(absent,values)
            self.assertIn("UNSURE",values)
            self.assertIn("EARLIER_WINDOW",values)

    def test_past_or_uncertain_period_does_not_supply_current_mde(self):
        for timing in ("PAST","UNSURE"):
            s = course_session(timing=timing)
            self.assertEqual(current_mde(s.answers)["state"],"not_assessed")
            answer_course(s,"INTERMITTENT_NO_CURRENT")
            course = s.mood_assessment()["chronic_mood"]["course_assessment"]
            self.assertEqual(course["status"],"reported_requires_clinician_review")
            self.assertTrue(course["missing_information"])
        s = course_session()
        s.store_normalized_answer("D19",normalized="UNSURE")
        self.assertEqual(current_mde(s.answers)["state"],"uncertain")
        answer_course(s,"PURE_DYSTHYMIC")
        self.assertEqual(s.mood_assessment()["chronic_mood"]["course_assessment"]["status"],"reported_requires_clinician_review")

    def test_contradictory_report_is_retained_without_supported_pattern(self):
        s = course_session()
        s.store_normalized_answer("PDD04",normalized="PURE_DYSTHYMIC",raw="No full depressive episode at any time in the last two years")
        course = s.mood_assessment()["chronic_mood"]["course_assessment"]
        self.assertEqual(course["status"],"unresolved")
        self.assertEqual(course["pattern"],"not_yet_determined")
        self.assertEqual(course["reported_choice"],"PURE_DYSTHYMIC")
        self.assertTrue(course["conflicts"])

    def test_uncertainty_and_short_or_historical_windows_stay_unresolved(self):
        for code in ("UNSURE","SHORT_OR_UNCLEAR_BREAKS","EARLIER_WINDOW"):
            s = course_session()
            answer_course(s,code)
            self.assertTrue(is_answered(s.answers,"PDD04"))
            course = s.mood_assessment()["chronic_mood"]["course_assessment"]
            self.assertEqual(course["status"],"unresolved")
            self.assertEqual(course["pattern"],"not_yet_determined")

    def test_lifetime_episode_history_and_mde_gaps_do_not_define_window(self):
        s = course_session(False)
        for qid,value in (("E04","YES"),("E01",4),("E02","YES"),("E03","AT_LEAST_TWO_MONTHS")):
            s.store_normalized_answer(qid,normalized=value)
        course = s.mood_assessment()["chronic_mood"]["course_assessment"]
        self.assertEqual(course["pattern"],"not_yet_determined")
        self.assertEqual(len(course["history_evidence"]),4)
        # Earlier lifetime episodes do not prevent a pure pattern in this window.
        answer_course(s,"PURE_DYSTHYMIC")
        self.assertEqual(s.mood_assessment()["chronic_mood"]["course_assessment"]["status"],"supported")

    def test_evidence_changes_reopen_course_but_unrelated_answers_do_not(self):
        for qid,value in (("D21","PAST"),("E04","YES"),("PDD02","4 years"),("F08","YES")):
            s = course_session()
            answer_course(s,"PERSISTENT_MDE")
            s.store_normalized_answer(qid,normalized=value,raw=str(value))
            self.assertFalse(is_answered(s.answers,"PDD04"),qid)
            course = s.mood_assessment()["chronic_mood"]["course_assessment"]
            self.assertTrue(course["stale"])
            self.assertTrue(course["evidence"][0]["stale"])
            self.assertEqual(course["evidence"][0]["value"],"PERSISTENT_MDE")
        s = course_session()
        answer_course(s,"PERSISTENT_MDE")
        s.store_normalized_answer("SEA01",normalized="YES")
        self.assertTrue(is_answered(s.answers,"PDD04"))

    def test_conditional_route_and_older_interviews(self):
        for frequency,duration,age in (("NO","3 years",30),("YES","6 months",30),("YES","3 years",None)):
            s = chronic_session(age,frequency,duration)
            s.mood_route_version = PMDD_EXCLUSIONS_ROUTE
            self.assertNotIn("PDD04",s.required_ids())
        s = course_session()
        s.mood_route_version = PDD_IMPACT_ROUTE
        self.assertNotIn("PDD04",s.required_ids())
        self.assertIsNone(course_form("PDD04",s.answers,s.mood_route_version,30))

    def test_saved_window_evidence_and_controls_survive_reload(self):
        s = course_session()
        text = answer_course(s,"INTERMITTENT_CURRENT")
        s.current_qid = "PDD04"
        restored = session_from_record(_record(s))
        self.assertEqual(restored.answers["PDD04"],s.answers["PDD04"])
        self.assertTrue(is_answered(restored.answers,"PDD04"))
        course = s.mood_assessment()["chronic_mood"]["course_assessment"]
        self.assertEqual(restored.to_patient()["answer_form"],s.to_patient()["answer_form"])
        self.assertEqual(cds_from_session(restored)["chronic_mood"]["course_assessment"],course)
        packet = build_doctor_packet(restored)
        self.assertEqual(packet["chronic_mood"]["course_assessment"],course)
        self.assertIn(text,packet_markdown(packet))
        self.assertEqual(course["review_window"]["years"],2)


class CourseNormalizerTests(unittest.IsolatedAsyncioTestCase):
    async def test_course_form_and_exact_choice_do_not_need_model_or_sidecars(self):
        s = course_session()
        form = course_form("PDD04",s.answers,s.mood_route_version,30)
        spec = get_question_spec("PDD04").model_copy(update={"text":form["question"],"metadata":{"period_form":form}})
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
        for text in (serialize_form(form,{"course":"INTERMITTENT_CURRENT"}),form["fields"][0]["options"][0]["label"]):
            result = await normalize_answer(spec,text,client)
            self.assertIn(result["normalized"],PATTERNS)
            self.assertNotIn("chronic_features",result)
            self.assertNotIn("chronic_impact",result)
        client.chat_json.assert_not_called()

    async def test_vague_chronic_history_or_unscoped_full_episode_is_not_course(self):
        spec = get_question_spec("PDD04")
        for code,text in (("PERSISTENT_MDE","Depressed for years"),
                          ("PURE_DYSTHYMIC","Never had a full depressive episode"),
                          ("INTERMITTENT_CURRENT","A full depressive episode now and breaks in the last two years"),
                          ("INTERMITTENT_CURRENT","Full depressive episode now; in the last two years, less than eight weeks below full MDE threshold"),
                          ("INTERMITTENT_CURRENT","Full depressive episode now and eight weeks of depressed mood in the last two years")):
            result = parse_normalize_payload(spec,{"normalized":code,"evidence":text},text)
            self.assertEqual(result["normalized"],"UNSURE")

    async def test_scoped_natural_course_evidence_remains_available(self):
        spec = get_question_spec("PDD04")
        for code,text in (("PURE_DYSTHYMIC","No full depressive episode in the last two years"),
                          ("PERSISTENT_MDE","Full depressive episode throughout the last two years, including now"),
                          ("INTERMITTENT_CURRENT","Full depressive episode now, with at least eight weeks below full MDE threshold in the last two years"),
                          ("INTERMITTENT_NO_CURRENT","A full depressive episode in the last two years, but none now")):
            result = parse_normalize_payload(spec,{"normalized":code,"evidence":text},text)
            self.assertEqual(result["normalized"],code)
