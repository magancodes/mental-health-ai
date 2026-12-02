from itertools import product
import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.chronic_features import period_answer_form, parse_form_reply, serialize_form
from karma.clinical import cds_from_session
from karma.interviewer import resume_session
from karma.mood_mvp_questions import PDD_IMPACT_ROUTE, PDD_GAPS_ROUTE, get_question_spec, patient_facing_text
from karma.normalizer import normalize_answer, parse_normalize_payload, build_normalize_json_schema
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from tests.test_chronic_features import chronic_session, answer_shared

FUNCTIONS = ("NONE_OR_MINIMAL", "CLEAR_BUT_MANAGEABLE", "MAJOR_DISRUPTION", "UNCERTAIN")
DISTRESS = ("YES", "NO", "UNSURE")


def impact_session(age=30, frequency="YES", duration="3 years"):
    s = chronic_session(age, frequency, duration)
    s.mood_route_version = PDD_IMPACT_ROUTE
    return s


def answer_impact(s, qid, episode, chronic):
    form = period_answer_form(qid,s.answers,s.mood_route_version,s.patient_age)
    key = "functioning" if qid == "F07" else "distress"
    text = serialize_form(form,{"episode":episode,key:chronic})
    result = parse_form_reply(form,text)
    s.store_normalized_answer(qid,normalized=result["normalized"],evidence=result["evidence"],raw=text,
        asked=form["question"],chronic_impact=result["chronic_impact"])
    return text


def expected_impact(level, distress):
    if level in {"CLEAR_BUT_MANAGEABLE","MAJOR_DISRUPTION"} or distress == "YES":
        return True
    return False if level == "NONE_OR_MINIMAL" and distress == "NO" else None


