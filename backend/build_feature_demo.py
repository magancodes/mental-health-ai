"""Build a fictional, read-only walkthrough from the current question registry/rules.

Run from backend: .venv/bin/python build_feature_demo.py
No database, network, session persistence or language-model calls are made.
"""
import json
from pathlib import Path

from karma.mood_mvp_questions import (
    CURRENT_MOOD_ROUTE, MIXED_SYMPTOMS, MVP_QUESTIONS,
    chip_options_for, patient_facing_text,
)
from karma.notes import module_spec_for_qid
from karma.session import Session
from karma.causality import evidence_hash, scoped_evidence_hash


def base_values():
    values = dict(M00="I've been feeling low", M03=14, D19="YES", D20="YES",
                  D21="CURRENT", F07="CLEAR_BUT_MANAGEABLE", B01="YES", B03=4,
                  B26="NO", B27="YES", B28="The high-energy period in June 2024, when work and relationships were seriously disrupted.",
                  B04="YES", B29="YES", B23="PAST", B25="NO", P01="ABSENT",
                  D22="2025-03", B30="2025-09", MX01_DEP="NO", MX01_ACT="NO",
                  MX02_DEP="YES", MX03_DEP="YES", MX03_ACT="YES")
    for qid in ("D01", "D02", "D03", "D04", "D10", "D12", "D14", "B05", "B07", "B02", "B06", "B08", "B09"):
        values[qid] = "PRESENT"
    for qid in ("D11", "D16", "D17", "D18", "B16", "B11", "B12", "B13", "B20", "B21", "B22"):
        values[qid] = "ABSENT"
    for suffix in ("ACT", "DEP"):
        for base in ("SUB01", "MED01", "MEDC01"):
            values[f"{base}_{suffix}"] = "NO"
        for base in ("A01", "A02", "A03", "A04", "A05"):
            values[f"{base}_{suffix}"] = "ABSENT"
        for base in MIXED_SYMPTOMS[suffix]:
            values[f"MX_{base}_{suffix}"] = "ABSENT"
    return values


def explanation(qid):
    if qid == "B26":
        return "Immediately follows the existing safety sequence. YES or UNSURE opens period identification. A positive screen alone does not establish mania."
    if qid in {"B27", "B28"}:
        return "Identifies one activation period. If identified, its full activation assessment moves here, before the remaining depression questions. Unidentified history stays unresolved."
    if qid == "B03":
        return "Stores consecutive days. Four days supports the hypomania duration check; fewer than four can raise an other specified bipolar alternative. Seven days alone does not establish mania."
    if qid == "B04":
        return "Stores whether others noticed a change, separately from functional change at B29."
    if qid == "B29":
        return "Stores unequivocal functional change in the same selected period. UNSURE holds hypomania evidence unresolved; NO does not meet this requirement."
    if qid in {"B20", "B21", "B22"}:
        return "A reported mania boundary leads to mania review. Supported full mania routes to Bipolar I; incomplete criteria remain visible. Activation psychosis cannot support hypomania."
    if qid == "B25":
        return "Checks for additional activation periods. Other unassessed periods can leave lifetime mania exclusion unresolved."
    if qid in {"D21", "B23"}:
        return "Stores current versus historical timing separately from lifetime episode qualification. Clear timing can identify current depression or hypomania."
    if qid in {"D22", "B30"}:
        return "Asked only when both qualifying periods ended. The backend compares date intervals; overlapping or uncertain dates leave the most recent episode unresolved. No remission is inferred."
    if qid.startswith("A0"):
        return "Episode-specific anxious-distress evidence, including most-days frequency. Two confirmed eligible symptoms support the specifier; uncertainty remains visible. General concentration or restlessness answers are not automatically reused."
    if qid.startswith("MX01"):
        return "Opening same-episode overlap screen. YES, UNSURE, or existing overlap evidence opens the conditional symptom branch. NO without a hint skips it."
    if qid.startswith("MX02"):
        return "Distinguishes activation confined to depression from a separate activation period. Confined activation can support an MDD-with-mixed-features alternative. Missing or conflicting lifetime history holds the bipolar conclusion."
    if qid.startswith("MX03"):
        return "Checks observable change for the opposite-pole symptoms. At least three confirmed eligible symptoms plus observable change are needed for support."
    if qid.startswith("MX_"):
        return "Counts this eligible opposite-pole symptom only in the identified episode, with the stated frequency. Separate historical activation is not copied here. Irritability, distractibility and agitation are not substitutes."
    if qid.startswith(("SUB", "MED")):
        if qid.startswith("MED07"):
            return "The sole medication-onset question. BEFORE or AFTER records mood symptom onset relative to this medication change; UNSURE remains unresolved. No second onset question is asked, and timing alone does not prove causation."
        if qid.startswith("MEDC10"):
            return "Records whether the illness was treated. The treatment-response question appears only after YES; NO marks it not applicable, and uncertainty is retained for clinician review."
        if qid.startswith("MEDC11"):
            return "Records whether the illness improved or resolved. Persistence after recovery is asked only after YES; ongoing illness does not become evidence of persistence after recovery."
        return "Stores cause evidence separately for activation (_ACT) and depression (_DEP). Positive or uncertain screens open timeline and independence questions. Follow-ups depend on cessation, treatment and recovery status. Association alone does not establish causation; unresolved evidence remains for clinician review."
    if qid.startswith("P"):
        return "Separates lifetime psychotic experiences, activation/depression overlap and outside-mood timing. Outside-mood evidence opens Psychosis review. Unresolved or conflicting evidence holds Bipolar II pending assessment."
    if qid in {"B05", "B16", "B07", "B06", "B02", "B12", "B08", "B09", "B11", "B13"}:
        return "Reuses activation questions for the selected period. Hypomania needs mood plus increased energy/activity and three associated features, or four when mood is irritable only. Features must belong to this same period."
    if qid == "D18" or qid.startswith("SR"):
        return "Existing safety handling is preserved. Safety findings can open the established clinician-led safety sequence."
    return "Existing intake evidence. The backend stores this question's normalized value and uses episode clustering, duration and impairment checks rather than a scale score to establish episode evidence."


