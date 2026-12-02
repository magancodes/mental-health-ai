from itertools import product
import unittest
from unittest.mock import AsyncMock, MagicMock

from karma.chronic_features import DOMAINS, symptom_form, serialize_form, parse_form_reply
from karma.clinical import cds_from_session
from karma.interviewer import resume_session
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PDD_FEATURES_ROUTE, PDD_DURATION_ROUTE, get_question_spec, patient_facing_text
from karma.normalizer import normalize_answer, parse_normalize_payload, build_normalize_json_schema
from karma.notes import _record, session_from_record
from karma.packet import build_doctor_packet, packet_markdown
from tests.test_mdd_course import mdd_session


def chronic_session(age=30, frequency="YES", duration="3 years"):
    s = mdd_session(E04="NO")
    s.mood_route_version = PDD_FEATURES_ROUTE
    s.patient_age = age
    s.store_normalized_answer("PDD01", normalized=frequency, raw="Yes", evidence="Yes")
    s.store_normalized_answer("PDD02", normalized=duration, raw=duration, evidence=duration)
    return s


def answer_shared(s, qid, episode="PRESENT", **chronic):
    form = symptom_form(qid, s.answers, s.mood_route_version, s.patient_age)
    selections = {field["id"]: (next(o["value"] for o in field["options"] if o["episode_value"] == episode)
        if field["id"] == "episode" else chronic.get(field["id"], "ABSENT")) for field in form["fields"]}
    text = serialize_form(form, selections)
    result = parse_form_reply(form, text)
    s.store_normalized_answer(qid, normalized=result["normalized"], evidence=result["evidence"], raw=text,
        asked=form["question"], details=result.get("details"), chronic_features=result["chronic_features"])
    return text