class ChronicImpactTests(unittest.TestCase):
    def test_existing_questions_and_saved_route_are_preserved(self):
        s = impact_session()
        current = s.required_ids()
        self.assertEqual(current.count("F07"),1)
        self.assertEqual(current.count("F08"),1)
        self.assertEqual(current[current.index("F07") + 1],"F08")
        s.mood_route_version = PDD_GAPS_ROUTE
        self.assertEqual(s.required_ids(),current)
        for qid in ("F07","F08"):
            self.assertIsNone(period_answer_form(qid,s.answers,s.mood_route_version,30))
            self.assertEqual(patient_facing_text(qid,answers=s.answers,mood_route_version=s.mood_route_version,patient_age=30),get_question_spec(qid).text)

    def test_dynamic_mode_requires_supported_chronic_mood_and_duration(self):
        for frequency, span, age in (("NO","3 years",30),("UNSURE","3 years",30),("YES","6 months",30),
                                     ("YES","UNSURE",30),("YES","3 years",None)):
            s = impact_session(age,frequency,span)
            for qid in ("F07","F08"):
                self.assertIsNone(period_answer_form(qid,s.answers,s.mood_route_version,age))
                self.assertEqual(patient_facing_text(qid,answers=s.answers,mood_route_version=s.mood_route_version,patient_age=age),get_question_spec(qid).text)
        s = impact_session()
        for qid in ("F07","F08"):
            form = period_answer_form(qid,s.answers,s.mood_route_version,30)
            self.assertEqual(form["kind"],"impact")
            self.assertEqual(len(form["fields"]),2)
            self.assertEqual(patient_facing_text(qid,answers=s.answers,mood_route_version=s.mood_route_version,patient_age=30),form["question"])

    def test_two_period_truth_tables_remain_independent(self):
        for e_function,e_distress,c_function,c_distress in product(FUNCTIONS,DISTRESS,FUNCTIONS,DISTRESS):
            with self.subTest(episode=(e_function,e_distress),chronic=(c_function,c_distress)):
                s = impact_session()
                before = s.mood_assessment()["criteria"]["major_depressive_episode"]["domain_count"]
                answer_impact(s,"F07",e_function,c_function)
                answer_impact(s,"F08",e_distress,c_distress)
                report = s.mood_assessment()
                main = report["criteria"]["major_depressive_episode"]
                impact = report["chronic_mood"]["impact"]
                expected = expected_impact(c_function,c_distress)
                self.assertIs(main["distress_or_impairment"],expected_impact(e_function,e_distress))
                self.assertIs(impact["distress_or_impairment"],expected)
                self.assertEqual(impact["status"],"met" if expected is True else "not_met" if expected is False else "unresolved")
                self.assertEqual(main["domain_count"],before)
                if expected_impact(e_function,e_distress) is False:
                    self.assertFalse(main["symptom_met"])

    def test_episode_answers_do_not_fill_unasked_chronic_impact(self):
        s = impact_session()
        report = s.mood_assessment()
        self.assertTrue(report["criteria"]["major_depressive_episode"]["distress_or_impairment"])
        impact = report["chronic_mood"]["impact"]
        self.assertIsNone(impact["impairment"])
        self.assertIsNone(impact["distress"])
        self.assertEqual(impact["status"],"unresolved")
        self.assertTrue(all(item["state"] == "not_assessed" for item in impact["findings"]))
        self.assertTrue(any("Chronic distress or impairment" in item for item in report["missing_information"]))

    def test_distress_alone_or_impairment_alone_resolves_criterion_without_clearing_unknown(self):
        for function,distress in (("UNCERTAIN","YES"),("CLEAR_BUT_MANAGEABLE","UNSURE")):
            s = impact_session()
            answer_impact(s,"F07","NONE_OR_MINIMAL",function)
            answer_impact(s,"F08","NO",distress)
            impact = s.mood_assessment()["chronic_mood"]["impact"]
            self.assertEqual(impact["status"],"met")
            self.assertTrue(any(item["state"] == "uncertain" for item in impact["findings"]))
            self.assertEqual(impact["missing_information"],[])

    def test_chronic_evidence_changes_invalidate_impact_but_not_episode_values(self):
        s = impact_session()
        answer_impact(s,"F07","CLEAR_BUT_MANAGEABLE","MAJOR_DISRUPTION")
        answer_impact(s,"F08","NO","YES")
        s.store_normalized_answer("PDD02",normalized="4 years",raw="4 years",evidence="4 years")
        report = s.mood_assessment()
        self.assertTrue(report["criteria"]["major_depressive_episode"]["distress_or_impairment"])
        impact = report["chronic_mood"]["impact"]
        self.assertEqual(impact["status"],"unresolved")
        self.assertTrue(all(item["state"] == "not_assessed" and item["stale"] for item in impact["findings"]))
        answer_impact(s,"F07","CLEAR_BUT_MANAGEABLE","MAJOR_DISRUPTION")
        answer_impact(s,"F08","NO","YES")
        answer_shared(s,"D03",energy="PRESENT")
        self.assertEqual(s.mood_assessment()["chronic_mood"]["impact"]["status"],"unresolved")

    def test_impact_is_not_a_seventh_chronic_symptom_and_does_not_invalidate_gap(self):
        s = impact_session()
        s.store_normalized_answer("PDD03",normalized="2 months",raw="2 months",evidence="2 months")
        before = s.mood_assessment()["chronic_mood"]
        answer_impact(s,"F07","CLEAR_BUT_MANAGEABLE","MAJOR_DISRUPTION")
        answer_impact(s,"F08","NO","YES")
        after = s.mood_assessment()["chronic_mood"]
        self.assertEqual(after["associated_features"],before["associated_features"])
        self.assertEqual(after["persistence"],before["persistence"])

    def test_reload_resume_packet_and_cds_preserve_attributable_quotes(self):
        s = impact_session()
        first = answer_impact(s,"F07","CLEAR_BUT_MANAGEABLE","NONE_OR_MINIMAL")
        second = answer_impact(s,"F08","NO","YES")
        impact = s.mood_assessment()["chronic_mood"]["impact"]
        s.current_qid = "F08"
        pending = s.to_patient()["answer_form"]
        restored = session_from_record(_record(s))
        for qid,text in (("F07",first),("F08",second)):
            self.assertEqual(restored.answers[qid],s.answers[qid])
            self.assertEqual(restored.answers[qid]["period_answer_text"],text)
        self.assertEqual(resume_session(restored)["session"]["answer_form"],pending)
        self.assertEqual(cds_from_session(restored)["chronic_mood"]["impact"],impact)
        packet = build_doctor_packet(restored)
        self.assertEqual(packet["chronic_mood"]["impact"],impact)
        self.assertIn("Chronic significant emotional distress: present",packet_markdown(packet))
        self.assertNotIn("PDD",restored.mood_assessment()["diagnosis_label"])


