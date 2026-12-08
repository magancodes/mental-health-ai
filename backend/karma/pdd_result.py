"""Consolidated PDD evidence, independent of interview completion and MDD label."""


def assess_pdd(chronic,*,enabled,bundle,episode_exclusions,psychosis,primary,route_complete,chronic_exclusions=None,primary_diagnosis_only=False,bipolar_history_unresolved=False):
    core = [
        {"id":"chronic_mood","label":"Chronic mood frequency","state":{"supported":"met","absent":"not_met","uncertain":"unresolved"}.get(chronic["status"],"not_assessed"),"evidence_question_ids":["PDD01"]},
        {"id":"duration","label":"Age-adjusted chronic duration","state":chronic["duration"]["status"],"evidence_question_ids":["PDD01","PDD02"]},
        {"id":"associated_features","label":"At least two chronic associated features","state":chronic["associated_features"]["status"],"evidence_question_ids":["D03","D04","D10","D12","D14"]},
        {"id":"persistence","label":"No symptom-free interval over two months","state":chronic["persistence"]["status"],"evidence_question_ids":["PDD03"]},
        {"id":"impact","label":"Distress or impairment attributable to the chronic pattern","state":chronic["impact"]["status"],"evidence_question_ids":["F07","F08"]},
    ]
    for row in core:
        if row["state"] == "below_threshold":
            row["state"] = "not_met"
        if row["state"] == "not_applicable":
            row.update(state="not_assessed",reason="Prerequisite chronic pattern has not been established")
    core_met = all(row["state"] == "met" for row in core)
    bipolar_positive = bundle["lifetime_mania"] == "met" or bundle["hypomania"].get("met")
    bipolar_clear = bundle["lifetime_mania"] == "not_met" and bundle["hypomania"].get("status") == "not_met"
    if primary_diagnosis_only and (bipolar_history_unresolved or primary in {"Complete bipolar assessment", "Evaluate mania", "Longitudinal review"}):
        bipolar_clear = False
    exclusions = [
        {"id":"bipolar_gate","label":"Lifetime mania/hypomania gate","state":"not_met" if bipolar_positive else "met" if bipolar_clear else "unresolved",
         "basis":"existing_lifetime_and_selected_activation_assessment","evidence_question_ids":["B01","B26","B27","B03","B04","B29"]},
        {"id":"causal_exclusions","label":"Substance, medication and medical explanation of the chronic pattern","state":"unresolved",
         "basis":"existing_reviews_are_episode_scoped","supporting_episode_evidence":episode_exclusions,
         "review_note":"Review the full chronic period; selected-episode exclusions cannot clear chronic causality."},
        {"id":"psychosis_exclusion","label":"Psychosis timing and competing psychotic disorders","state":"unresolved",
         "basis":"existing_psychosis_timing_requires_chronic_formulation_review","supporting_timing":psychosis,
         "review_note":"Psychosis outside mood symptoms requires the psychosis pathway; absence alone does not adjudicate all competing psychotic disorders."},
    ]
    if chronic_exclusions is not None and chronic_exclusions["applicable"]:
        exclusions[1].update(state=chronic_exclusions["causal_state"],basis="whole_chronic_period_clinician_review",review_note="Substance, medication and medical findings are reviewed separately for the whole chronic period.")
        exclusions[2].update(state=chronic_exclusions["psychosis_state"],basis="whole_chronic_period_clinician_review",review_note="Whole-period psychosis review; outside-mood experiences still require the existing psychosis pathway.")
    alternative_routes = []
    if bipolar_positive or primary in {"Bipolar I","Bipolar II","Complete bipolar assessment","Evaluate mania","Longitudinal review"}:
        alternative_routes.append({"pathway":"bipolar","reason":"Lifetime mania/hypomania or unresolved activation evidence requires the existing bipolar pathway.","automatic_diagnosis":False})
    if psychosis.get("outside_mood_state") == "present":
        alternative_routes.append({"pathway":"psychosis","reason":"Psychosis outside mood symptoms requires existing psychosis-module review.","automatic_diagnosis":False})
    episode_causal = any(item.get("blocks_primary_mood_diagnosis") for item in episode_exclusions.values() if isinstance(item,dict))
    causal=episode_causal
    if chronic_exclusions is not None and chronic_exclusions["applicable"]:
        causal=chronic_exclusions["causal_state"]=="not_met"
    if episode_causal or causal or primary == "Causality hold":
        alternative_routes.append({"pathway":"secondary","reason":"Existing clinician-adjudicated episode causality needs review against the chronic timeline.","automatic_diagnosis":False})
    if primary == "MDD":
        alternative_routes.append({"pathway":"MDD","reason":"Existing MDD assessment retained; it does not prevent assessment of an accompanying chronic pattern.","automatic_diagnosis":False})
    blocked = bipolar_positive or psychosis.get("outside_mood_state") == "present" or causal or (chronic_exclusions or {}).get("psychosis_state")=="not_met"
    if (chronic_exclusions or {}).get("psychosis_state")=="not_met" and not any(r["pathway"]=="psychosis" for r in alternative_routes):
        alternative_routes.append({"pathway":"psychosis","reason":"Clinician judged a competing psychotic explanation of the chronic pattern supported.","automatic_diagnosis":False})
    core_failed = any(row["state"] == "not_met" for row in core)
    course = chronic["course_assessment"]
    core_supported = core_met and (primary_diagnosis_only or course["status"] == "supported")
    provisional = bool(enabled and primary_diagnosis_only and core_met and not blocked and all(row["state"] == "met" for row in exclusions))
    status = "not_assessed" if not enabled else "alternative_pathway_review" if blocked else "criteria_not_supported_for_assessed_period" if core_failed else "provisional_diagnosis" if provisional else "candidate_requires_clinician_review" if core_supported else "insufficient_information"
    missing = list(chronic["missing_information"])
    if core_failed:
        for row in exclusions:
            if row["id"] != "bipolar_gate":
                row.update(state="not_assessed",review_note="A core PDD criterion is not supported for this assessed period; chronic exclusion review is not required to establish that failure.")
    if enabled and not core_failed and not blocked:
        if exclusions[1]["state"]!="met":
            missing.append("Clinician must review substance/medication and medical causality across the full chronic period; episode-scoped negatives do not clear PDD exclusions.")
        if exclusions[2]["state"]!="met":
            missing.append("Clinician must validate psychosis timing and competing psychotic-disorder explanations for the chronic presentation.")
        if not bipolar_clear and not bipolar_positive:
            missing.append("Lifetime mania/hypomania gate remains unresolved; complete existing bipolar review before a PDD conclusion.")
    return {"status":status,"core_criteria_met":core_met,"criteria":core+exclusions,
        **({"provisional_diagnosis_supported":provisional,
            "label":"Persistent depressive disorder (dysthymia) — provisional" if provisional else "Persistent depressive disorder assessment"} if primary_diagnosis_only else {}),
        "course_pattern":course,"timeline":{"frequency":chronic["evidence"],"duration":chronic["duration"],"symptom_free_intervals":chronic["persistence"]},
        "interview_complete":bool(route_complete),"diagnostically_complete":provisional,
        "clinician_review_status":"pending" if enabled else "not_requested","requires_clinician_validation":True,
        "missing_information":list(dict.fromkeys(missing)),"alternative_routes":alternative_routes,
        "alternative_reviews":[],
        "deferred_assessments":[] if primary_diagnosis_only else [{"id":key,"state":"not_assessed","reason":"Point 7 deferred by request"}
            for key in ("onset","severity","remission","PDD_specific_specifiers")],
        "diagnosis_confirmed":False,"code":None,
        "patient_message":"Your answers support provisional persistent depressive disorder (dysthymia), awaiting clinician validation." if provisional else "Your answers have been recorded. Your clinician will review the longer-term mood pattern and any remaining uncertainties."}