class ChronicFeatureTests(unittest.TestCase):
    def test_period_precedes_symptoms_without_new_question_ids(self):
        s = chronic_session()
        route = s.required_ids()
        self.assertLess(route.index("D18"), route.index("PDD01"))
        self.assertLess(route.index("PDD01"), route.index("PDD02"))
        self.assertLess(route.index("PDD02"), route.index("D01"))
        self.assertEqual(len(route), len(set(route)))
        s.mood_route_version = PDD_DURATION_ROUTE
        self.assertEqual(set(route), set(s.required_ids()))
        self.assertTrue(all(source in {"D03", "D04", "D10", "D12", "D14"} for source, _ in DOMAINS.values()))

    def test_dynamic_wording_only_when_chronic_period_supported(self):
        for frequency, duration, age in (("NO","3 years",30),("UNSURE","3 years",30),("YES","1 year",30),("YES","UNSURE",30),("YES","3 years",None)):
            s = chronic_session(age, frequency, duration)
            for qid in {source for source, _ in DOMAINS.values()}:
                self.assertIsNone(symptom_form(qid, s.answers, s.mood_route_version, age))
                self.assertEqual(patient_facing_text(qid, answers=s.answers, mood_route_version=s.mood_route_version, patient_age=age), get_question_spec(qid).text)
        s = chronic_session()
        for qid in {source for source, _ in DOMAINS.values()}:
            form = symptom_form(qid, s.answers, s.mood_route_version, 30)
            self.assertIsNotNone(form)
            self.assertEqual(patient_facing_text(qid, answers=s.answers, mood_route_version=s.mood_route_version, patient_age=30), form["question"])
        s.mood_route_version = PDD_DURATION_ROUTE
        self.assertIsNone(symptom_form("D03", s.answers, s.mood_route_version, 30))

    def test_all_episode_chronic_state_pairs_remain_independent(self):
        for episode, chronic in product(("PRESENT","ABSENT","UNCERTAIN"), repeat=2):
            s = chronic_session()
            answer_shared(s, "D03", episode, energy=chronic)
            report = s.mood_assessment()
            self.assertEqual(report["features"]["low_energy"], episode)
            row = next(r for r in report["chronic_mood"]["associated_features"]["domains"] if r["id"] == "energy")
            self.assertEqual(row["state"], chronic.lower())

    def test_six_domain_count_matrix_does_not_count_episode_only_features(self):
        for states in product(("PRESENT","ABSENT"), repeat=6):
            s = chronic_session()
            values = dict(zip(DOMAINS, states))
            for qid in ("D10","D04","D03","D12","D14"):
                answer_shared(s, qid, **{key: values[key] for key, (source, _) in DOMAINS.items() if source == qid})
            report = s.mood_assessment()
            associated = report["chronic_mood"]["associated_features"]
            count = states.count("PRESENT")
            self.assertEqual(associated["confirmed_count"], count)
            self.assertEqual(associated["status"], "met" if count >= 2 else "not_met")
            self.assertEqual(report["primary"], "MDD")
            self.assertEqual(len(associated["domains"]), 6)

    def test_missing_and_uncertain_are_not_negative_or_legacy_reuse(self):
        s = chronic_session()
        result = s.mood_assessment()["chronic_mood"]["associated_features"]
        self.assertEqual(result["confirmed_count"], 0)
        self.assertTrue(all(r["state"] == "not_assessed" for r in result["domains"]))
        self.assertEqual(result["status"], "unresolved")
        answer_shared(s, "D03", energy="PRESENT")
        answer_shared(s, "D04", sleep="UNCERTAIN")
        self.assertEqual(s.mood_assessment()["chronic_mood"]["associated_features"]["status"], "unresolved")

    def test_self_view_items_are_separate_and_cannot_inflate_mde(self):
        for episode, esteem, hopeless in product(("PRESENT","ABSENT"), repeat=3):
            s = chronic_session()
            answer_shared(s,"D14",episode,self_esteem=esteem,hopelessness=hopeless)
            report = s.mood_assessment()
            self.assertEqual(report["features"]["worthlessness_or_guilt"], episode)
            associated = report["chronic_mood"]["associated_features"]
            self.assertEqual(associated["confirmed_count"], [esteem,hopeless].count("PRESENT"))
        s = chronic_session()
        answer_shared(s,"D14","ABSENT",self_esteem="PRESENT",hopelessness="PRESENT")
        report = s.mood_assessment()
        self.assertEqual(report["features"]["worthlessness_or_guilt"], "ABSENT")
        self.assertEqual(report["chronic_mood"]["associated_features"]["status"], "met")

    def test_directions_remain_episode_specific_and_do_not_add_followups(self):
        s = chronic_session()
        answer_shared(s,"D04",sleep="ABSENT")
        answer_shared(s,"D10",appetite="ABSENT")
        self.assertNotIn("D04_DETAILS", s.required_ids())
        self.assertNotIn("D10_DIRECTION", s.required_ids())
        self.assertEqual(s.answers["D04"]["details"]["sleep_direction"]["value"], "DECREASED")
        self.assertEqual(s.mood_assessment()["chronic_mood"]["associated_features"]["confirmed_count"],0)

    def test_insomnia_does_not_invent_reduced_total_sleep_or_add_a_turn(self):
        s = chronic_session()
        form = symptom_form("D04",s.answers,s.mood_route_version,30)
        text = serialize_form(form,{"episode":"ONSET","sleep":"PRESENT"})
        result = parse_form_reply(form,text)
        s.store_normalized_answer("D04",normalized=result["normalized"],raw=text,evidence=result["evidence"],
            details=result["details"],chronic_features=result["chronic_features"])
        self.assertNotIn("sleep_direction",s.answers["D04"]["details"])
        self.assertEqual(s.answers["D04"]["details"]["sleep_patterns"]["value"],["SLEEP_ONSET_DIFFICULTY"])
        self.assertNotIn("D04_DETAILS",s.required_ids())

    def test_save_reload_resume_and_clinician_packet_keep_scoped_quotes(self):
        s = chronic_session()
        quote = answer_shared(s,"D14",self_esteem="PRESENT",hopelessness="ABSENT")
        s.current_qid = "D04"
        before = s.to_patient()["answer_form"]
        restored = session_from_record(_record(s))
        self.assertEqual(restored.answers["D14"], s.answers["D14"])
        self.assertEqual(restored.answers["D14"]["period_answer_text"], quote)
        self.assertEqual(resume_session(restored)["session"]["answer_form"], before)
        finding = restored.mood_assessment()["chronic_mood"]["associated_features"]
        self.assertEqual(cds_from_session(restored)["chronic_mood"]["associated_features"], finding)
        packet = build_doctor_packet(restored)
        self.assertEqual(packet["chronic_mood"]["associated_features"], finding)
        self.assertIn("Low self-esteem: present", packet_markdown(packet))

    def test_changed_chronic_timeline_invalidates_only_chronic_evidence(self):
        s = chronic_session()
        answer_shared(s,"D03",energy="PRESENT")
        s.store_normalized_answer("PDD02",normalized="4 years",raw="4 years",evidence="4 years")
        report = s.mood_assessment()
        energy = next(r for r in report["chronic_mood"]["associated_features"]["domains"] if r["id"] == "energy")
        self.assertTrue(energy["stale"])
        self.assertEqual(energy["state"], "not_assessed")
        self.assertEqual(report["features"]["low_energy"], "PRESENT")