SCENARIOS = [
    ("Clear Bipolar II", "Current depression and one distinct past four-day hypomanic period; all causal screens negative.", {}, "Bipolar II", None),
    ("Mixed features + anxious distress", "Three eligible activation symptoms during the current depression, observable change, a separate past hypomanic period, and two anxious symptoms.", dict(MX01_DEP="YES", MX_B05_DEP="PRESENT", MX_B06_DEP="PRESENT", MX_B08_DEP="PRESENT", A01_DEP="PRESENT", A02_DEP="PRESENT"), "Bipolar II", None),
    ("Current hypomania", "A past depressive episode ended before the current high-energy period. The opening explicitly identifies that historical depression.", dict(M00="I feel unusually energetic now. For the low-mood questions, I am describing a separate depressive period that ended in March 2025.", M03="UNSURE", D21="PAST", B23="CURRENT"), "Bipolar II", None),
    ("Both ended: clear chronology", "The patient is discussing historical episodes: depression ended March 2025 and hypomania ended September 2025.", dict(M00="My mood is usual now. I am here to discuss a low-mood period that ended in March 2025 and a separate high-energy period that ended in September 2025.", M03="UNSURE", D21="PAST", B23="PAST"), "Bipolar II", None),
    ("Both ended: uncertain chronology", "The patient names two historical periods ending in the same approximate month. Their order cannot be established.", dict(M00="My mood is usual now. The following low-mood answers refer to an episode that ended around September 2025. A high-energy period also ended around then, but I cannot remember the order.", M03="UNSURE", D21="PAST", B23="PAST", D22="2025-09", B30="2025-09"), "Bipolar II", None),
    ("Lifetime mania", "The early boundary screen identifies a period with sufficient duration and marked impairment.", dict(B26="YES", B27="YES", B03=14, B20="PRESENT"), "Bipolar I", None),
    ("Psychosis during activation", "The early screen and selected-period assessment consistently report psychosis during activation. The period is evaluated for mania rather than accepted as hypomania.", dict(B26="YES", B27="YES", B22="PRESENT", P02="YES", P03="NO", P06="ABSENT", B28="A four-day high-energy period in June 2024, when I heard voices other people could not hear."), None, None),
    ("Short activated period", "The activated period lasted three consecutive days; remaining activation evidence is retained.", dict(B03=3), "MDD", None),
    ("Missing functional change", "Others noticed a change, but functional change is uncertain. These are separate findings.", dict(B29="UNSURE"), "Complete bipolar assessment", None),
    ("Irritable only: three features", "Irritable-only mood with three associated features does not reach the four-feature threshold.", dict(B05="ABSENT", B16="PRESENT", B09="ABSENT", B11="ABSENT", B12="ABSENT", B13="ABSENT"), "MDD", None),
    ("Irritable only: four features", "Adding racing thoughts supplies the fourth associated feature for this same period.", dict(B05="ABSENT", B16="PRESENT", B11="ABSENT", B12="ABSENT", B13="ABSENT"), "Bipolar II", None),
    ("Cause review and correction", "Alcohol use during depression opens that period's follow-ups. Symptoms predated use and remained after cessation; similar episodes occurred independently. A fictional clinician records UNLIKELY.", dict(SUB01_DEP="YES", SUB05_DEP="Alcohol: two drinks nightly during that low-mood period; I later stopped.", SUB02_DEP="BEFORE", SUB03_DEP="YES", SUB04_DEP="UNCHANGED", SUB06_DEP="YES"), "Causality hold", "cause"),
    ("Medication timeline", "A steroid dose increase preceded activation. One onset question captures AFTER. The medication has not been reduced or stopped, so no post-cessation persistence question is asked. Causation still requires clinician review.", dict(MED01_ACT="YES", MED05_ACT="A prescribed steroid dose was increased shortly before that high-energy period.", MED03_ACT="NOT_STOPPED", MED04_ACT="YES", MED07_ACT="AFTER"), "Causality hold", None),
    ("Medical illness timeline", "A thyroid illness began before depression. It was treated and improved, so treatment response and persistence after improvement are both applicable. Similar depression had occurred without that illness.", dict(MEDC01_DEP="YES", MEDC06_DEP="A thyroid illness was diagnosed before the low-mood period, treated, and improved.", MEDC02_DEP="YES", MEDC03_DEP="NO", MEDC10_DEP="YES", MEDC11_DEP="YES", MEDC04_DEP="NO", MEDC05_DEP="NO", MEDC07_DEP="AFTER", MEDC08_DEP="YES", MEDC09_DEP="YES"), "Causality hold", None),
    ("Outside-mood psychosis review", "Psychotic experiences outside prominent mood episodes hold the conclusion. A fictional clinician adjudicates the competing explanation.", dict(P01="PRESENT", P02="NO", P03="YES", P05=14, P06="ABSENT"), "Psychosis review", "psychosis"),
    ("MDD with mixed features", "No separate activation period; three eligible activation symptoms occur within depression, with observable change.", dict(B01="NO", MX01_DEP="YES", MX02_DEP="NO", MX_B05_DEP="PRESENT", MX_B06_DEP="PRESENT", MX_B08_DEP="PRESENT"), "MDD", None),
]


