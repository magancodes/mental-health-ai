"""PMDD evidence and consolidated formulation; retrospective evidence is never confirmation.

Prospective records require clinician review on the live route. Menstrual-specific
causal findings are supplied independently; episode exclusions do not clear PMDD.
"""

SCHEMA = "pmdd_assessment_v1"


def _evidence(sources):
    return [{"question_id":s.get("question_id"), "quote":s.get("quote",s.get("evidence","")),
             "value":s.get("value"), "stale":bool(s.get("stale")), "basis":s.get("basis"),
             "question":s.get("question"), "reference_date":s.get("reference_date")}
            for s in sources]


def _criterion(key, label, state, sources=(), **extra):
    evidence=_evidence(sources)
    return {"id":key, "label":label, "state":state, "evidence":evidence,
            "evidence_question_ids":list(dict.fromkeys(s["question_id"] for s in evidence if s["question_id"])), **extra}


def assess_pmdd(answers, version, *, timing, symptoms, impact, differentiation,
                episode_exclusions, route_complete, menstrual_exclusions=None, reviews=None):
    from .mood_mvp_questions import PMDD_DIFFERENTIATION_ROUTES
    enabled=version in PMDD_DIFFERENTIATION_ROUTES
    applicability=(answers.get("PM00") or {}).get("value")
    applicable=enabled and applicability in {"YES","UNSURE"}
    timing_rows={row["question_id"]:row for row in timing["findings"]}
    criteria=[_criterion("applicability","Menstrual assessment applicability",
        "met" if applicability=="YES" else "not_met" if applicability=="NO" else "unresolved" if applicability=="UNSURE" else "not_assessed",
        [{"question_id":"PM00", **(answers.get("PM00") or {})}])]
    timing_ids={"PM01":"premenstrual_onset","PM02":"improvement_after_menses",
                "PM03":"minimal_postmenstrual_symptoms","PM04":"majority_of_cycles"}
    for qid,key in timing_ids.items():
        row=timing_rows[qid]
        state=row["state"]
        reason=None
        if qid=="PM01" and row["value"]=="WORSEN_FINAL_WEEK":
            state="unresolved"
            reason="Final-week worsening was reported; clarify onset of the qualifying cyclical syndrome rather than infer onset from worsening."
        if qid=="PM03" and row["state"]=="met" and (symptoms["conflicts"] or differentiation["persistent_outside_window"] is True):
            state="unresolved"
            reason="Symptom-specific course conflicts with the overall postmenstrual account; preserve both for review."
        evidence=[row]
        if qid=="PM03":
            evidence += [source for domain in symptoms["domains"] if domain["id"] in symptoms["conflicts"] for source in domain["evidence"]]
            evidence += [source for domain in differentiation["symptom_comparisons"] if domain["value"].startswith("PERSISTENT_") for source in domain["sources"]]
        criteria.append(_criterion(key,"Qualifying symptoms emerge in the final week before menstruation" if qid=="PM01" else row["label"],state,evidence,
            reported_state=row["state"],stale=row["stale"],reason=reason))
    for key,label,count,possible,minimum,core_only in (
        ("symptom_count","At least five qualifying symptom domains",symptoms["confirmed_count"],symptoms["possible_count"],5,False),
        ("core_symptom_count","At least one core affective symptom domain",symptoms["core_count"],symptoms["possible_core_count"],1,True)):
        state=("not_assessed" if not symptoms["applicable"] else "met" if count>=minimum
               else "not_met" if possible is not None and possible<minimum else "unresolved")
        sources=[source for domain in symptoms["domains"] if not core_only or domain["core"] for source in domain["evidence"]]
        criteria.append(_criterion(key,label,state,sources,count=count,possible_count=possible,minimum=minimum))
    impact_state=impact["status"] if impact["applicable"] else "not_assessed"
    criteria.append(_criterion("distress_or_interference","Clinically significant distress or interference attributed to premenstrual symptoms",
        impact_state,[source for row in impact["findings"] for source in row["sources"]]))
    diff=differentiation
    outside_clear=diff["outside_window_symptoms"] is False
    relations_resolved=all(row["independent"] is True for row in diff["period_relations"])
    diff_state=("not_assessed" if not diff["applicable"] else "not_met" if diff["premenstrual_exacerbation_pattern"] is True
                else "met" if outside_clear and relations_resolved and not diff["conflicts"] else "unresolved")
    criteria.append(_criterion("not_merely_exacerbation","Presentation is not merely premenstrual exacerbation of another disorder",diff_state,
        [source for row in [*diff["symptom_comparisons"],*diff["period_relations"]] for source in row["sources"]],
        reason="Persistent symptoms with additional premenstrual worsening support PME review." if diff_state=="not_met"
               else "Uses the existing outside-window and assessed-period comparisons; a historical diagnosis alone does not establish the relationship."))
    retrospective_ids=[row["id"] for row in criteria]
    core_met=applicable and all(row["state"]=="met" for row in criteria)
    core_failed=any(row["state"]=="not_met" for row in criteria)
    conflicts=list(dict.fromkeys([*symptoms["conflicts"],*impact["conflicts"],*diff["conflicts"]])) if applicable else []
    if applicable and timing_rows["PM03"]["state"]=="met" and diff["persistent_outside_window"] is True:
        conflicts.append("postmenstrual_remission_vs_outside_persistence")
    core_met=core_met and not conflicts
    from .mood_mvp_questions import PRIMARY_DIAGNOSIS_ROUTE
    prospective = {"state":"not_assessed","implementation_status":"deferred","minimum_symptomatic_cycles":2,
        "confirmed_symptomatic_cycles":None,"prospectively_confirmed":False,"evidence":[]}
    if version == PRIMARY_DIAGNOSIS_ROUTE:
        from .menstrual_tracking import assess_tracking
        prospective = assess_tracking(answers, version, reviews)
    prospective_evidence = list(prospective["evidence"])
    if (prospective.get("review") or {}).get("valid"):
        prospective_evidence.append({"quote":prospective["review"].get("ratings_record_reference", ""),
            "value":prospective["review"]["decision"],"basis":"clinician_reviewed_daily_ratings"})
    criteria += [
        _criterion("prospective_confirmation","At least two prospectively confirmed symptomatic cycles",prospective["state"],prospective_evidence,
            reason="Daily records support the cyclical pattern across at least two symptomatic cycles; final clinician validation remains pending." if prospective["prospectively_confirmed"]
            else "Prospective daily ratings have not been reviewed. Retrospective answers cannot establish confirmation across two symptomatic cycles." if prospective["implementation_status"]=="deferred"
            else " ".join(prospective["missing_information"])),
        _criterion("causal_exclusions","Medication, substance and medical/endocrine explanations of the menstrual pattern","unresolved" if applicable else "not_assessed",
            reason="Menstrual-pattern exclusion review is pending. Existing episode-scoped exclusions cannot clear this criterion.",
            supporting_episode_evidence=episode_exclusions),
    ]
    causal_state=menstrual_exclusions['causal_state'] if menstrual_exclusions is not None else 'unresolved' if applicable else 'not_assessed'
    causal_block=causal_state=='not_met'
    observed_pattern=bool(core_met)
    core_met=core_met and not causal_block
    if menstrual_exclusions is not None:
        criteria[-1].update(state=causal_state,reason='Causal review is scoped to the menstrual presentation; timeline association alone does not prove cause.',
            evidence=_evidence(menstrual_exclusions['evidence']),evidence_question_ids=list(dict.fromkeys(r['question_id'] for r in menstrual_exclusions['evidence'])),
            menstrual_scope_evidence=menstrual_exclusions)
    alternatives=[dict(route) for route in diff["routes"] if route["pathway"]!="continue_PMDD_assessment"] if applicable else []
    if applicable and any(item.get("blocks_primary_mood_diagnosis") for item in episode_exclusions.values() if isinstance(item,dict)):
        alternatives.append({"pathway":"secondary","status":"menstrual_scope_review_required","automatic_diagnosis":False,
            "reason":"An existing assessed-period causal explanation needs comparison with the menstrual pattern; it is not automatically transferred to PMDD."})
    if causal_block:
        alternatives.insert(0,{"pathway":"secondary","status":"supported_menstrual_causal_alternative","automatic_diagnosis":False,
            "reason":"Clinician judged a substance, medication or medical condition likely to explain the menstrual presentation; primary PMDD is held."})
    established=bool(core_met and causal_state=="met" and prospective["prospectively_confirmed"])
    status=("not_assessed" if not enabled or applicability not in {"YES","NO","UNSURE"} else "not_applicable" if not applicable
            else "secondary_pathway_review" if causal_block
            else "alternative_pathway_review" if diff["outside_window_symptoms"] is True
            else "criteria_not_supported_for_assessed_pattern" if core_failed
            else "provisional_diagnosis" if established
            else "prospective_pattern_requires_review" if core_met and prospective["state"]=="not_met"
            else "prospective_pattern_pending_exclusion_review" if core_met and prospective["prospectively_confirmed"]
            else "provisional_pattern_pending_confirmation" if core_met else "insufficient_information")
    labels={
        "provisional_diagnosis":"Premenstrual dysphoric disorder — provisional, awaiting clinician validation",
        "prospective_pattern_requires_review":"Reviewed daily ratings do not confirm the reported PMDD pattern",
        "prospective_pattern_pending_exclusion_review":"Prospective menstrual pattern supported — exclusion review and clinician validation required",
        "secondary_pathway_review":"Primary PMDD held — clinician-supported menstrual causal alternative",
        "not_assessed":"PMDD assessment not completed",
        "not_applicable":"Menstrual assessment not applicable",
        "alternative_pathway_review":"Premenstrual presentation requires underlying-disorder review",
        "criteria_not_supported_for_assessed_pattern":"PMDD pattern requirements not supported for the assessed presentation",
        "provisional_pattern_pending_confirmation":"Provisional PMDD pattern — prospective confirmation and exclusion review required",
        "insufficient_information":"Premenstrual presentation remains insufficiently characterized",
    }
    if core_met and causal_state=="met":
        labels["provisional_pattern_pending_confirmation"]="Provisional PMDD pattern — prospective confirmation and clinician validation required"
    missing=[]
    if applicable:
        if not core_failed or status=="alternative_pathway_review":
            missing += [row["label"]+": "+(row.get("reason") or "evidence remains unresolved") for row in criteria if row["id"] in retrospective_ids and row["state"] in {"unresolved","not_assessed"}]
            missing += diff["missing_information"]
            if causal_state not in {"met","not_met"}:
                missing.append("Review medication, substance and medical/endocrine explanations across the menstrual pattern; episode exclusions do not establish PMDD exclusions.")
        missing += ["Conflicting menstrual evidence requires clinician clarification: "+key for key in conflicts]
        if core_met and prospective["implementation_status"]=="implemented":
            missing += prospective["missing_information"]
        elif core_met:
            missing.append("Prospective daily ratings across at least two symptomatic cycles are required; no reviewed prospective cycle evidence is available.")
        missing.append("Qualified clinician validation of the menstrual assessment remains pending.")
    patient_message=(
        "Your clinician judged substance exposure, medication or a medical condition likely to explain the menstrual symptoms. They will review this finding with you; PMDD has not been established."
        if causal_block else
        ("Your answers suggest a provisional premenstrual dysphoric disorder (PMDD) pattern. This is not a confirmed diagnosis. Daily ratings across at least two symptomatic cycles and clinician validation are still needed."
         if causal_state=="met" else "Your answers suggest a provisional premenstrual dysphoric disorder (PMDD) pattern. This is not a confirmed diagnosis. Daily ratings across at least two symptomatic cycles, review of possible other causes, and clinician validation are still needed.")
        if core_met else
        "Your clinician will review symptoms outside the premenstrual window and whether they worsen before menstruation, alongside the mood assessments already completed. This does not establish PMDD or a new underlying diagnosis."
        if status=="alternative_pathway_review" else
        "Your answers do not currently support the PMDD pattern requirements for the presentation assessed. Your clinician can review these findings with you."
        if status=="criteria_not_supported_for_assessed_pattern" else
        "The relationship between your symptoms and menstrual cycle remains unclear. Your clinician will review the missing or conflicting information."
        if applicable else "")
    if established:
        patient_message="Your assessment supports a provisional diagnosis of premenstrual dysphoric disorder (PMDD), including clinician-reviewed daily ratings across at least two symptomatic cycles. Final clinician validation remains required."
    elif core_met and prospective["prospectively_confirmed"]:
        patient_message="Clinician-reviewed daily ratings support the cyclical pattern. Review of possible other causes and final clinician validation are still needed before a provisional PMDD diagnosis."
    elif core_met and prospective["state"]=="not_met":
        patient_message="The reviewed daily ratings do not confirm the pattern recalled in the interview. Your clinician will review the differences with you; PMDD has not been established."
    return {"schema_version":SCHEMA,"applicable":applicable,"status":status,"label":labels[status],
        "criteria":criteria if enabled else [],"symptom_count":symptoms["confirmed_count"] if applicable else None,
        "core_symptom_count":symptoms["core_count"] if applicable else None,
        "symptom_domains":symptoms["domains"] if applicable else [],"observed_retrospective_pattern_supported":observed_pattern,"retrospective_pattern_supported":bool(core_met),
        "retrospective_support":{"state":"blocked_by_causal_alternative" if causal_block else "supported" if core_met else "not_supported" if core_failed and applicable else "unresolved" if applicable else "not_assessed",
            "criterion_ids":retrospective_ids,"full_criteria_met":False if causal_block or core_failed and applicable else True if core_met and causal_state=="met" else None},
        "prospective_support":prospective,
        "exclusions_state":causal_state,
        "interview_complete":bool(route_complete),"diagnostically_complete":established,"diagnosis_established":established,"diagnosis_confirmed":False,
        "clinician_review_status":"pending" if applicable else "not_requested","requires_clinician_validation":True,
        "alternative_routes":alternatives,"missing_information":list(dict.fromkeys(missing)),"conflicts":conflicts,
        "next_step":"Clinician-led review of the likely secondary explanation for the menstrual symptoms." if causal_block else "Final clinician validation of prospectively supported PMDD." if established else "Complete menstrual-specific exclusion review and clinician validation." if core_met and prospective["prospectively_confirmed"] else "Review the discrepancy between prospective ratings and retrospective history." if core_met and prospective["state"]=="not_met" else "Begin or continue prospective daily ratings and clinician review." if core_met
            else "Review outside-window symptoms and the existing disorder assessments." if status=="alternative_pathway_review"
            else "Clinician review of supported, missing and conflicting menstrual findings." if applicable else None,
        "patient_message":patient_message}