class ImpactNormalizerTests(unittest.IsolatedAsyncioTestCase):
    def spec(self,qid):
        s = impact_session()
        form = period_answer_form(qid,s.answers,s.mood_route_version,30)
        return get_question_spec(qid).model_copy(update={"text":form["question"],"metadata":{"period_form":form}}),form

    async def test_exact_form_is_deterministic_and_uses_separate_typed_schema(self):
        for qid,episode,chronic,key in (("F07","NONE_OR_MINIMAL","MAJOR_DISRUPTION","functioning"),("F08","YES","NO","distress")):
            spec,form = self.spec(qid)
            text = serialize_form(form,{"episode":episode,key:chronic})
            client = MagicMock()
            client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
            result = await normalize_answer(spec,text,client)
            self.assertEqual(result["normalized"],episode)
            self.assertEqual(result["chronic_impact"][key]["value"],chronic)
            self.assertNotIn("chronic_features",result)
            schema = build_normalize_json_schema(spec)["schema"]
            self.assertIn("chronic_impact",schema["required"])
            self.assertNotIn("chronic_features",schema["properties"])
            client.chat_json.assert_not_called()

    async def test_episode_and_chronic_quotes_cannot_supply_each_other(self):
        for qid,key,positive,unknown in (("F07","functioning","MAJOR_DISRUPTION","UNCERTAIN"),("F08","distress","YES","UNSURE")):
            spec,_ = self.spec(qid)
            for reply,main,chronic in (("During chronic low mood its symptoms caused major distress and disrupted work.",unknown,True),
                                        ("During the particular episode low mood caused significant distress and major work disruption.",positive,False),
                                        ("Chronic knee pain caused work disruption.",unknown,False),("Yes",unknown,False)):
                result = parse_normalize_payload(spec,{"normalized":positive,"evidence":reply,
                    "chronic_impact":{key:{"value":positive,"evidence":reply}}},reply)
                self.assertEqual(result["normalized"],main)
                self.assertEqual(bool(result["chronic_impact"]),chronic)

    async def test_significant_impact_does_not_require_daily_frequency(self):
        for qid,key,value in (("F07","functioning","CLEAR_BUT_MANAGEABLE"),("F08","distress","YES")):
            spec,_ = self.spec(qid)
            reply = "In both periods the low mood caused significant distress and clear problems at work."
            result = parse_normalize_payload(spec,{"normalized":value,"evidence":reply,
                "chronic_impact":{key:{"value":value,"evidence":reply}}},reply)
            self.assertEqual(result["normalized"],value)
            self.assertEqual(result["chronic_impact"][key]["value"],value)

    async def test_unknown_and_invalid_values_never_become_absent(self):
        for qid,key,value in (("F07","functioning","UNCERTAIN"),("F08","distress","UNSURE")):
            spec,_ = self.spec(qid)
            result = parse_normalize_payload(spec,{"normalized":value,"evidence":"Not sure",
                "chronic_impact":{key:{"value":value,"evidence":"Not sure"}}},"Not sure")
            self.assertEqual(result["normalized"],value)
            self.assertEqual(result["chronic_impact"][key]["value"],value)
            bad = parse_normalize_payload(spec,{"normalized":value,"evidence":"Not sure",
                "chronic_impact":{key:{"value":"ABSENT","evidence":"Not sure"}}},"Not sure")
            self.assertEqual(bad["chronic_impact"],{})

    async def test_mild_or_explicitly_insignificant_distress_cannot_be_model_positive(self):
        spec,_ = self.spec("F08")
        for reply in ("In both periods low mood caused only mild distress.",
                      "In both periods low mood caused distress that was not significant."):
            result = parse_normalize_payload(spec,{"normalized":"YES","evidence":reply,
                "chronic_impact":{"distress":{"value":"YES","evidence":reply}}},reply)
            self.assertEqual(result["normalized"],"UNSURE")
            self.assertEqual(result["chronic_impact"],{})