def build():
    scenarios = []
    seen = set()
    for index, (title, story, overrides, expected, review) in enumerate(SCENARIOS):
        values = {**base_values(), **overrides}
        session = Session(id=f"fictional-demo-{index}", mood_route_version=CURRENT_MOOD_ROUTE)
        steps = []
        while qid := session.next_question_id():
            assert len(steps) < 120 and qid not in [s["id"] for s in steps], qid
            value = values[qid]
            options = list(chip_options_for(qid))
            selected = next((label for label, normalized in options if normalized == value), str(value))
            text = patient_facing_text(qid, lifetime_mania_period=values["B26"] != "NO" and values["B27"] == "YES")
            spec = MVP_QUESTIONS[qid]
            module = module_spec_for_qid(qid)
            assert module, qid
            steps.append(dict(id=qid, text=text, category=module["title"], options=options,
                              selected=selected, value=value, feature=spec.feature,
                              scope=spec.metadata.get("episode_scope", ""), processing=explanation(qid)))
            seen.add(qid)
            session.store_normalized_answer(qid, normalized=value, raw=selected, asked=text, source="fictional_demo")
            session.update_clinical_state()
        report = session.finalize_diagnosis()
        if expected:
            assert report["primary"] == expected, (title, report["primary"])
        after = None
        if review:
            record = dict(source="clinician", clinician_id="fictional-reviewer", rationale="Fictional review: depressive symptoms preceded the alcohol exposure, similar episodes occurred without it, and symptoms continued after cessation. Alcohol was judged unlikely to be the primary cause of this period.", decision="UNLIKELY")
            if review == "cause":
                record.update(episode_scope="assessed_depression", evidence_hash=scoped_evidence_hash(session.answers, "assessed_depression"))
                session.causality_reviews["assessed_depression"] = {"substance": record}
            else:
                record.update(decision="NO_BETTER_EXPLANATION", rationale="Fictional clinician review of the outside-mood experiences and longitudinal history found no better competing psychotic explanation for the mood episodes; this is an illustrative adjudication, not an automatic conclusion from P01-P06.", timing_findings={}, evidence_hash=evidence_hash(session.answers))
                session.causality_reviews["psychosis"] = record
            after = dict(review=record, report=session.mood_assessment())
            assert after["report"]["primary"] == "Bipolar II"
        scenarios.append(dict(title=title, story=story, steps=steps, report=report, after=after))
    catalog = []
    for qid, spec in MVP_QUESTIONS.items():
        module = module_spec_for_qid(qid)
        if module:
            catalog.append(dict(id=qid, category=module["title"], text=patient_facing_text(qid),
                                options=list(chip_options_for(qid)), feature=spec.feature,
                                scope=spec.metadata.get("episode_scope", ""), processing=explanation(qid)))
    # Unscoped cause items remain readable for historical routes, but new
    # intakes use only the episode-scoped instances (and one medication onset).
    from karma.mood_mvp_questions import RULE_OUT_QUESTIONS
    catalog = [q for q in catalog if q["id"] not in {*RULE_OUT_QUESTIONS, "MED02_ACT", "MED02_DEP"}]
    data = dict(version=CURRENT_MOOD_ROUTE, scenarios=scenarios, catalog=catalog)
    root = Path(__file__).resolve().parent.parent
    template = (root / "docs/qa/bipolar-feature-demo.template.html").read_text()
    output = root / "public/bipolar-feature-demo.html"
    output.write_text(template.replace("__DEMO_DATA__", json.dumps(data, ensure_ascii=False, default=str).replace("<", "\\u003c")))
    print(f"Built {output}: {len(scenarios)} verified scenarios; {len(catalog)} registered questions; {len(seen)} distinct questions demonstrated")


if __name__ == "__main__":
    build()
