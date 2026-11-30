"""Seed fictional router scenarios for verify_mood_demo.py.

The CLI verifies the published artifact through isolated production HTTP handlers.
The build() helper alone creates an unverified seed for that verification step.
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
                  D21="CURRENT", F07="CLEAR_BUT_MANAGEABLE", B01="YES", B03=4, PDD01="NO", PDD02="UNSURE", PDD03="UNSURE", PDD04="UNSURE", ST01="NO",
                  AGE01="UNSURE", ST02="UNSURE",ST03="UNSURE",ST04="UNSURE", B26="NO", B27="YES", B28="The high-energy period in June 2024, when work and relationships were seriously disrupted.",
                  B04="YES", B29="YES", B23="PAST", B25="NO", P01="ABSENT",
                  D22="2025-03", B30="2025-09", MX01_DEP="NO", MX01_ACT="NO",
                  MX02_DEP="YES", MX03_DEP="YES", MX03_ACT="YES", E04="NO", F08="NO", SEA01="NO", PP01="NO",
                  D04_DETAILS="Sleeping less", D10_DIRECTION="Eating less",
                  D11_DIRECTION="Lost weight", D11_AMOUNT="Not sure", D11_TIMEFRAME="Not sure",
                  E01=2, E02="YES", E03="AT_LEAST_TWO_MONTHS", SEA02="YES", SEA03="YES",
                  SEA04="Low periods in winter, with recovery in spring over several years.",
                  PP02="POSTPARTUM", PP03="Six weeks after delivery",
                  P02="NO", P03="NO", P05=14, P06="ABSENT",
                  SR13="PRESENT", REM01="UNSURE", REM02="UNSURE")
    for qid in ("SR02", "SR03", "SR04", "SR05", "SR06", "SR07", "SR08", "SR10", "SR11", "SR12"):
        values[qid] = "ABSENT"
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
    if qid=="AGE01":
        return "Collects completed age only when demographics are unavailable. Age changes both chronic duration requirements and child/adolescent wording; uncertainty never defaults to adult."
    if qid in {"SUB01_DEP","MED01_DEP","MEDC01_DEP"}:
        return "When chronic mood and duration are established, this same turn captures episode exposure and chronic exposure separately, with timing evidence. Chronic-only exposure never becomes episode exposure or proves causation. Clinicians review the whole chronic period separately."
    if qid in {"D03","D04","D10","D12","D14","F07","F08"}:
        return "With an established chronic pattern, existing controls collect episode and chronic findings separately in one turn. Otherwise the original episode-only question remains. The six PDD symptom domains and attributable impact never substitute for MDE counts."
    if qid in {"ST01","ST02","ST03","ST04"}:
        return "Checks stressor-related onset and continuation only when indicated; competing explanations and any adjustment diagnosis require clinician review."
    if qid == "PDD04":
        return "Separates pure dysthymic, persistent MDE and intermittent MDE courses, with explicit two-year timing. Reuses current MDE evaluation without requiring an MDD primary label."
    if qid == "PDD03":
        return "Records the longest interval entirely free of chronic mood and associated symptoms. Exactly two months is allowed; E03's shortest MDE recovery interval is separate."
    if qid == "PDD02":
        return "Asks for chronic duration only after supported frequency and unresolved timeline; preserves uncertainty and applies an age-adjusted threshold without diagnosing PDD."
    if qid == "PDD01":
        return "Records most-of-day, more-days-than-not mood frequency across a sustained period; does not establish chronic duration or diagnose PDD."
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
    if qid in {"REM01", "REM02"}:
        return "Records current residual symptoms/recovery and its duration, separately from the historical manic episode. Answers never automatically establish remission; clinician determination is required. No additional current-state screening branch is introduced."
    if qid.startswith("SEA"):
        return "Seasonal screens and longitudinal narrative are collected for the selected depression. A positive screen requires clinician assessment; it never automatically confirms the specifier."
    if qid.startswith("PP"):
        return "Collects pregnancy/delivery onset phase and relative timing. A trigger alone never confirms peripartum onset; a clinician must adjudicate the timing evidence."
    if qid.startswith("E0"):
        return "Assesses separate qualifying depressive episodes and recovery between them. Uncertain qualification or separation keeps single-versus-recurrent course unresolved."
    if qid in {"D04_DETAILS", "D10_DIRECTION", "D11_DIRECTION", "D11_AMOUNT", "D11_TIMEFRAME"}:
        return "Collects missing structured detail alongside the existing MDE presence feature. Explicit existing evidence is reused; uncertainty stays unresolved."
    if qid == "F08":
        return "Clinically significant distress OR functional impairment can establish this eligibility finding. Neither is a severity score."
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


# Finite branch/boundary coverage: these are software fixtures, not clinical vignettes
# intended to establish medical correctness independently of clinician criteria.
def add(title, story, overrides, expected=None, review=None):
    SCENARIOS.append((title, story, overrides, expected, review))

mdd = dict(B01="NO")
def dep(title, story, **overrides):
    add("MDD · " + title, story, {**mdd, **overrides})

dep("current single episode", "Qualifying current depression, no activation history, no earlier qualifying depressive episodes.")
dep("historical episode", "The qualifying depressive period has ended. No end date or remission is inferred.", D21="PAST")
dep("timing uncertain", "D21 is uncertain; preserve depression eligibility while leaving episode timing unresolved.", D21="UNSURE")
dep("recurrent", "Two qualifying episodes separated by at least two months of recovery.", E04="YES")
dep("three episodes", "Three qualifying episodes with sufficient separation.", E04="YES", E01=3)
dep("earlier lows uncertain", "Previous low spells are uncertain and must not automatically count as MDEs.", E04="UNSURE", E01="UNSURE", E02="UNSURE", E03="UNSURE")
dep("short recovery", "Recovery was shorter than two months; separate recurrence cannot be assumed.", E04="YES", E03="LESS_THAN_TWO_MONTHS")
dep("no recovery", "Earlier symptoms did not resolve between reported episodes.", E04="YES", E02="NO")
dep("uncertain separation", "Recovery occurred but its duration is unknown.", E04="YES", E03="UNSURE")
dep("one episode after history trigger", "History screen is positive but the total qualifying episode count is one.", E04="YES", E01=1)
dep("distress only", "Functioning is minimally affected; clinically significant distress is present.", F07="NONE_OR_MINIMAL", F08="YES")
dep("neither distress nor impairment", "Both episode eligibility alternatives are explicitly negative.", F07="NONE_OR_MINIMAL", F08="NO")
dep("distress unknown", "No impairment and uncertain distress must remain incomplete.", F07="NONE_OR_MINIMAL", F08="UNSURE")
dep("no core symptom", "Neither depressed mood nor loss of interest is present.", D01="ABSENT", D02="ABSENT")
dep("core uncertain", "No confirmed core symptom, with depressed mood uncertain.", D01="UNCERTAIN", D02="ABSENT")
dep("four domains", "Only four depressive domains are present; appetite and weight must count once.", D04="ABSENT", D12="ABSENT", D14="ABSENT")
dep("five domains", "Exactly five depressive domains are present.", D12="ABSENT", D14="ABSENT")
dep("short duration", "The depressive cluster lasted less than two weeks.", M03=3, D20="NO")
dep("duration uncertain", "Duration remains uncertain rather than silently meeting the threshold.", M03="UNSURE", D20="UNSURE")
dep("unclustered symptoms", "Symptoms did not occur together in the same depressive period.", D19="NO")
dep("clustering uncertain", "Same-period evidence is uncertain.", D19="UNSURE")
dep("weight details", "Weight loss opens direction, amount and timeframe follow-ups; unknown quantities remain unknown.", D11="PRESENT")
dep("increased sleep and appetite", "Explicit follow-up buttons record increased directions separately from symptom presence.", D04_DETAILS="Sleeping more", D10_DIRECTION="Eating more", __responses={"D04":{"raw":"Sleeping more", "value":"PRESENT"}, "D10":{"raw":"Eating much more", "value":"PRESENT"}})
dep("early waking and weight gain", "Directional detail is preserved without automatically establishing deferred melancholic/atypical specifiers.", D04_DETAILS="Waking too early", D11="PRESENT", D11_DIRECTION="Gained weight", __responses={"D04":{"raw":"My sleep changed", "value":"PRESENT"}})
dep("direction unknown", "Presence is known but directional details remain unresolved.", D04_DETAILS="Not sure", D10_DIRECTION="Not sure", D11="PRESENT", D11_DIRECTION="Not sure", __responses={"D04":{"raw":"My sleep changed", "value":"PRESENT"}, "D10":{"raw":"My appetite changed", "value":"PRESENT"}})
for n in (1,2,5):
    dep(f"anxiety {n} positive", "Tests the anxious-distress threshold within the assessed depression.", **{f"A0{i}_DEP":"PRESENT" for i in range(1,n+1)})
dep("anxiety uncertainty", "One confirmed and one uncertain anxiety finding cannot automatically count as two confirmed symptoms.", A01_DEP="PRESENT", A02_DEP="UNCERTAIN")
for n in (2,3):
    dep(f"mixed {n} positive", "Tests the same-episode opposite-pole symptom threshold.", MX01_DEP="YES", MX02_DEP="NO", **{f"MX_{q}_DEP":"PRESENT" for q in ("B05","B06","B08")[:n]})
dep("mixed observability absent", "Three opposite-pole symptoms without the required observable change.", MX01_DEP="YES", MX02_DEP="NO", MX03_DEP="NO", MX_B05_DEP="PRESENT", MX_B06_DEP="PRESENT", MX_B08_DEP="PRESENT")
dep("mixed observability uncertain", "Three opposite-pole symptoms with uncertain observable change.", MX01_DEP="YES", MX02_DEP="NO", MX03_DEP="UNSURE", MX_B05_DEP="PRESENT", MX_B06_DEP="PRESENT", MX_B08_DEP="PRESENT")
dep("seasonal trigger", "Positive screens and longitudinal narrative require clinician confirmation.", SEA01="YES")
dep("seasonal uncertainty", "Uncertain screens open longitudinal clarification without confirmation.", SEA01="UNSURE", SEA02="UNSURE", SEA03="UNSURE", SEA04="UNSURE")
dep("pregnancy onset", "Collect relative pregnancy-onset timing without applying an invented cutoff.", PP01="YES", PP02="PREGNANCY", PP03="During the second trimester")
dep("postpartum onset", "Collect postpartum-onset timing; the screen alone cannot confirm the specifier.", PP01="YES")
dep("peripartum timing unknown", "After-childbirth trigger with missing phase evidence remains unresolved.", PP01="UNSURE", PP02="UNSURE")
dep("before pregnancy", "Onset before pregnancy must not be silently confirmed as peripartum onset.", PP01="YES", PP02="BEFORE_PREGNANCY")
dep("depression psychosis", "Psychotic experiences during the selected depression remain linked to psychotic-features assessment.", P01="PRESENT", P02="YES", P03="NO", P06="PRESENT")
dep("outside mood psychosis", "Outside-mood psychosis activates the existing dedicated review.", P01="PRESENT", P02="YES", P03="YES", P06="PRESENT")
dep("psychosis timing conflict", "Depression overlap is endorsed at P06 but denied at P02; preserve the conflict for clinician clarification.", P01="PRESENT", P02="NO", P03="NO", P06="PRESENT")
for days in (1,2,5,6,7,14,90,"UNSURE"):
    add(f"BP boundary · activation {days} days", "Vary duration with all other hypomanic evidence fixed; no marked impairment, hospitalization or psychosis.", dict(B03=days))
for qid, value, name in [("B04","NO","change not observed"),("B04","UNSURE","observable change unknown"),("B29","NO","no functional change"),("B25","YES","another activation period"),("B26","UNSURE","lifetime mania screen uncertain"),("B27","NO","period not identified"),("B07","ABSENT","no increased energy/activity")]:
    add("BP boundary · "+name, "Tests a single independent bipolar gate rather than inferring it from other answers.", {qid:value, **({"B26":"YES"} if qid=="B27" else {})})
for marker in ("B20","B21","B22"):
    add("BP I · "+marker+" boundary", "One mania boundary with full mood/energy and associated symptoms. Short duration may qualify only under current exception rules.", {"B26":"YES","B03":2,marker:"PRESENT","P01":"PRESENT" if marker=="B22" else "ABSENT","P02":"YES" if marker=="B22" else "NO"})
add("BP I · current mania", "Qualifying current mania with a past depressive episode.", dict(B26="YES",B03=14,B20="PRESENT",B23="CURRENT",D21="PAST"))
add("BP I · past mania without MDE", "Qualifying past mania, but depressive core is negative. Check historical episode selection and specifier routing.", dict(B26="YES",B03=14,B20="PRESENT",D01="ABSENT",D02="ABSENT"))
add("BP I · both periods current", "Both independently assessed qualifying periods are reported current. Timing ambiguity should remain visible for review.", dict(B26="YES",B03=14,B20="PRESENT",B23="CURRENT"))
add("BP II · hypomania without MDE", "Qualifying hypomania without a qualifying depressive episode should not automatically establish Bipolar II.", dict(D01="ABSENT",D02="ABSENT",B23="CURRENT"))
add("BP II · activation mixed and anxious", "Current hypomania with three depressive features and two anxiety features, scoped to activation.", dict(D21="PAST",B23="CURRENT",MX01_ACT="YES",MX_D01_ACT="PRESENT",MX_D02_ACT="PRESENT",MX_D03_ACT="PRESENT",A01_ACT="PRESENT",A02_ACT="PRESENT"))
for suffix in ("DEP","ACT"):
    for stopped in ("YES","NO","UNSURE"):
        add(f"Cause · substance {suffix} stopped {stopped}", "Exercises cessation-dependent substance follow-ups; temporal association does not establish causation.", {f"SUB01_{suffix}":"YES",f"SUB05_{suffix}":"Alcohol use during this period",f"SUB02_{suffix}":"AFTER",f"SUB03_{suffix}":stopped,f"SUB04_{suffix}":"UNCHANGED",f"SUB06_{suffix}":"YES"})
    for response in ("UNCHANGED","NOT_STOPPED","UNSURE"):
        add(f"Cause · medication {suffix} {response}", "Exercises medication onset, cessation and independence branches.", {f"MED01_{suffix}":"YES",f"MED05_{suffix}":"Steroid prescription during this period",f"MED07_{suffix}":"AFTER",f"MED03_{suffix}":response,f"MED04_{suffix}":"YES",f"MED06_{suffix}":"YES"})
    for treated, recovered in (("YES","YES"),("NO","NO"),("UNSURE","UNSURE")):
        add(f"Cause · medical {suffix} treatment {treated}", "Treatment response and persistence after recovery are asked only when applicable.", {f"MEDC01_{suffix}":"YES",f"MEDC06_{suffix}":"Thyroid illness during this period",f"MEDC02_{suffix}":"YES",f"MEDC03_{suffix}":"NO",f"MEDC10_{suffix}":treated,f"MEDC11_{suffix}":recovered,f"MEDC04_{suffix}":"NO",f"MEDC05_{suffix}":"NO",f"MEDC07_{suffix}":"AFTER",f"MEDC08_{suffix}":"YES",f"MEDC09_{suffix}":"YES"})
dep("missing sleep and appetite direction", "Generic typed presence replies require directional follow-ups instead of guessing from prose.",
    __responses={"D04":{"raw":"My sleep changed", "value":"PRESENT"}, "D10":{"raw":"My appetite changed", "value":"PRESENT"}})
dep("high energy clarification", "An explicit increased-energy answer is retained separately and opens opposite-pole clarification without automatically counting mixed features.",
    D03="ABSENT", __responses={"D03":{"raw":"Unusually high", "value":"ABSENT"}})
dep("weight quantity and timeframe", "Explicit quoted numeric details are extracted by a scripted model response, then validated by the real normalizer; unknowns are not fabricated.", D11="PRESENT", D11_AMOUNT="Lost 3 kg", D11_TIMEFRAME="Over 4 weeks", __responses={
    "D11_AMOUNT":{"raw":"Lost 3 kg", "value":"Lost 3 kg", "details":{"weight_amount":{"value":3,"evidence":"3"}, "weight_unit":{"value":"KG","evidence":"kg"}}},
    "D11_TIMEFRAME":{"raw":"Over 4 weeks", "value":"Over 4 weeks", "details":{"timeframe_amount":{"value":4,"evidence":"4"}, "timeframe_unit":{"value":"WEEKS","evidence":"weeks"}}}})
add("Safety · conditional plan and intent", "A positive plan/intent answer opens the two conditional safety questions in the existing protocol.", dict(D18="PRESENT",SR03="PRESENT",SR04="PRESENT"))
for safe in ("PRESENT","ABSENT","UNCERTAIN"):
    add("Safety · ability to stay safe "+safe, "Replays the existing safety protocol unchanged; these fixtures validate its current routing, not a new safety policy.", dict(D18="PRESENT",SR13=safe))
add("Safety · activation mixed trigger", "Current activation with a positive depressive self-harm symptom opens the existing safety branch.", dict(D21="PAST",B23="CURRENT",MX01_ACT="YES",MX_D18_ACT="PRESENT",SR13="ABSENT"))


for residual,duration,name in (
    ("SOME_REMAIN","A few weeks","residual symptoms"),
    ("MOSTLY_USUAL","A few months","mostly recovered"),
    ("MOST_REMAIN","UNSURE","most symptoms remain"),
    ("UNSURE","UNSURE","recovery uncertain"),
    ("MOSTLY_USUAL","UNSURE","recovery duration uncertain"),
):
    add("Remission · "+name, "Historical qualifying mania is preserved. Residual symptoms and duration inform a clinician determination, without adding a current-state screening branch.",
        dict(B26="YES",B03=14,B20="PRESENT",B23="PAST",D01="ABSENT",D02="ABSENT",REM01=residual,REM02=duration), "Bipolar I")
add("BP I · activation timing uncertain", "Lifetime Bipolar I can remain supported while current episode timing requires clarification; no remission inference.",dict(B26="YES",B03=14,B20="PRESENT",B23="UNSURE",D01="ABSENT",D02="ABSENT"),"Bipolar I")
dep("negative core with other criteria unknown", "Both core symptoms are explicitly absent, even though clustering, duration and impact remain uncertain. The failed mandatory core is a known negative.",D01="ABSENT",D02="ABSENT",D19="UNSURE",D20="UNSURE",F07="UNCERTAIN",F08="UNSURE")
dep("one core absent and other uncertain", "Loss of interest is uncertain while depressed mood is denied; preserve the missing core discriminator.",D01="ABSENT",D02="UNCERTAIN")

add("Remission · recovery duration reused", "The typed recovery answer contains an explicit quoted duration. Reuse its validated structured detail and skip the redundant duration question.",
    dict(B26="YES",B03=14,B20="PRESENT",B23="PAST",D01="ABSENT",D02="ABSENT",REM01="MOSTLY_USUAL",
         __responses={"REM01":{"value":"MOSTLY_USUAL", "raw":"Mostly back to normal for three months", "details":{"recovery_duration":{"value":"for three months","evidence":"for three months"}}}}),"Bipolar I")

from mood_demo_chronic_cases import add_chronic_cases
add_chronic_cases(add)


def demo_reply(session,qid,values):
    from karma.chronic_features import period_answer_form,serialize_form,parse_form_reply
    value=values[qid]
    scripted=values.get("__responses",{}).get(qid)
    form=period_answer_form(qid,session.answers,session.mood_route_version,session.patient_age)
    if scripted:
        return scripted["raw"],value,{"details":scripted.get("details")},form
    if form:
        selections={}
        for field in form["fields"]:
            key=field["id"]
            if form.get("kind")=="adjustment":
                selections[key]=values["__stressor"][qid][key]
            elif form.get("kind")=="exposure":
                selections[key]=value if key=="episode" else values.get("__chronic_exposure",{}).get(qid,{}).get(key,"None" if key=="timeline" else "NO")
            elif form.get("kind")=="course":
                selections[key]=value
            elif key=="episode":
                selections[key]=next(o["value"] for o in field["options"] if o.get("episode_value")==value)
            else:
                selections[key]=values.get("__chronic_impact",{}).get(key,"NONE_OR_MINIMAL" if key=="functioning" else "NO") if form.get("kind")=="impact" else values.get("__chronic",{}).get(key,"ABSENT")
        reply=serialize_form(form,selections)
        result=parse_form_reply(form,reply)
        return reply,result["normalized"],result,form
    options=list(chip_options_for(qid))
    return next((label for label,normalized in options if normalized==value),str(value)),value,{},None


def build(*, publish_seed=True):
    scenarios = []
    seen = set()
    for index, (title, story, overrides, expected, review) in enumerate(SCENARIOS):
        values = {**base_values(), **overrides}
        session = Session(id=f"fictional-demo-{index}", mood_route_version=CURRENT_MOOD_ROUTE)
        steps = []
        while qid := session.next_question_id():
            assert len(steps) < 200 and qid not in [s["id"] for s in steps], qid
            selected,value,extra,form=demo_reply(session,qid,values)
            options = [] if form else list(chip_options_for(qid))
            text = patient_facing_text(qid, lifetime_mania_period=values["B26"] != "NO" and values["B27"] == "YES",patient_age=session.patient_age,answers=session.answers,mood_route_version=session.mood_route_version)
            spec = MVP_QUESTIONS[qid]
            module = module_spec_for_qid(qid)
            assert module, qid
            steps.append(dict(id=qid, text=text, category=module["title"], options=options,
                              selected=selected, value=value, feature=spec.feature,
                              answer_form=form,
                              scope=spec.metadata.get("episode_scope", ""), processing=explanation(qid)))
            seen.add(qid)
            session.store_normalized_answer(qid,normalized=value,raw=selected,evidence=extra.get("evidence",selected),asked=text,source="fictional_demo",
                **{key:extra.get(key) for key in ("details","chronic_features","chronic_impact","chronic_exposure","adjustment_details")})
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
        scenarios.append(dict(title=title, story=story, steps=steps, report=report, after=after, expected_primary=expected, responses=values.get("__responses", {}), inputs=overrides))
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
    data = dict(version=CURRENT_MOOD_ROUTE, scenarios=scenarios, catalog=catalog,
                coverage=dict(scenarios=len(scenarios), demonstrated=len(seen), registered=len(catalog),
                              unvisited=[q["id"] for q in catalog if q["id"] not in seen]),
                issues=[])
    root = Path(__file__).resolve().parent.parent
    template = (root / "docs/qa/mood-module-testing.template.html").read_text()
    output = root / "public/mood-module-testing.html"
    if publish_seed:
        output.write_text(template.replace("__DEMO_DATA__", json.dumps(data, ensure_ascii=False, default=str).replace("<", "\\u003c")))
    print(f"Seeded {len(scenarios)} router scenarios; {len(catalog)} registered questions; {len(seen)} distinct questions demonstrated", flush=True)
    return data


if __name__ == "__main__":
    import asyncio
    from verify_mood_demo import verify
    asyncio.run(verify())