class SharedNormalizerTests(unittest.IsolatedAsyncioTestCase):
    def spec(self, qid="D03"):
        s = chronic_session()
        form = symptom_form(qid, s.answers, CURRENT_MOOD_ROUTE, 30)
        return get_question_spec(qid).model_copy(update={"text":form["question"],"metadata":{"period_form":form}}), form

    async def test_form_reply_is_deterministic_and_schema_is_scoped(self):
        spec, form = self.spec()
        text = serialize_form(form,{"episode":"LOW","energy":"ABSENT"})
        client = MagicMock()
        client.chat_json = AsyncMock(side_effect=RuntimeError("offline"))
        result = await normalize_answer(spec,text,client)
        self.assertEqual(result["normalized"],"PRESENT")
        self.assertEqual(result["chronic_features"]["energy"]["state"],"ABSENT")
        client.chat_json.assert_not_called()
        schema = build_normalize_json_schema(spec)["schema"]
        self.assertIn("chronic_features",schema["required"])
        self.assertEqual(set(schema["properties"]["chronic_features"]["properties"]),{"energy"})

    async def test_free_text_scope_and_frequency_guards(self):
        spec, _ = self.spec()
        for reply, expected_episode, expected_chronic in (
            ("During chronic low mood I had low energy.","UNCERTAIN",True),
            ("In the particular episode I had low energy nearly every day.","PRESENT",False),
            ("Both periods, low energy.","UNCERTAIN",True),
            ("Yes","UNCERTAIN",False),
        ):
            result = parse_normalize_payload(spec,{"normalized":"PRESENT","evidence":reply,
                "chronic_features":{"energy":{"state":"PRESENT","evidence":reply}}},reply)
            self.assertEqual(result["normalized"],expected_episode)
            self.assertEqual(bool(result["chronic_features"]),expected_chronic)

    async def test_self_view_generic_both_and_guilt_are_not_two_chronic_features(self):
        spec, _ = self.spec("D14")
        for reply in ("Both", "During chronic low mood I felt guilty."):
            result = parse_normalize_payload(spec,{"normalized":"PRESENT","evidence":reply,
                "chronic_features":{key:{"state":"PRESENT","evidence":reply} for key in ("self_esteem","hopelessness")}},reply)
            self.assertEqual(result["chronic_features"],{})

    async def test_explicit_uncertainty_remains_distinct_from_unasked(self):
        spec, _ = self.spec("D14")
        result = parse_normalize_payload(spec,{"normalized":"UNCERTAIN","evidence":"Not sure",
            "chronic_features":{key:{"state":"UNCERTAIN","evidence":"Not sure"} for key in ("self_esteem","hopelessness")}},"Not sure")
        self.assertEqual(result["chronic_features"]["self_esteem"]["state"],"UNCERTAIN")
        self.assertEqual(result["chronic_features"]["hopelessness"]["state"],"UNCERTAIN")
