/* Verified synthetic replays. Clinical decisions are supplied by production Python,
   never recalculated in this viewer. Viewing or replaying does not save patient data. */
(() => {
  "use strict";
  const storedData=JSON.parse(document.getElementById("data").textContent);
  // Expand lossless dictionary references; clinical findings are never derived here.
  function unpackFixtures(packed){
    if(packed.format!=="mood-fixture-dictionary-v1")return packed;
    const cache=[];
    function decode(value){
      if(value===null||typeof value!=="object")return value;
      const index=value["@"];
      if(cache[index]===undefined){const node=packed.nodes[index];cache[index]=node.o?Object.fromEntries(node.o.map(([key,value])=>[key,decode(value)])):node.a?node.a.map(decode):node.s;}
      return cache[index];
    }
    return decode(packed.root);
  }
  const data=unpackFixtures(storedData);
  const clientTitles=new Set(data.client_scenarios||data.scenarios.map(s=>s.title));
  const $=id=>document.getElementById(id);
  let scenario=0,step=0,reviewStage=0,showResults=false;
  const human=value=>String(value ?? "Not assessed").replaceAll("_"," ");
  const text=(id,value)=>{$(id).textContent=value ?? "";};
  function el(tag,content,cls){const node=document.createElement(tag);if(content!=null)node.textContent=content;if(cls)node.className=cls;return node;}
  function option(parent,label,value){const node=el("option",label);node.value=String(value);parent.append(node);}
  function family(s){
    if(data.scenario_groups?.[s.title])return data.scenario_groups[s.title];
    if(s.title.startsWith("PMDD"))return "PMDD / premenstrual exacerbation";
    if(s.title.startsWith("Option"))return "Answer-option boundaries";
    if(s.title.startsWith("PDD"))return "Persistent depressive disorder";
    if(s.title.startsWith("Adjustment"))return "Adjustment / stressor reactions";
    if(s.title.startsWith("Clinician"))return "Clinician sign-off";
    if(s.title.startsWith("Remission"))return "Bipolar I · remission";
    if(s.title.startsWith("MDD"))return "Major depressive disorder";
    if(s.title.startsWith("BP I ·")||["Lifetime mania","Psychosis during activation"].includes(s.title))return "Bipolar I";
    if(s.title.startsWith("Cause")||s.title.includes("timeline")||s.title.includes("review and correction"))return "Substance / medical explanations";
    if(s.title.startsWith("Safety"))return "Existing safety pathway";
    if(s.title.startsWith("Seasonal")||s.title.startsWith("Peripartum"))return "Clinician specifier reviews";
    return "Bipolar II & bipolar boundaries";
  }
  function inLibrary(s){return $("library").value==="qa"||clientTitles.has(s.title);}
  function libraryChanged(select=true){
    $("family").replaceChildren();option($("family"),"All pathways","");
    [...new Set(data.scenarios.filter(inLibrary).map(family))].forEach(x=>option($("family"),x,x));
    scenarioOptions(select);
  }
  function current(){const s=data.scenarios[scenario],stage=reviewStage?s.after.trail[reviewStage-1]:s;return {s,trail:s.after?.trail||[],r:stage.report,clinician:stage.clinician_view};}
  function status(value){const node=el("span",human(value),"status");if(["met","supported","clinician_supported","cleared","present"].includes(value))node.classList.add("positive");else if(["not_met","not_supported","absent"].includes(value))node.classList.add("negative");else node.classList.add("open");return node;}
  function row(parent,label,value,note){const node=el("div",null,"criterion");const top=el("div",null,"criterion-head");top.append(el("strong",label),status(value));node.append(top);if(note)node.append(el("p",note,"small"));parent.append(node);}
  function card(parent,title,description){const node=el("section",null,"clinical-card");node.append(el("h3",title));if(description)node.append(el("p",description,"small"));parent.append(node);return node;}
  function fact(label,value){const node=el("div",null,"fact");node.append(el("span",label,"small"),el("strong",value||"Not established"));$("facts").append(node);}
  function shareState(){
    const params=new URLSearchParams({case:current().s.title,step:step+1,review:reviewStage});
    if(showResults)params.set("view","results");
    history.replaceState(null,"","#"+params);
  }
  function revealWithin(list,item){
    if(!item?.getBoundingClientRect)return;
    const bounds=list.getBoundingClientRect(),entry=item.getBoundingClientRect();
    if(entry.top<bounds.top)list.scrollTop+=entry.top-bounds.top;
    else if(entry.bottom>bounds.bottom)list.scrollTop+=entry.bottom-bounds.bottom;
    if(entry.left<bounds.left)list.scrollLeft+=entry.left-bounds.left;
    else if(entry.right>bounds.right)list.scrollLeft+=entry.right-bounds.right;
  }
  function openCase(index,at=0,stage=0,results=false){
    if(index<0||index>=data.scenarios.length)return;
    if(!inLibrary(data.scenarios[index])){$("library").value="qa";libraryChanged(false);}
    scenario=index;
    const selected=data.scenarios[scenario];
    step=Math.max(0,Math.min(at,selected.steps.length-1));
    reviewStage=Math.max(0,Math.min(stage,selected.after?.trail?.length||0));
    showResults=results||reviewStage>0;
    $("caseContent").hidden=false;
    render();
    revealWithin($("scenarioList"),[...$("scenarioList").children].find(button=>Number(button.dataset.index)===scenario));
  }
  function visit(title,at=0){$("family").value="";$("scenarioSearch").value="";scenarioOptions(false);openCase(data.scenarios.findIndex(s=>s.title===title),at);tab("walk");}
  function scenarioOptions(select=true){
    const f=$("family").value,q=$("scenarioSearch").value.trim().toLowerCase();$("scenarioList").replaceChildren();
    const matches=[];
    data.scenarios.forEach((s,i)=>{if(inLibrary(s)&&(!f||family(s)===f)&&(!q||`${s.title} ${s.story} ${s.steps.map(x=>x.id).join(" ")}`.toLowerCase().includes(q))){
      matches.push(i);
      const button=el("button",s.title,"case");button.dataset.index=i;button.setAttribute("type","button");
      button.append(el("span",`${s.steps.length} questions · ${family(s)}`));button.onclick=()=>openCase(i);$("scenarioList").append(button);
    }});
    text("caseCount",`${matches.length} matching scenarios`);
    const libraryCount=data.scenarios.filter(inLibrary).length;
    text("scenarioMetric",libraryCount);
    if(!matches.length){$("scenarioList").append(el("p","No matching scenarios. Try a different search.","empty"));$("caseContent").hidden=true;}
    else if(select){
      if(matches.includes(scenario)){$("caseContent").hidden=false;render();}
      else openCase(matches[0]);
    }
  }
  function renderAnswer(q){
    const holder=$("options");holder.replaceChildren();
    if(q.answer_form){
      holder.className="paired-fields";
      q.answer_form.fields.forEach(field=>{
        const line=q.selected.split("\n").find(line=>line.startsWith(field.label+": "));
        const saved=q.stored||{};
        const structured=field.id==="episode"?saved.value:field.id==="course"?saved.value:saved.chronic_features?.[field.id]?.state||saved.chronic_impact?.[field.id]?.value||saved.chronic_exposure?.[field.id]?.value||saved.adjustment_details?.[field.id]?.value;
        const selected=line?.slice(field.label.length+2)||field.options?.find(o=>o.value===structured)?.label||(field.type==="text"?structured:null)||"Not established by this typed reply";
        const item=el("div",null,"answer-field");item.append(el("label",field.label));
        if(field.options){const select=el("select");select.disabled=true;select.setAttribute("aria-label",field.label);option(select,"Not established by this typed reply","");field.options.forEach(o=>{option(select,o.label,o.value);if(o.label===selected)select.value=o.value;});item.append(select,el("p",selected,"small"));const more=el("details");more.append(el("summary","Available options"));const list=el("ul");field.options.forEach(o=>list.append(el("li",o.label)));more.append(list);item.append(more);}
        else item.append(el("p",selected,"read-field"));
        holder.append(item);
      });
      if(!q.selected.split("\n").some(line=>q.answer_form.fields.some(f=>line.startsWith(f.label+": "))))holder.append(el("p",`Typed evidence: “${q.selected}”`,"evidence-note"));
    }else{
      holder.className="chips";
      const matches=(label,value)=>label===q.selected||(q.selected===String(q.stored?.value??q.value)&&value===(q.stored?.value??q.value));
      q.options.forEach(([label,value])=>holder.append(el("span",label,"chip"+(matches(label,value)?" chosen":""))));
      if(!q.options.some(([label,value])=>matches(label,value)))holder.append(el("p",q.selected,"read-field"));
    }
    text("routeNote",q.next_question_id ? `Next question in this recorded route: ${q.next_question_id}` : "This recorded interview has reached its outcome.");
    text("submittedReply",q.selected);
  }
  function renderBranches(){
    const {s}=current(),q=s.steps[step],holder=$("branchAlternatives");holder.replaceChildren();const selected=new Set([q.selected]);
    for(let i=0;i<data.scenarios.length&&selected.size<6;i++){
      const candidate=data.scenarios[i],other=candidate.steps[step];
      if(!inLibrary(candidate)||!other||other.id!==q.id||selected.has(other.selected))continue;
      if(!candidate.steps.slice(0,step).every((x,j)=>x.id===s.steps[j].id&&x.selected===s.steps[j].selected))continue;
      selected.add(other.selected);const button=el("button",candidate.title,"branch-button");button.title=other.selected;button.onclick=()=>visit(candidate.title,step);holder.append(button);
    }
    $("branchBox").hidden=selected.size===1;
    const related=$("compareCases");related.replaceChildren();
    const groups=[
      ["PDD · adult below duration","PDD · adolescent eighteen months","PDD · age unknown"],
      ["PDD · core symptoms and impact","PDD · one chronic feature","PDD · chronic impact absent","PDD · longest gap over two months","PDD · chronic pattern with a current depressive episode"],
      ["Adjustment · screen negative","Adjustment · ongoing consequences","Adjustment · ended within six months","Adjustment · full MDE retained"],
      ["PDD review · whole-period exclusions cleared","PDD review · medication causal alternative","PDD review · competing psychotic explanation"],
      ["Adjustment review · SUPPORTED","Adjustment review · NOT_SUPPORTED","Adjustment review · DEFER","Adjustment review · changed cause invalidates determination"],
      ["Clear Bipolar II","Lifetime mania","Short activated period","MDD · current depressive episode"],
    ];
    const group=groups.find(g=>g.includes(s.title))||data.scenarios.filter(x=>inLibrary(x)&&family(x)===family(s)).slice(0,4).map(x=>x.title);
    group.filter(title=>title!==s.title).forEach(title=>{if(data.scenarios.some(x=>x.title===title&&inLibrary(x))){const button=el("button",title,"branch-button");button.onclick=()=>visit(title);related.append(button);}});
    $("relatedBox").hidden=related.children.length===0;
  }
  function renderClinical(r){
    const holder=$("clinicalSections");holder.replaceChildren();
    const boolState=value=>value===true?"met":value===false?"not_met":"unresolved";
    const mde=r.criteria?.major_depressive_episode;
    if(mde){const box=card(holder,"Assessed depressive episode",`${mde.domain_count} confirmed symptom domains; ${mde.possible_domain_count} possible. Findings concern the selected depressive period.`);
      row(box,"Full MDE evidence",mde.status);
      row(box,"Depressed mood / loss of interest",mde.core_status);
      row(box,"Same-period symptom cluster",r.features.depressive_symptoms_same_period==="YES"?"met":r.features.depressive_symptoms_same_period==="NO"?"not_met":"unresolved");
      row(box,"At least two weeks",r.features.depressive_episode_two_weeks==="YES"?"met":r.features.depressive_episode_two_weeks==="NO"?"not_met":"unresolved");
      row(box,"Distress or functional impairment",boolState(mde.distress_or_impairment));
      if(r.course_assessment?.applicable)row(box,"MDD episode history",r.course_assessment.status||r.course,r.course?human(r.course):null);
    }
    if(r.bipolar_block_open){for(const [key,label] of [["manic_episode","Assessed manic episode"],["hypomanic_episode","Assessed hypomanic episode"]]){const x=r.criteria[key];if(!x)continue;const duration=current().s.steps.find(q=>q.id==="B03")?.value;
      const box=card(holder,label,`${x.associated_count}/${x.required_associated_count} associated features required · duration reported: ${human(duration)} days · ${human(x.timing)}.`);
      row(box,"Episode evidence",x.status);row(box,"Mood plus energy/activity gate",boolState(x.core));row(box,"Observable change",boolState(x.observable_change));
      if(key==="hypomanic_episode"){row(box,"Functional change",x.functional_change==="YES"?"met":x.functional_change==="NO"?"not_met":"unresolved");row(box,"Mania-level severity absent",x.mania_severity_absent?"met":x.mania_severity_present?"not_met":"unresolved");}
      else row(box,"Mania severity",x.severity_state);
    }}
    if(current().s.endpoint_discrepancies?.length){
      const box=card(holder,"Live endpoint discrepancies","The finalized intake, clinician record and packet do not currently expose identical findings. These differences are preserved for review; the viewer does not reconcile them.");
      current().s.endpoint_discrepancies.forEach(x=>row(box,`${human(x.endpoint)} · ${human(x.field)}`,"review_required"));
      const details=el("details");details.append(el("summary","Actual clinician record / packet projections"),el("pre",JSON.stringify(current().s.endpoint_projections,null,2)));box.append(details);
    }
    const specifiers=r.specifiers?.applicable?r.specifiers.assessments:[
      r.anxious_distress&&{...r.anxious_distress,label:"Anxious distress"},
      r.mixed_features&&{...r.mixed_features,label:"Mixed features"}
    ].filter(Boolean);
    if(specifiers.length){const box=card(holder,"Specifier assessments","Criterion findings are shown separately from modifiers actually included in the diagnosis label.");specifiers.forEach(x=>row(box,x.label,x.status,`Scope: ${human(x.episode_scope)}. ${(x.missing_information||[]).join(" ")}`));}
    const chronic=r.chronic_mood,pdd=r.pdd_assessment;
    if(pdd&&chronic?.frequency_met!==false){
      const p=card(holder,"Persistent depressive disorder",`Overall evidence: ${human(pdd.status)}. Completion of the interview is separate from final clinician confirmation.`);
      pdd.criteria.forEach(x=>row(p,x.label,x.state,x.review_note));
      if(r.primary==="PDD"&&r.episode_diagnosis)row(p,"Separate episode assessment",r.episode_diagnosis.assessment_status,r.episode_diagnosis.diagnosis_label);
      if(chronic.duration?.reported_timeline)p.append(el("p",`Reported timeline: “${chronic.duration.reported_timeline}”`,"evidence-note"));
      if(chronic.associated_features?.applicable){const d=card(p,`${chronic.associated_features.confirmed_count} of six chronic features confirmed`);chronic.associated_features.domains.forEach(x=>row(d,x.label,x.state,x.evidence));}
      if(chronic.course_assessment?.applicable)row(p,"Full-MDE course",chronic.course_assessment.status,chronic.course_assessment.label);
      p.append(el("p","PDD course is recorded separately. Onset, severity, remission and additional specifiers remain deferred. Provisional PDD still requires final clinician validation.","scope-note"));
    }
    const ex=r.chronic_exclusions;
    if(ex?.applicable){const box=card(holder,"Whole chronic period · exclusion review","Existing episode and chronic evidence are retained separately. Exposure does not establish causation.");ex.findings.forEach(x=>row(box,human(x.id),x.state,x.timeline||(x.review?.rationale?`Clinician: ${x.review.rationale}`:"Whole-period determination required.")));}
    const adjustment=r.adjustment_assessment;
    if(adjustment?.evidence?.some(x=>x.question_id==="ST02")){
      const box=card(holder,"Stressor-related explanation",human(adjustment.status));
      row(box,"Symptom onset relative to stressor",adjustment.onset);
      row(box,"Continuing stressor / post-stressor course",adjustment.continuation);
      row(box,"No better explanation",adjustment.no_better_explanation);
      row(box,"Adjustment route",adjustment.route_ready?"supported":"unresolved",adjustment.route_ready?"Clinician determination saved.":"Timing, significance and competing explanations need review.");
      if(adjustment.reaction_duration)box.append(el("p",`Reaction duration: ${adjustment.reaction_duration} · Chronic reaction: ${adjustment.chronic_reaction_supported?"yes":"no"}`,"small"));
      if(adjustment.review?.stale)box.append(el("p","The earlier adjustment determination is stale because relevant evidence changed.","missing"));
    }
    const pmdd=r.pmdd_assessment;
    if(pmdd?.applicable){
      const box=card(holder,"PMDD / menstrual assessment",pmdd.label);
      row(box,"Assessment state",pmdd.status);
      row(box,"Qualifying symptom domains",String(pmdd.symptom_count));
      row(box,"Core affective domains",String(pmdd.core_symptom_count));
      pmdd.criteria.forEach(x=>row(box,x.label,x.state,x.reason));
      const domains=card(box,"Symptom evidence by domain");
      pmdd.symptom_domains.forEach(x=>row(domains,x.label,x.state,(x.evidence||[]).map(e=>e.evidence||e.quote||"").filter(Boolean).join(" / ")));
      row(box,"Retrospective pattern",pmdd.retrospective_support.state);
      const tracking=pmdd.prospective_support;
      row(box,"Prospective confirmation",tracking.state,tracking.prospectively_confirmed?`Clinician-reviewed daily ratings support ${tracking.confirmed_symptomatic_cycles} symptomatic cycles. Final clinician validation remains pending.`:"Patient reports alone do not confirm the pattern; reviewed daily records across at least two symptomatic cycles are required.");
      if(tracking.review)row(box,"Daily-rating review",tracking.review.decision,`${tracking.review.ratings_record_reference||""}. ${tracking.review.rationale||""}${tracking.review.stale?" Evidence changed; re-review required.":""}`);
      pmdd.alternative_routes.forEach(x=>row(box,human(x.pathway),x.status||"review_required",x.reason));
      const ex=r.menstrual_exclusions;
      if(ex?.applicable){const causes=card(box,"Menstrual-context exclusions");Object.entries(ex.details||{}).forEach(([source,x])=>row(causes,human(source),x.state,x.review?.rationale));}
      if(pmdd.conflicts?.length)box.append(el("p",`Conflicts requiring review: ${pmdd.conflicts.join(", ")}`,"missing"));
      box.append(el("p",pmdd.patient_message,"scope-note"));
    }
    if(r.consolidated_formulation){const box=card(holder,"Consolidated formulation",r.consolidated_formulation.summary);r.consolidated_formulation.assessments.forEach(x=>row(box,x.label,x.status));}
    const alternatives=current().clinician?.record?.differential||r.differential||[];
    if(alternatives.length){const box=card(holder,"Alternative explanations / routes");alternatives.forEach(x=>{
      row(box,x.diagnosis,x.status,x.reason);
      if(x.next_discriminators?.length){const list=el("ul");x.next_discriminators.forEach(item=>list.append(el("li",item)));box.append(list);}
    });}
  }
  const fieldLabels={decision:"Determination",finding:"Clinical finding",source:"Clinical domain",episode_scope:"Period reviewed",rationale:"Clinical rationale",onset:"Onset within three months",continuation:"Continuation / post-stressor findings",stressor_description:"Identifiable stressor",reaction_duration:"Duration of this reaction",chronic_reaction:"Chronic reaction",no_better_explanation:"No better disorder explanation",not_exacerbation:"Not merely worsening of a pre-existing disorder",grief_trauma_reviewed:"Grief and trauma explanations reviewed",clinically_significant_reaction:"Clinical significance assessed in context",current_full_episode_absent:"No current full episode clinically established",residual_symptoms_absent:"No significant residual symptoms",final_diagnosis:"Clinician's final formulation",comment:"Clinician note",checklist:"Review checklist",specifier:"Specifier",onset_phase:"Onset phase",onset_interval:"Onset interval",onset_unit:"Interval unit",timing_findings:"Explicit timing corrections"};
  function displayed(r){
    const rows={"Episode formulation":r.diagnosis_label,"PDD evidence":human(r.pdd_assessment?.status),"Adjustment evidence":human(r.adjustment_assessment?.status),"Adjustment route ready":String(!!r.adjustment_assessment?.route_ready),"PMDD evidence":human(r.pmdd_assessment?.status),"Menstrual exclusions":human(r.pmdd_assessment?.exclusions_state),"Consolidated formulation":r.consolidated_formulation?.summary};
    r.pdd_assessment?.criteria.forEach(x=>rows[x.label]=human(x.state));return rows;
  }
  function renderReview(){
    const {s,trail,r}=current();const holder=$("reviewWorkbench");holder.replaceChildren();
    $("reviewToolbar").hidden=!trail.length;
    $("reviewNext").disabled=reviewStage>=trail.length;$("reviewReset").disabled=!reviewStage;
    if(!trail.length)return;
    const action=trail[Math.min(reviewStage,trail.length-1)],submitted=action.submitted||action.review;
    const box=card(holder,reviewStage<trail.length?"Next clinician action · recorded form":"Last saved clinician action",`Read-only reproduction of ${human(action.endpoint)}. The replay button selects the verified result of this submission.`);
    Object.entries(submitted).forEach(([key,value])=>{if(["evidence_hash","context_hash"].includes(key))return;const item=el("div",null,"review-field");item.append(el("span",fieldLabels[key]||human(key),"small"));if(typeof value==="boolean"){const mark=el("input");mark.type="checkbox";mark.disabled=true;mark.checked=value;mark.setAttribute("aria-label",fieldLabels[key]||key);item.append(mark,el("strong",value?"Clinician confirmed":"No"));}else item.append(el("p",typeof value==="object"?JSON.stringify(value):human(value),"read-field"));box.append(item);});
    if(reviewStage){const saved=trail[reviewStage-1];const audit=card(holder,"Saved determination",`${saved.review.clinician_name||saved.review.clinician_id||"Clinician"} · ${human(saved.review.decision||saved.review.finding)}`);audit.append(el("p",saved.review.rationale||saved.review.comment||"Recorded by the clinician.","small"));
      const before=displayed(reviewStage>1?trail[reviewStage-2].report:s.report),after=displayed(r);const changed=Object.keys(after).filter(key=>before[key]!==after[key]);
      if(changed.length)changed.forEach(key=>row(audit,key,after[key],`Before: ${before[key]}`));else audit.append(el("p","This saved review records a clinical determination without changing the displayed episode formulation.","small"));
      const details=el("details");details.append(el("summary","Saved audit metadata"),el("pre",JSON.stringify(saved.review,null,2)));audit.append(details);
    }
  }
  function renderResult(){
    const {s,trail,r,clinician}=current(),ep=r.episode_classification,act=r.assessed_activation_episode;
    const urgent=r.primary==="Safety urgent";
    const menstrual=s.title.startsWith("PMDD"),pmdd=r.pmdd_assessment;
    const cds=clinician?.record||{};
    const title=cds.direction||r.diagnosis_label||r.primary;
    $("outcomeCard").className=urgent?"outcome panel urgent":"outcome panel";
    $("resultStatus").className=urgent?"status negative":"status open";
    text("resultStatus",urgent?"Urgent follow-up":cds.assessment_status_label||r.assessment_status_label||"Provisional assessment");
    text("result",title);
    const formulation=r.consolidated_formulation?.summary||r.diagnosis_label||r.primary;
    const detail=menstrual&&!urgent
      ?[formulation!==title&&formulation!==pmdd?.label?formulation:null,pmdd?.label===title?null:!r.consolidated_formulation?.includes_menstrual_finding?pmdd?.label:null]
      :[formulation===title?null:formulation,r.assessment_status_label||"Clinical review required"];
    text("resultDetail",[...new Set(detail.filter(Boolean))].join(" · "));
    $("resultDetail").hidden=!detail.some(Boolean);
    text("report",JSON.stringify(r,null,2));
    text("clinicianRecord",JSON.stringify(clinician?.record||{},null,2));
    text("clinicianPacket",JSON.stringify(clinician?.packet||{},null,2));
    $("facts").replaceChildren();
    fact("Intake status",urgent?"Stopped for safety":s.final_response?.complete?"Completed":"Recorded replay");
    fact("Primary engine result",cds.primary||r.primary);
    if(cds.current_state)fact("Current state",cds.current_state);
    if(!urgent&&ep&&ep.temporal_status!=="unresolved")fact("Selected episode",`${human(ep.type)} · ${human(ep.temporal_status)}`);
    if(!urgent&&act?.qualifies)fact("Assessed activation",`${act.type} · ${act.temporal_status}`);
    if(!urgent&&s.title.startsWith("PDD"))fact("PDD finding",human(r.pdd_assessment?.status));
    if(!urgent&&s.title.startsWith("Adjustment"))fact("Adjustment finding",human(r.adjustment_assessment?.status));
    if(!urgent&&r.pmdd_assessment?.applicable)fact("Prospective confirmation",human(r.pmdd_assessment.prospective_support?.state));
    const explanation=r.depressive_period_explanation;
    $("explanation").hidden=urgent||menstrual||!explanation;
    text("explanation",explanation);
    const missing=[...new Set(r.missing_information||[])];
    $("missing").replaceChildren();
    $("missing").hidden=urgent||!missing.length;
    if(!urgent&&missing.length){
      const list=values=>{const node=el("ul");values.forEach(value=>node.append(el("li",value)));return node;};
      $("missing").append(el("h3","What needs review"),list(missing.slice(0,4)));
      if(missing.length>4){
        const details=el("details");
        details.append(el("summary",`Show ${missing.length-4} more findings`),list(missing.slice(4)));
        $("missing").append(details);
      }
    }
    $("reviewState").replaceChildren();
    option($("reviewState"),"At interview completion",0);
    trail.forEach((action,i)=>option($("reviewState"),`${i+1}. ${human(action.review.decision||action.review.finding)} · ${human(action.submitted?.source||action.endpoint)}`,i+1));
    $("reviewState").value=String(reviewStage);
    renderClinical(r);
    renderReview();
  }
  function render(){
    const {s}=current(),q=s.steps[step];
    text("caseTitle",s.title);text("caseFamily",family(s));text("story",s.story);
    for(const button of $("scenarioList").children)button.setAttribute("aria-pressed",String(Number(button.dataset.index)===scenario));
    $("walkthrough").hidden=showResults;$("resultPanel").hidden=!showResults;$("viewResults").hidden=showResults;
    if(showResults){
      renderResult();
    }else{
      $("steps").replaceChildren();
      s.steps.forEach((item,i)=>{
        const button=el("button",null,"step");
        button.setAttribute("aria-current",i===step?"step":"false");
        button.append(el("span",String(i+1),"step-number"),el("span",item.category,"step-category"),el("code",item.id));
        button.onclick=()=>{step=i;render();};
        $("steps").append(button);
      });
      revealWithin($("steps"),$("steps").children[step]);
      text("stepMeta",`${q.category} · ${q.id}`);
      text("question",q.text);text("prompt",q.prompt||q.text);
      text("counter",`Question ${step+1} of ${s.steps.length}`);text("processing",q.processing);
      text("stored",`${q.id} = ${JSON.stringify(q.stored?.value??q.value)}`);
      text("feature",q.feature);text("scope",q.scope?`Assessed scope: ${human(q.scope)}`:"");
      $("questionProgress").max=s.steps.length;$("questionProgress").value=step+1;
      $("prev").disabled=step===0;
      text("next",step===s.steps.length-1?"View clinician results →":"Next question →");
      renderAnswer(q);renderBranches();
    }
    shareState();
  }
  function setResults(value){
    showResults=value;
    render();
    const focus=$(value?"result":"viewResults");
    focus.focus?.({preventScroll:true});
    focus.scrollIntoView?.({block:"start"});
  }
  function download(filename,payload){
    const blob=new Blob([JSON.stringify(payload,null,2)],{type:"application/json"});
    const url=URL.createObjectURL(blob),link=el("a");
    link.href=url;link.download=filename;link.click();URL.revokeObjectURL(url);
  }
  function renderBank(){
    const category=$("category").value,q=$("search").value.toLowerCase();const rows=data.catalog.filter(x=>(!category||x.category===category)&&`${x.id} ${x.text} ${x.feature}`.toLowerCase().includes(q));text("bankCount",`${rows.length} registered questions. Contextual forms are shown from verified scenarios.`);$("catalog").replaceChildren();
    rows.forEach(x=>{const node=el("details",null,"catalog-item");node.append(el("summary",`${x.id} · ${x.category} · ${x.text}`),el("p",x.processing));if(x.coverage_note)node.append(el("p",x.coverage_note,"scope-note"));const variants=new Map();data.scenarios.forEach(s=>s.steps.filter(q=>q.id===x.id&&q.answer_form).forEach(q=>{const key=q.answer_form.fields.map(f=>f.label).join("|");if(!variants.has(key))variants.set(key,{s,q});}));
      if(variants.size){variants.forEach(({s,q})=>{node.append(el("p",`Dynamic control: ${q.answer_form.fields.map(f=>f.label).join(" / ")}`,"small"));const button=el("button",`Inspect in ${s.title}`,"branch-button");button.onclick=()=>visit(s.title,s.steps.findIndex(item=>item.id===x.id));node.append(button);});}
      else node.append(el("p",`Options: ${x.options.map(([label])=>label).join(" / ")||"Typed response"}`,"small"));$("catalog").append(node);
    });
  }
  function tab(name){for(const n of ["walk","bank","qa"]){$(n).hidden=n!==name;$(n+"Tab").setAttribute("aria-pressed",String(n===name));}if(name==="bank")renderBank();}
  function initialize(){
    option($("library"),`Scenario collection (${clientTitles.size})`,"client");option($("library"),`All verified cases (${data.scenarios.length})`,"qa");$("library").value="client";libraryChanged(false);option($("category"),"All categories","");[...new Set(data.catalog.map(x=>x.category))].forEach(x=>option($("category"),x,x));
    const c=data.coverage; text("version",data.version);text("scenarioMetric",c.scenarios);text("questionMetric",`${c.demonstrated}/${c.registered}`);text("answerMetric",(c.answers||0).toLocaleString());text("actionMetric",c.clinician_actions||0);text("verificationBadge",c.http_verified?"Verified API replays":"Verification pending");
    text("coverageSummary",`${c.scenarios} fictional scenarios · ${c.demonstrated}/${c.registered} registered questions reached · ${c.resumed_sessions||0} save/resume checks`);
    text("coverageDetails",`${c.answers||0} responses and ${c.clinician_actions||0} clinician actions replayed through actual interview/review handlers. Unvisited registry IDs: ${c.unvisited?.length?c.unvisited.join(", "):"none"}. ${c.fallback_only?.length?"These compatibility screens are replaced by the shared exposure controls in fresh intakes.":""}`+(c.unittest_total?` Regression: ${c.unittest_total} tests; ${c.known_expected_failures||0} expected failures.`:""));if(c.categorical_controls){const controls=c.categorical_controls;$("coverageDetails").append(el("p",`${controls.exercised}/${controls.options} observed categorical choices exercised across ${controls.controls} controls. Cases vary one control at a time; combinations, dates and free text are not exhaustive.`,"small"));if(controls.unexercised.length){const details=el("details");details.append(el("summary","Remaining categorical choices"),el("pre",JSON.stringify(controls.unexercised,null,2)));$("coverageDetails").append(details);}}text("generatedAt",data.generated_at?`Generated ${new Date(data.generated_at).toLocaleString()}`:"");
    (data.issues||[]).forEach(issue=>{const node=el("div",null,"finding");node.append(status(issue.status),el("h3",issue.title),el("p",issue.observed),el("p",issue.impact));if(data.scenarios.some(s=>s.title===issue.scenario)){const button=el("button","Inspect reproducing scenario ↗");button.onclick=()=>visit(issue.scenario);node.append(button);}$("issues").append(node);});
    $("library").onchange=()=>libraryChanged();
    $("family").onchange=()=>scenarioOptions();
    $("scenarioSearch").oninput=()=>scenarioOptions();
    $("prev").onclick=()=>{if(step>0){step--;render();}};
    $("next").onclick=()=>{if(step===current().s.steps.length-1)setResults(true);else{step++;render();}};
    $("viewResults").onclick=()=>setResults(true);
    $("backToWalk").onclick=()=>setResults(false);
    $("reviewState").onchange=e=>{reviewStage=Number(e.target.value);render();};
    $("reviewNext").onclick=()=>{if(reviewStage<current().trail.length){reviewStage++;render();}};
    $("reviewReset").onclick=()=>{reviewStage=0;render();};
    $("category").onchange=renderBank;
    $("search").oninput=renderBank;
    for(const name of ["walk","bank","qa"])$(name+"Tab").onclick=()=>tab(name);
    $("downloadEvidence").onclick=()=>{const {s,r,clinician}=current();download("mood-demo-evidence.json",{synthetic:true,scenario:s.title,route:data.version,assessment_date:data.assessment_date,review_stage:reviewStage,report:r,clinician_view:clinician});};
    $("downloadReplay").onclick=()=>{
      const {s}=current();
      download("mood-intake-walkthrough.json",{
        synthetic:true,scenario:s.title,route:data.version,assessment_date:data.assessment_date,
        start:{force_new:true,age:s.intake?.age??null},
        steps:s.steps.map((q,index)=>({step:index+1,question_id:q.id,prompt:q.prompt,input_mode:q.input_mode,reply:q.selected,selections:q.selections,
          options:q.options,answer_form:q.answer_form,next_question_id:q.next_question_id})),
      });
    };
    const hash=new URLSearchParams(location.hash.slice(1)),title=hash.get("case")||data.default_scenario;const index=data.scenarios.findIndex(s=>s.title===title);scenarioOptions(false);openCase(index<0?0:index,Number(hash.get("step")||1)-1,Number(hash.get("review")||0),hash.get("view")==="results");
    if(showResults)$("result").scrollIntoView?.({block:"start"});
  }
  initialize();
  window.moodDemo={data,openCase,visit,tab,renderBank,getState:()=>({scenario,step,reviewStage,showResults})};
})();