def consolidate_formulation(report):
    """Select a review focus while retaining independent condition assessments."""
    pmdd=report["pmdd_assessment"]
    primary=report["primary"]
    safety=primary in {"Safety urgent","Safety triggered"}
    has_mood=primary not in {"None","Criteria not established","Incomplete assessment",""}
    pattern=pmdd["retrospective_pattern_supported"]
    pme=report["menstrual_differentiation"]["premenstrual_exacerbation_pattern"] is True
    secondary=pmdd["status"]=="secondary_pathway_review"
    menstrual=pmdd["applicable"] and (pattern or pme or secondary)
    summary=report["diagnosis_label"]
    selected="safety" if safety else "existing_mood_assessment" if has_mood else "unresolved"
    if not safety and menstrual:
        finding=("Menstrual presentation has a clinician-supported causal alternative; primary PMDD held" if secondary else ("Provisional PMDD pattern; prospective confirmation and clinician validation pending" if pmdd["exclusions_state"]=="met" else "Provisional PMDD pattern; prospective confirmation, causal review and clinician validation pending") if pattern
                 else "Premenstrual exacerbation pattern; underlying disorder requires review")
        if pmdd["status"] == "provisional_diagnosis":
            finding = "Premenstrual dysphoric disorder — prospectively supported provisional diagnosis; final clinician validation pending"
        elif pmdd["status"] == "prospective_pattern_pending_exclusion_review":
            finding = "Prospective menstrual pattern supported; exclusion review and clinician validation pending"
        elif pmdd["status"] == "prospective_pattern_requires_review":
            finding = "Reviewed daily ratings do not confirm the recalled PMDD pattern; clinician reconciliation required"
        summary=summary+". Separate menstrual assessment: "+finding if has_mood else finding
        if primary == "PMDD":
            summary = finding
            selected = "PMDD"
        if not has_mood:
            selected="secondary" if secondary else "PMDD_pattern" if pattern else "premenstrual_exacerbation_pattern"
    episode = report.get("episode_diagnosis") or {}
    conditions=[
        {"id":"mood_episodes","label":"Separate episode assessment: "+episode["diagnosis_label"] if primary in {"PDD","PMDD"} else report["diagnosis_label"],
         "status":episode["assessment_status"] if primary in {"PDD","PMDD"} else report["assessment_status"],"assessment_ref":"criteria"},
        {"id":"PDD","label":report["pdd_assessment"].get("label", "Persistent depressive disorder assessment"),"status":report["pdd_assessment"]["status"],"assessment_ref":"pdd_assessment"},
        {"id":"adjustment","label":"Adjustment assessment","status":report["adjustment_assessment"]["status"],"assessment_ref":"adjustment_assessment"},
        {"id":"PMDD","label":pmdd["label"],"status":pmdd["status"],"assessment_ref":"pmdd_assessment"},
    ]
    alternatives=[]
    for assessment in (report["pdd_assessment"],report["pmdd_assessment"]):
        for route in assessment["alternative_routes"]:
            if route not in alternatives:
                alternatives.append(dict(route))
    return {"schema_version":"consolidated_mood_formulation_v1","selected_focus":selected,"summary":summary,
        "includes_menstrual_finding":bool(menstrual and not safety),"safety_priority":safety,
        "selection_reason":"Safety follow-up takes priority; disorder-specific evidence is retained separately." if safety
            else "The existing mood formulation is retained alongside independent condition assessments; menstrual certainty does not replace episode criteria." if has_mood
            else "Retrospective menstrual evidence supplies the working review focus; prospective confirmation and clinician validation remain pending. Causal findings are reported separately." if pattern
            else "Persistent symptoms with premenstrual worsening support PME-pattern review without establishing an underlying diagnosis." if pme
            else "No primary mood or supported discrete menstrual pattern is selected; condition-specific findings and alternatives remain for clinician review.",
        "assessments":conditions,"alternative_routes":alternatives,"missing_information":list(report["missing_information"]),
        "interview_complete":report["route_complete"],"requires_clinician_validation":True,"automatic_diagnosis":False}
