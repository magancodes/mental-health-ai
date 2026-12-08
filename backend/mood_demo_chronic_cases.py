"""Synthetic client demonstrations; all results are verified by production HTTP."""
from copy import deepcopy
from datetime import date
from karma.chronic_duration import reference_date
from karma.adjustment import _months


def add_chronic_cases(add):
    today=date.fromisoformat(reference_date())
    ago=lambda months:_months(today,-months).isoformat()
    pure={"AGE01":"30","B01":"NO","PDD01":"YES","PDD02":"3 years","PDD03":"UP_TO_TWO_MONTHS","PDD04":"PURE_DYSTHYMIC",
        **{qid:"ABSENT" for qid in ("D02","D10","D11","D12","D14","D16","D17")},
        "__chronic":{"energy":"PRESENT","sleep":"PRESENT"},"__chronic_impact":{"functioning":"CLEAR_BUT_MANAGEABLE","distress":"YES"}}
    def pdd(name,story,**overrides):
        add("PDD · "+name,story,{**deepcopy(pure),**overrides})
    pdd("core symptoms and impact","Chronic symptoms and impact support a PDD candidate pending whole-period exclusion review. The separate course form records a pure dysthymic pattern.")
    pdd("adult duration boundary","Exactly two reported years meets the adult duration requirement; exclusions and final validation remain clinician tasks.",PDD02="2 years")
    pdd("adolescent duration boundary","Age sixteen selects a one-year minimum and includes persistent irritability in the chronic controls.",AGE01="16",PDD02="1 year")
    pdd("adult below duration","An eighteen-month pattern falls below the adult duration threshold. Duration-dependent chronic feature and gap questions are skipped.",PDD02="18 months")
    pdd("adolescent eighteen months","The same eighteen-month history meets the adolescent duration minimum and opens shared chronic controls.",AGE01="16",PDD02="18 months")
    pdd("age unknown","Age remains unknown; the system does not assume adulthood or open duration-dependent chronic controls.",AGE01="UNSURE")
    pdd("frequency absent","A long history alone cannot supply the required most-of-day, more-days-than-not pattern.",PDD01="NO")
    pdd("frequency uncertain","Unknown chronic frequency remains unresolved and skips duration-dependent follow-ups.",PDD01="UNSURE")
    pdd("vague duration","The phrase ‘depressed for years’ is retained, not converted into an estimated qualifying duration.",PDD02="Depressed for years")
    pdd("duration crosses cutoff","A reported range of eighteen to thirty months crosses the adult cutoff and stays unresolved.",PDD02="18 to 30 months")
    pdd("one chronic feature","Only one of the six chronic domains is confirmed; MDE symptom counts do not fill the gap.",__chronic={"energy":"PRESENT"})
    pdd("self-esteem and hopelessness","Low self-esteem and hopelessness are separate chronic domains on the existing D14 turn; neither automatically supplies episode worthlessness/guilt.",__chronic={"self_esteem":"PRESENT","hopelessness":"PRESENT"})
    pdd("longest gap exactly two months","Exactly two months is permitted for the longest fully symptom-free interval.",PDD03="2 months")
    pdd("longest gap over two months","A three-month fully symptom-free interval fails persistence for this assessed span; another qualifying span needs timeline review.",PDD03="3 months")
    pdd("longest gap unknown","Completing every question can still leave diagnostic evidence unresolved.",PDD03="UNSURE")
    pdd("no symptom-free interval","Residual chronic symptoms were always present; absence of full MDEs is a different finding.",PDD03="NO_GAP")
    pdd("chronic distress only","Chronic distress can support impact despite preserved chronic functioning. Episode eligibility stays independent.",__chronic_impact={"functioning":"NONE_OR_MINIMAL","distress":"YES"})
    pdd("chronic impact absent","Episode impairment does not supply chronic impairment: both chronic impact alternatives are explicitly negative.",__chronic_impact={"functioning":"NONE_OR_MINIMAL","distress":"NO"})
    pdd("chronic impact uncertain","An uncertain chronic functioning answer and no known distress leave the impact criterion unresolved.",__chronic_impact={"functioning":"UNCERTAIN","distress":"UNSURE"})
    full={qid:"PRESENT" for qid in ("D02","D10","D12","D14")}
    pdd("persistent full MDE","A qualifying current MDE can coexist with the chronic PDD assessment; the primary MDD formulation is retained.",**full,PDD04="PERSISTENT_MDE")
    pdd("intermittent MDE current","A current full MDE and an explicit below-threshold interval describe intermittent course; residual symptoms can remain.",**full,PDD04="INTERMITTENT_CURRENT",PDD03="NO_GAP",E04="YES")
    pdd("intermittent MDE without current","A current subthreshold period does not meet full MDE criteria; a full MDE is reported elsewhere in the two-year course.",PDD04="INTERMITTENT_NO_CURRENT")
    pdd("course uncertain","The chronic pattern is assessed without forcing a pure, persistent or intermittent course label.",PDD04="UNSURE")
    pdd("chronic pattern with a current depressive episode","The current depressive episode supports MDD. The longer-term pattern reaches PDD candidacy while exclusions and its course remain unresolved.",**full,PDD04="UNSURE")
    pdd("historical window","An earlier chronic period is not silently treated as a current two-year course.",PDD04="EARLIER_WINDOW")
    pdd("typed twelve-week interval","The typed twelve-week below-MDE interval meets the bounded eight-week requirement; it is not rejected for differing wording.",**full,PDD04="INTERMITTENT_CURRENT",__responses={"PDD04":{"value":"INTERMITTENT_CURRENT","raw":"Full depressive episode now; in the last two years I had 12 weeks below full MDE threshold."}})
    pdd("bipolar alternative","The chronic assessment stays visible while supported lifetime hypomania directs bipolar review.",B01="YES",**full,PDD04="PERSISTENT_MDE")
    pdd("outside-mood psychosis","Psychotic experiences outside all mood symptoms direct psychosis review; they do not automatically establish a psychotic diagnosis.",P01="PRESENT",P02="YES",P03="YES",P06="PRESENT")
    pdd("chronic medication exposure","Medication started during the chronic pattern but not the assessed depressive period. Exposure alone is not causation.",__chronic_exposure={"MED01_DEP":{"exposure":"YES","timeline":"Medication started two months ago; chronic mood began three years ago"}})
    pdd("chronic medical exposure","A medical condition during the longer-term pattern is recorded separately from episode-specific screens.",__chronic_exposure={"MEDC01_DEP":{"exposure":"YES","timeline":"Thyroid condition diagnosed during the longer-term pattern; timing needs review"}})
    # Reuse a non-MDE presentation for the conditional stressor branch.
    adjustment={"AGE01":"30","B01":"NO","PDD01":"NO","ST01":"YES","ST03":"YES",
        **{qid:"ABSENT" for qid in ("D02","D10","D11","D12","D14","D16","D17")},
        "__stressor":{"ST02":{"stressor":"Ongoing work difficulties","stressor_start":ago(9),"symptom_start":ago(8),"onset":"WITHIN_THREE_MONTHS","scope":"EPISODE"},
            "ST04":{"ended":ago(2),"persistence":"WITHIN_SIX_MONTHS"}}}
    def adj(name,story,**overrides):
        add("Adjustment · "+name,story,{**deepcopy(adjustment),**overrides})
    adj("ongoing consequences","A positive stressor screen opens onset and continuation. Ongoing consequences skip the ended-stressor question.")
    adj("screen negative","A negative stressor response skips all three follow-ups.",ST01="NO")
    adj("screen uncertain","An uncertain stressor relationship stays unresolved without inventing a causal explanation.",ST01="UNSURE")
    adj("ended within six months","The third follow-up appears only when both the stressor and its consequences ended.",ST03="NO")
    adj("continued over six months","Long symptom persistence after both stressor and consequences ended does not support this timing pattern.",ST03="NO",__stressor={"ST02":{**adjustment["__stressor"]["ST02"],"stressor_start":ago(18),"symptom_start":ago(17)},"ST04":{"ended":ago(8),"persistence":"OVER_SIX_MONTHS"}})
    adj("onset predates stressor","Symptoms already present before the identified event cannot simply be attributed to it.",__stressor={"ST02":{**adjustment["__stressor"]["ST02"],"symptom_start":ago(10),"onset":"PREDATED"}})
    adj("late onset","Symptoms first began more than three months after the stressor started.",__stressor={"ST02":{**adjustment["__stressor"]["ST02"],"symptom_start":ago(5),"onset":"AFTER_THREE_MONTHS"}})
    adj("continuation uncertain","Uncertain ongoing consequences remain unresolved and do not assume an end date.",ST03="UNSURE")
    adj("impact not attributed","Impact from another or unclear experience cannot support this stressor reaction.",__stressor={"ST02":{**adjustment["__stressor"]["ST02"],"scope":"UNSURE"}})
    adj("distress requires clinical context","Generic distress alone does not establish disproportionate distress in its cultural and situational context.",F07="NONE_OR_MINIMAL",F08="YES")
    adj("full MDE retained","An identifiable stressor does not replace an otherwise qualifying MDD assessment.",**full)
    adj("chronic review context","A chronic low-mood history with only one chronic feature does not establish PDD; the stressor reaction still needs its own clinician assessment.",PDD01="YES",PDD02="3 years",PDD03="UP_TO_TWO_MONTHS",PDD04="PURE_DYSTHYMIC",__chronic={"energy":"PRESENT"})
