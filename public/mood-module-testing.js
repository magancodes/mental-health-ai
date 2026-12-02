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
  const $=id=>document.getElementById(id);
  let scenario=0,step=0;
  const human=value=>String(value ?? "Not assessed").replaceAll("_"," ");
  const text=(id,value)=>{$(id).textContent=value ?? "";};
  function el(tag,content,cls){const node=document.createElement(tag);if(content!=null)node.textContent=content;if(cls)node.className=cls;return node;}
  function option(parent,label,value){const node=el("option",label);node.value=String(value);parent.append(node);}
  const pathways=[['MDD','MDD'],['PDD','PDD'],['PMDD','PMDD / menstrual patterns'],['BP1','Bipolar I (BP1)'],['BP2','Bipolar II (BP2)'],['Adjustment','Stressor-related / adjustment'],['Safety','Safety']];
  function family(s){return (s.pathways||[]).map(key=>pathways.find(([value])=>value===key)?.[1]||key).join(' / ');}
  function inPathway(s){return !$("family").value||(s.pathways||[]).includes($("family").value);}
  function updateSpecifiers(){const previous=$("specifierFilter").value;$("specifierFilter").replaceChildren();
    const available=specifierNames.filter(name=>data.scenarios.some(s=>inPathway(s)&&(s.tags||[]).includes(name)));
    option($("specifierFilter"),available.length?"All specifiers":"No specifier examples","");available.forEach(name=>option($("specifierFilter"),name,name));
    $("specifierFilter").disabled=!available.length;if(available.includes(previous))$("specifierFilter").value=previous;}
  function current(){const s=data.scenarios[scenario];return {s,r:s.clinician_snapshot};}
  function status(value){const node=el("span",human(value),"status");if(["met","supported","clinician_supported","cleared","present"].includes(value))node.classList.add("positive");else if(["not_met","not_supported","absent"].includes(value))node.classList.add("negative");else node.classList.add("open");return node;}
  function row(parent,label,value,note){const node=el("div",null,"criterion");const top=el("div",null,"criterion-head");top.append(el("strong",label),status(value));node.append(top);if(note)node.append(el("p",note,"small"));parent.append(node);}
  function card(parent,title,description){const node=el("details",null,"clinical-card");node.append(el("summary",title));
    const focused=(current().s.tags||[]).some(tag=>title.toLowerCase().includes(tag.toLowerCase()));
    if(focused||/specifier|Clinical review alert/i.test(title))node.setAttribute("open","");
    if(description)node.append(el("p",description,"small"));parent.append(node);return node;}
  const specifierNames=["Anxious distress","Mixed features","Psychotic features","Rapid cycling","Melancholic features","Atypical features","Catatonia","Seasonal pattern","Peripartum onset","Remission"];
  function focusIndex(s){const patterns={"Anxious distress":/^A0/,"Mixed features":/^MX/,"Psychotic features":/^(P0|B22)/,"Rapid cycling":/^(RC01|E06)/,"Melancholic features":/^MEL/,"Atypical features":/^(AT|MEL01)/,"Catatonia":/^CAT/,"Seasonal pattern":/^SEA/,"Peripartum onset":/^PP/,"Remission":/^REM/};
    const pattern=patterns[(s.tags||[]).find(tag=>patterns[tag])];return pattern?s.steps.findIndex(q=>pattern.test(q.id)):s.steps.findIndex(q=>q.id==="D01"||q.id==="B26");}
  function findings(r){return [r.anxious_distress&&{id:"anxious_distress",label:"Anxious distress",...r.anxious_distress},r.mixed_features&&{id:"mixed_features",label:"Mixed features",...r.mixed_features},r.psychotic_features&&{id:"psychotic_features",label:"Psychotic features",...r.psychotic_features},...Object.values(r.additional_specifiers||{}),...Object.values(r.context_specifiers||{}),...(r.remission_assessments||[])].filter(x=>x&&x.status!=="not_applicable"&&x.target_disorder!=="PDD");}
  function renderFinding(parent,x){
    const title=x.label||human(x.id),box=card(parent,title,`Applies to ${x.target_disorder||current().r.primary} · ${human(x.episode_scope||"assessed period")}`);
    row(box,"Assessment state",x.status);if(x.qualified_count!=null)row(box,"Clinically qualified episodes",String(x.qualified_count));
    if(x.clinical_sign_count!=null)row(box,"Clinical signs established",String(x.clinical_sign_count));
    if(x.confirmed_count!=null)row(box,"Qualifying symptoms",String(x.confirmed_count));
    if(x.mood_congruence?.finding)row(box,"Mood congruence",x.mood_congruence.finding);
    if(x.remission)row(box,"Remission",x.remission);
    if(x.clinical_scope_note)box.append(el("p",x.clinical_scope_note,"scope-note"));
    if(x.reason)box.append(el("p",x.reason,"small"));
    if(x.review_fields?.length){const pending=el("details");pending.append(el("summary","Assessment fields awaiting completion"));x.review_fields.forEach(field=>pending.append(el("p",field.label,"small")));box.append(pending);}
    const missing=x.missing_information||[];if(missing.length){const d=el("details");d.append(el("summary",`${missing.length} assessment tasks`));missing.forEach(t=>d.append(el("p",t,"small")));box.append(d);}
  }
  function renderValue(parent,label,value){const item=el("div",null,"review-value");item.append(el("strong",label));
    if(value&&typeof value==="object"){Object.entries(value).forEach(([key,v])=>renderValue(item,Array.isArray(value)?`Episode ${Number(key)+1}`:human(key),v));}
    else item.append(el("p",value===true?"Established":value===false?"Absent":human(value),"small"));parent.append(item);}

  function fact(label,value){const node=el("div",null,"fact");node.append(el("span",label,"small"),el("strong",value||"Not established"));$("facts").append(node);}
  function shareState(){const s=current().s;history.replaceState(null,"",`#case=${encodeURIComponent(s.title)}&step=${step+1}`);}
  function openCase(index,at=0){if(index<0||index>=data.scenarios.length)return;if(scenario!==index){$("stepSearch").value="";showView("overview");}scenario=index;step=Math.max(0,Math.min(Number.isFinite(at)?at:0,data.scenarios[index].steps.length-1));$("caseContent").hidden=false;$("scenario").value=String(index);render();}
  function visit(title,at=0){$("family").value="";updateSpecifiers();$("specifierFilter").value="";$("scenarioSearch").value="";scenarioOptions(false);openCase(data.scenarios.findIndex(s=>s.title===title),at);tab("walk");}
  function scenarioOptions(select=true){
    const f=$("family").value,q=$("scenarioSearch").value.toLowerCase(),specifier=$("specifierFilter").value;$("scenario").replaceChildren();$("scenarioList").replaceChildren();
    const matches=[];
    data.scenarios.forEach((s,i)=>{if(inPathway(s)&&(!specifier||(s.tags||[]).includes(specifier))&&(!q||`${s.title} ${s.story} ${(s.tags||[]).join(" ")} ${s.steps.map(x=>x.id).join(" ")}`.toLowerCase().includes(q))){
      matches.push(i);option($("scenario"),s.title,i);
      const button=el("button",null,"case");button.append(el("span",`${String(i+1).padStart(2,"0")} / ${family(s)}`,"case-number"),el("strong",s.title));button.dataset.index=i;button.setAttribute("type","button");
      button.append(el("span",`${s.steps.length} recorded responses · first review`,"case-meta"));button.onclick=()=>openCase(i);$("scenarioList").append(button);
    }});
    text("caseCount",`${matches.length} of ${data.scenarios.length} scenarios`);
    text("coverageSummary",`${data.scenarios.length} focused histories · ${data.coverage.resumed_sessions} save/resume checks`);
    if(!matches.length){$("scenarioList").append(el("p","No matching scenarios. Try a different search.","empty"));$("caseContent").hidden=true;}
    else if(select)openCase(matches.includes(scenario)?scenario:matches[0]);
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
  function renderClinical(r){
    const holder=$("clinicalSections");holder.replaceChildren();
    const boolState=value=>value===true?"met":value===false?"not_met":"unresolved";
    const mde=r.criteria?.major_depressive_episode;
    if(mde){const box=card(holder,"Assessed depressive episode",`${mde.domain_count} confirmed symptom domains; ${mde.possible_domain_count} possible. Findings concern the selected depressive period.`);
      row(box,"Full MDE evidence",mde.status);
      row(box,"Depressed mood / loss of interest",mde.core_status);
      row(box,"Same-period symptom cluster",boolState(mde.same_period));
      row(box,"At least two weeks",boolState(mde.duration_two_weeks));
      row(box,"Distress or functional impairment",boolState(mde.distress_or_impairment));
      if(r.course_assessment?.applicable)row(box,"MDD episode history",r.course_assessment.status||r.course,r.course?human(r.course):null);
    }
    if(r.activation?.shown){for(const [key,label] of [["manic_episode","Assessed manic episode"],["hypomanic_episode","Assessed hypomanic episode"]]){const x=r.criteria[key];if(!x)continue;const duration=current().s.steps.find(q=>q.id==="B03")?.value;
      const box=card(holder,label,`${x.associated_count}/${x.required_associated_count} associated features required · duration reported: ${human(duration)} days · ${human(x.timing)}.`);
      row(box,"Episode evidence",x.status);row(box,"Mood plus energy/activity gate",boolState(x.core));row(box,"Observable change",boolState(x.observable_change));
      if(key==="hypomanic_episode"){row(box,"Functional change",x.functional_change==="YES"?"met":x.functional_change==="NO"?"not_met":"unresolved");row(box,"Mania-level severity absent",x.mania_severity_absent?"met":x.mania_severity_present?"not_met":"unresolved");}
      else row(box,"Mania severity",x.severity_state);
    }}
    if(r.mde?.domains?.length){const box=card(holder,"Depressive symptom domains","Recorded in the clinician intake.");r.mde.domains.forEach(x=>row(box,x.label,x.status||x.state,(x.quotes||[]).join(" / ")));}
    if(r.psychosis_timing?.presence!=="absent"){const x=r.psychosis_timing;const box=card(holder,"Psychosis timing and review",x.competing_explanation_status);row(box,"During depression",x.during_depression_state);row(box,"During activation",x.during_activation_state);row(box,"Outside mood episodes",x.outside_mood_state);(x.missing_information||[]).forEach(text=>box.append(el("p",text,"small")));}
    for(const [scope,x] of Object.entries(r.episode_exclusions||{})){if(!x?.details)continue;const box=card(holder,`Causal exclusions · ${human(scope)}`,x.status);Object.entries(x.details).forEach(([source,finding])=>row(box,human(source),finding.state,finding.reason));}
    const specifiers=findings(r);if(specifiers.length){const box=card(holder,"Specifier assessments","Screening support, unresolved evidence and clinician establishment are shown separately.");specifiers.forEach(x=>renderFinding(box,x));}
    for(const flag of r.clinical_review_flags||[]){const alert=card(holder,"Clinical review alert",flag.message);alert.append(el("p",`${flag.question_id}: ${flag.evidence||"Recorded current concern"}`,"missing"));}
    const chronic=r.chronic_mood,pdd=r.pdd_assessment;
    if(pdd&&chronic?.frequency_met!==false){
      const p=card(holder,"Persistent depressive disorder",`Overall evidence: ${human(pdd.status)}. Completion of the interview is separate from final clinician confirmation.`);
      pdd.criteria.forEach(x=>row(p,x.label,x.state,x.review_note));
      if(chronic.duration?.reported_timeline)p.append(el("p",`Reported timeline: “${chronic.duration.reported_timeline}”`,"evidence-note"));
      if(chronic.associated_features?.applicable){const d=card(p,`${chronic.associated_features.confirmed_count} of six chronic features confirmed`);chronic.associated_features.domains.forEach(x=>row(d,x.label,x.state,x.evidence));}
      if(chronic.course_assessment?.applicable)row(p,"Full-MDE course",chronic.course_assessment.status,chronic.course_assessment.label);
      for(const x of r.disorder_specifiers?.PDD?.assessments||[])renderFinding(p,x);
      p.append(el("p","PDD diagnostic validation remains separate. Associated-episode findings keep their recorded scope; optional assessments do not confirm a primary PDD diagnosis.","scope-note"));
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
      row(box,"Prospective confirmation",pmdd.prospective_support.state,"Daily-rating confirmation remains deferred. Retrospective answers never become confirmed cycles.");
      pmdd.alternative_routes.forEach(x=>row(box,human(x.pathway),x.status||"review_required",x.reason));
      const ex=r.menstrual_exclusions;
      if(ex?.applicable){const causes=card(box,"Menstrual-context exclusions");Object.entries(ex.details||{}).forEach(([source,x])=>row(causes,human(source),x.state,x.review?.rationale));}
      if(pmdd.conflicts?.length)box.append(el("p",`Conflicts requiring review: ${pmdd.conflicts.join(", ")}`,"missing"));
    }
    if(r.consolidated_formulation){const box=card(holder,"Consolidated formulation",r.consolidated_formulation.summary);r.consolidated_formulation.assessments.forEach(x=>row(box,x.label,x.status));}
    const alternatives=(r.differential||[]).filter(x=>x.status!=="less_likely");
    if(alternatives.length){const box=card(holder,"Alternative explanations / routes");alternatives.forEach(x=>row(box,x.diagnosis,x.status,x.reason));}
  }
  function renderReviewCue(s,r){
    const concerns=r.clinical_review_flags||[];
    const tasks=[...new Set([...(r.unresolved||[]),...(r.missing_information||[])])];
    const scoped=(s.tags||[]).includes("PDD")?(r.disorder_specifiers?.PDD?.assessments||[]):findings(r);
    const focus=(s.tags||[]).filter(tag=>specifierNames.includes(tag)).map(tag=>{
      const id=tag.toLowerCase().replaceAll(" ","_");return scoped.find(x=>x.id===id);
    }).filter(Boolean);
    let title,detail,tone="neutral";
    if(r.primary?.startsWith("Safety")){
      title="Safety alert in this intake";detail=s.clinician_safety?.headline||r.safety?.headline||r.direction;tone="alert";
    }else if(concerns.length){
      title="Clinical concern flagged";detail=concerns[0].message;tone="attention";
    }else if(focus.length){
      title="Relevant specifier findings";detail=focus.map(x=>`${specifierNames.find(name=>name.toLowerCase().replaceAll(" ","_")===x.id)||human(x.id)}: ${human(x.status)}`).join(" · ");tone=focus.some(x=>/review|unresolved|insufficient|not_identified/.test(x.status))?"attention":"neutral";
    }else if(tasks.length){
      title=`${tasks.length} outstanding ${tasks.length===1?"item":"items"} to inspect`;detail=tasks[0];tone="attention";
    }else{
      title="Engine assessment available";detail=r.assessment_status_label||r.current_state||r.direction;
    }
    text("reviewCueTitle",title);text("reviewCueDetail",detail);$("reviewCue").className="review-cue "+tone;
  }
  function renderResult(){
    const {s,r}=current(),ep=r.episode_classification,act=r.assessed_activation_episode,mde=r.criteria?.major_depressive_episode;
    text("result",r.direction||r.diagnosis_label||r.primary);text("resultDetail",r.assessment_status_label||r.disclaimer||"Clinician verification required");
    text("currentState",r.current_state);text("clinicalConfidence",r.confidence||"Not supplied");
    const safety=s.clinician_safety||r.safety||{};text("safetyHeadline",safety.headline||r.safety?.headline||"Safety findings available in the intake");text("safetyBody",safety.body||"");
    $("safetyPanel").className="clinical-safety "+(r.primary?.startsWith("Safety")?"urgent":"");
    text("report",JSON.stringify(r,null,2));$("facts").replaceChildren();const snap=r.snapshot||{};for(const [label,value] of [["Mood",snap.mood],["Duration",snap.duration],["Domains",snap.domains_present==null?null:`${snap.domains_present} / ${snap.domains_total||9}`],["Function",snap.function],["Bipolar gate",snap.bipolar_gate],["Safety",snap.safety]])fact(label,value);
    text("completion",`${r.answered_count??"—"} of ${r.required_count??"—"} route items answered${r.completeness_pct==null?"":` · ${r.completeness_pct}% covered`}`);
    const explanation=r.depressive_period_explanation;$("explanation").hidden=!explanation;text("explanation",explanation);
    $("specifierTags").replaceChildren();const labels=findings(r).filter(x=>x.status==="supported").map(x=>x.label||human(x.id));[...new Set(labels)].forEach(label=>$("specifierTags").append(el("span",label,"pill")));
    const missing=[...new Set([...(r.unresolved||[]),...(r.missing_information||[])])];$("missing").replaceChildren();$("missing").hidden=!missing.length;if(missing.length){$("missing").append(el("summary",`Unresolved evidence / clinical tasks (${missing.length})`));const list=el("ul");missing.forEach(value=>list.append(el("li",value)));$("missing").append(list);}
    renderClinical(r);renderReviewCue(s,r);shareState();
  }

  function render(){
    const {s,r}=current(),q=s.steps[step];text("caseTitle",s.title);text("casePosition",`Case ${String(scenario+1).padStart(2,"0")} / ${data.scenarios.length} · ${family(s)}`);
    text("primaryIdentity",r.primary_diagnosis_label||r.primary);text("reviewHint","First clinician review · No clinical determinations or sign-off recorded.");
    $("focusTags").replaceChildren();(s.tags||[]).forEach(tag=>$("focusTags").append(el("span",tag,"pill")));$("questionProgress").style.width=`${(step+1)/s.steps.length*100}%`;text("story",s.story);text("scenarioStatus",s.verified_via?"HTTP verified":"Verification pending");
    for(const button of $("scenarioList").children)button.setAttribute("aria-pressed",String(Number(button.dataset.index)===scenario));
    $("steps").replaceChildren();s.steps.forEach((item,i)=>{const query=$("stepSearch").value.toLowerCase();if(query&&!`${item.id} ${item.category} ${item.text}`.toLowerCase().includes(query))return;const button=el("button",`${i+1}. ${item.id}`,"step"+(i===focusIndex(s)?" step-feature":""));button.setAttribute("aria-pressed",String(i===step));button.append(el("small",item.category));button.onclick=()=>{step=i;render();};$("steps").append(button);});
    text("stepMeta",`${q.category} · ${q.id}`);text("question",q.text);text("prompt",q.prompt||q.text);text("counter",`${step+1} / ${s.steps.length}`);text("processing",q.processing);text("stored",`${q.id} = ${JSON.stringify(q.stored?.value??q.value)}`);text("feature",q.feature);text("scope",q.scope?`Assessed scope: ${human(q.scope)}`:"");
    $("prev").disabled=step===0;$("next").disabled=step===s.steps.length-1;
    renderAnswer(q);renderResult();
  }

  function renderBank(){
    const category=$("category").value,q=$("search").value.toLowerCase();const rows=data.catalog.filter(x=>(!category||x.category===category)&&`${x.id} ${x.text} ${x.feature}`.toLowerCase().includes(q));text("bankCount",`${rows.length} registered questions. Contextual forms are shown from verified scenarios.`);$("catalog").replaceChildren();
    rows.forEach(x=>{const node=el("details",null,"catalog-item");node.append(el("summary",`${x.id} · ${x.category} · ${x.text}`),el("p",x.processing));if(x.coverage_note)node.append(el("p",x.coverage_note,"scope-note"));const variants=new Map();data.scenarios.forEach(s=>s.steps.filter(q=>q.id===x.id&&q.answer_form).forEach(q=>{const key=q.answer_form.fields.map(f=>f.label).join("|");if(!variants.has(key))variants.set(key,{s,q});}));
      if(variants.size){variants.forEach(({s,q})=>{node.append(el("p",`Dynamic control: ${q.answer_form.fields.map(f=>f.label).join(" / ")}`,"small"));const button=el("button",`Inspect in ${s.title}`,"branch-button");button.onclick=()=>visit(s.title,s.steps.findIndex(item=>item.id===x.id));node.append(button);});}
      else node.append(el("p",`Options: ${x.options.map(([label])=>label).join(" / ")||"Typed response"}`,"small"));$("catalog").append(node);
    });
  }
  function showView(name){$("overviewPane").hidden=name!=="overview";$("responsesPane").hidden=name!=="responses";for(const view of ["overview","responses"])$(view+"Tab").setAttribute("aria-pressed",String(view===name));}
  function tab(name){for(const n of ["walk","bank","qa"]){$(n).hidden=n!==name;$(n+"Tab").setAttribute("aria-pressed",String(n===name));}if(name==="bank")renderBank();}
  function initialize(){
    option($("family"),"All pathways","");pathways.forEach(([key,label])=>{if(data.scenarios.some(s=>s.pathways.includes(key)))option($("family"),label,key);});updateSpecifiers();
    option($("category"),"All categories","");[...new Set(data.catalog.map(x=>x.category))].forEach(x=>option($("category"),x,x));
    const c=data.coverage; text("version",data.version);text("answerMetric",`${(c.answers||0).toLocaleString()} patient responses recorded`);text("verificationBadge",c.http_verified?"Verified production-handler replays":"Verification pending");
    text("coverageSummary",`${c.scenarios} fictional scenarios · ${c.demonstrated}/${c.registered} registered questions reached · ${c.resumed_sessions||0} save/resume checks`);
    text("coverageDetails",`${c.answers||0} recorded responses captured before any clinician determination. Displayed findings are the non-AI clinician-record response. Unvisited registry IDs: ${c.unvisited?.length?c.unvisited.join(", "):"none"}. ${c.fallback_only?.length?"Some unvisited IDs are compatibility screens replaced by shared controls. Other unvisited branches are outside this curated selection.":""}`+(c.unittest_total?` Regression: ${c.unittest_total} tests; ${c.known_expected_failures||0} expected failures.`:""));if(c.categorical_controls){const controls=c.categorical_controls;$("coverageDetails").append(el("p",`${controls.exercised}/${controls.options} observed categorical choices exercised across ${controls.controls} controls. The curated library covers selected states; combinations, dates and free text are not exhaustive.`,"small"));if(controls.unexercised.length){const details=el("details");details.append(el("summary","Remaining categorical choices"),el("pre",JSON.stringify(controls.unexercised,null,2)));$("coverageDetails").append(details);}}text("generatedAt",data.generated_at?`Generated ${new Date(data.generated_at).toLocaleString()}`:"");
    specifierNames.forEach(name=>{const count=data.scenarios.filter(s=>(s.tags||[]).includes(name)).length;const button=el("button",`${name} · ${count}`);button.onclick=()=>{$("family").value="";updateSpecifiers();$("scenarioSearch").value="";$("specifierFilter").value=name;scenarioOptions();tab("walk");};$("featureCoverage").append(button);});
    $("clearFilters").onclick=()=>{$("family").value="";updateSpecifiers();$("specifierFilter").value="";$("scenarioSearch").value="";scenarioOptions();};
    $("specifierFilter").onchange=()=>scenarioOptions();$("stepSearch").oninput=()=>render();
    $("jumpStart").onclick=()=>{openCase(scenario);showView("responses");};$("jumpFeature").onclick=()=>{const index=focusIndex(current().s);$("stepSearch").value="";openCase(scenario,Math.max(0,index));showView("responses");};
    $("jumpOutcome").onclick=()=>showView("overview");
    $("overviewTab").onclick=()=>showView("overview");$("responsesTab").onclick=()=>showView("responses");
    (data.issues||[]).forEach(issue=>{const node=el("div",null,"finding");node.append(status(issue.status),el("h3",issue.title),el("p",issue.observed),el("p",issue.impact));if(data.scenarios.some(s=>s.title===issue.scenario)){const button=el("button","Inspect reproducing scenario ↗");button.onclick=()=>visit(issue.scenario);node.append(button);}$("issues").append(node);});
    $("family").onchange=()=>{updateSpecifiers();scenarioOptions();};$("scenarioSearch").oninput=()=>scenarioOptions();$("scenario").onchange=e=>openCase(Number(e.target.value));$("prev").onclick=()=>{step--;render();};$("next").onclick=()=>{step++;render();};
    $("category").onchange=renderBank;$("search").oninput=renderBank;for(const n of ["walk","bank","qa"])$(n+"Tab").onclick=()=>tab(n);
    $("downloadEvidence").onclick=()=>{const {s,r}=current();const blob=new Blob([JSON.stringify({synthetic:true,scenario:s.title,first_review_only:true,clinician_snapshot:r},null,2)],{type:"application/json"});const url=URL.createObjectURL(blob);const a=el("a");a.href=url;a.download="mood-demo-evidence.json";a.click();URL.revokeObjectURL(url);};
    const hash=new URLSearchParams(location.hash.slice(1)),title=hash.get("case")||data.default_scenario;const index=data.scenarios.findIndex(s=>s.title===title);scenarioOptions(false);openCase(index<0?0:index,Number(hash.get("step")||1)-1);showView("overview");
  }
  initialize();
  window.moodDemo={data,openCase,visit,tab,renderBank,getState:()=>({scenario,step,view:$("overviewPane").hidden?"responses":"overview"})};
})();
