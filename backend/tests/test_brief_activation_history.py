"""A short separate-period history must not borrow the current episode's criteria."""
import unittest

from karma.brief_activation_history import history_form, parse_findings
from karma.chronic_features import serialize_form, parse_form_reply
from karma.mood_mvp_questions import CURRENT_MOOD_ROUTE, PMDD_EXCLUSIONS_ROUTE, mvp_route, patient_facing_text
from karma.mood_rules import determine_diagnosis
from tests import test_live_pathway_api as live
from tests.test_live_pathway_api import interview_values


def findings(**changes):
    return {**dict(change="YES", disruption="NO", hospitalization="NO", psychosis="NO"), **changes}


def reply(**changes):
    selected = findings()
    selected.update(changes)
    return serialize_form(history_form("B33", CURRENT_MOOD_ROUTE), selected)


def answers(**changes):
    return {qid: {"value": value} for qid, value in interview_values(B23="CURRENT", B25="YES", **changes).items()}


class BriefActivationHistoryTests(unittest.TestCase):
    def test_only_two_followups_reuse_other_period_question(self):
        route = mvp_route(answers(), mood_route_version=CURRENT_MOOD_ROUTE)
        index = route.index("B25")
        self.assertEqual(route[index:index + 3], ("B25", "B32", "B33"))
        self.assertIn("other similar periods", patient_facing_text("B25", mood_route_version=CURRENT_MOOD_ROUTE))
        for qid in ("B03", "B04", "B05", "B07", "B20", "B21", "B22"):
            self.assertEqual(route.count(qid), 1)

    def test_no_followup_for_denial_established_mania_or_old_route(self):
        for changes, version in ((dict(B25="NO"), CURRENT_MOOD_ROUTE),
                                 (dict(B03=7, B20="PRESENT", B26="YES", B27="YES"), CURRENT_MOOD_ROUTE),
                                 ({}, PMDD_EXCLUSIONS_ROUTE)):
            values = interview_values(B23="CURRENT", B25="YES")
            values.update(changes)
            route = mvp_route({q: {"value": v} for q, v in values.items()}, mood_route_version=version)
            self.assertNotIn("B32", route)
            self.assertNotIn("B33", route)

    def test_negative_boundary_preserves_bipolar_ii(self):
        a = answers(B32=8, B33=reply())
        self.assertEqual(determine_diagnosis(a, mood_route_version=CURRENT_MOOD_ROUTE), ["Bipolar II"])

    def test_positive_uncertain_and_incomplete_history_never_establish_mania(self):
        for changes in (dict(disruption="YES"), dict(hospitalization="YES"), dict(psychosis="YES"), dict(change="UNSURE")):
            a = answers(B32=10, B33=reply(**changes))
            self.assertEqual(determine_diagnosis(a, mood_route_version=CURRENT_MOOD_ROUTE), ["Complete bipolar assessment"])
        for changes in (dict(B32="UNSURE", B33=reply()), dict(B32=8, B33="No")):
            self.assertEqual(determine_diagnosis(answers(**changes), mood_route_version=CURRENT_MOOD_ROUTE), ["Complete bipolar assessment"])

    def test_structured_fields_are_independent_and_unqualified_no_cannot_clear_history(self):
        form = history_form("B33", CURRENT_MOOD_ROUTE)
        text = reply(psychosis="YES")
        self.assertEqual(parse_findings(text)["psychosis"], "YES")
        self.assertEqual(parse_findings(text)["hospitalization"], "NO")
        self.assertEqual(parse_form_reply(form, text)["normalized"], text)
        self.assertIsNone(parse_form_reply(form, "No"))


class BriefActivationHistoryApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_separate_period_review_and_negative_history_through_live_outputs(self):
        runner = live.LivePathwayApiTests()
        for selected, expected in ((findings(), "Bipolar II"),
                                   ({**findings(), "hospitalization": "YES"}, "Complete bipolar assessment"),
                                   ({key: "UNSURE" for key in findings()}, "Complete bipolar assessment")):
            with self.subTest(selected=selected):
                values = interview_values(B23="CURRENT", B25="YES", B32=14,
                    __form_values={"B33": selected})
                result = await runner.run_interview(values, expected, resume_on_form="B33")
                self.assertEqual([step["id"] for step in result["steps"]].count("B33"), 1)
                for output in (result["report"], result["record_cds"], result["packet"]):
                    self.assertEqual(output["mania_review"]["brief_other_period_history"]["findings"], selected)
                from karma.packet import packet_markdown
                self.assertIn("Other similar activation period", packet_markdown(result["packet"]))
