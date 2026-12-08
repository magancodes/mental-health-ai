/** DOM contract test for the static replay viewer; no browser or model services. */
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";
import { serializePeriodAnswer } from "./periodAnswers.mjs";

class Element {
  constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.attrs={};this.dataset={};this.hidden=false;this._text="";this._value="";this.className="";this.classList={add:(name)=>{this.className+=" "+name;}};}
  set textContent(value){this._text=String(value);this.children=[];}
  get textContent(){return this._text+this.children.map(x=>x.textContent||"").join("");}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=nodes;this._text="";this._value="";}
  setAttribute(key,value){this.attrs[key]=String(value);}
  getAttribute(key){return this.attrs[key];}
  get options(){return this.children.filter(x=>x.tagName==="OPTION");}
  set value(value){this._value=String(value);}
  get value(){return this._value||(this.tagName==="SELECT"?this.options[0]?.value||"":"");}
  click(){this.onclick?.();}
}
const html=fs.readFileSync("public/mood-module-testing.html","utf8");
const template=fs.readFileSync("docs/qa/mood-module-testing.template.html","utf8");
const ids=new Map();
for(const [,tag,id] of template.matchAll(/<([\w-]+)\b[^>]*\bid="([^"]+)"/g)){assert(!ids.has(id),`Duplicate ${id}`);ids.set(id,new Element(tag));}
ids.get("data").textContent=html.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/)[1];
const document={getElementById:id=>{assert(ids.has(id),`Missing DOM node ${id}`);return ids.get(id);},createElement:tag=>new Element(tag)};
const sandbox={document,window:{},location:{hash:""},history:{replaceState(){}},URLSearchParams,URL:{createObjectURL(){return "blob:test";},revokeObjectURL(){}},Blob,console};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync("public/mood-module-testing.js","utf8"),sandbox);
const demo=sandbox.window.moodDemo;
assert(demo.data.coverage.http_verified);
assert.equal(demo.data.coverage.demonstrated+demo.data.coverage.unvisited.length,demo.data.coverage.registered);
assert.deepEqual([...demo.data.coverage.fallback_only].sort(),["MED01_PM","MEDC01_PM","SUB01_PM"].sort());
assert(ids.get("caseTitle").textContent.includes("PMDD"));
assert.equal(ids.get("resultPanel").hidden,true);
assert(!ids.has("patientTab")&&!ids.has("patientResult"));
assert(!ids.get("library").textContent.toLowerCase().includes("client presentation"));
assert.equal(ids.get("library").value,"client");
assert.equal(ids.get("scenarioList").children.length,demo.data.client_scenarios.length);
assert(demo.data.client_scenarios.length>=50 && demo.data.client_scenarios.length<=100);
const clientCases=demo.data.scenarios.filter(s=>demo.data.client_scenarios.includes(s.title));
const clientPaths=new Set(clientCases.map(s=>JSON.stringify([s.steps.map(q=>[q.id,q.selected]),s.actions])));
assert.equal(clientPaths.size,clientCases.length);
assert(demo.data.coverage.baseline_cases_matched>=50);
assert(demo.data.coverage.intentional_pdd_changes.includes("PDD · chronic pattern with a current depressive episode"));
assert.equal(ids.get("scenarioMetric").textContent,String(demo.data.client_scenarios.length));
let steps=0,stages=0,forms=0;
for(let i=0;i<demo.data.scenarios.length;i++){
  const s=demo.data.scenarios[i];
  assert(s.final_response.complete);
  assert.equal(s.final_response.coverage_pct,100);
  assert.equal(s.final_response.diagnosis,s.report.primary);
  demo.openCase(i,0,0,true);
  assert.equal(ids.get('result').textContent,s.clinician_view.record.direction);
  assert.equal(ids.get('clinicianRecord').textContent,JSON.stringify(s.clinician_view.record,null,2));
  assert.equal(s.clinician_view.packet.provisional_diagnosis.primary,s.report.primary);
  for(let j=0;j<s.steps.length;j++){
    demo.openCase(i,j);steps++;
    const q=s.steps[j];
    assert.equal(ids.get("question").textContent,q.text);
    assert.equal(q.next_question_id,s.steps[j+1]?.id??null);
    assert(!/^(?:A0[1-5]_|MX|SEA|PP0[1-3]$|REM)/.test(q.id),q.id);
    if(q.answer_form){forms++;assert(ids.get("options").children.length>=q.answer_form.fields.length);}
    if(q.input_mode==="form")assert.equal(serializePeriodAnswer(q.answer_form,q.selections),q.selected,`${s.title} ${q.id}`);
    if(q.input_mode==="chip")assert(q.options.some(([label])=>label===q.selected),`${s.title} ${q.id}`);
    if(q.input_mode==="text")assert.equal(q.selected, q.selected.trim());
  }
  for(let stage=1;stage<=(s.after?.trail.length||0);stage++){
    demo.openCase(i,0,stage);stages++;
    assert(ids.get("reviewWorkbench").textContent.includes("Saved determination"));
    const saved=s.after.trail[stage-1];
    assert.equal(ids.get('result').textContent,saved.clinician_view.record.direction);
    assert.equal(ids.get('resultStatus').textContent,saved.report.primary==='Safety urgent'?'Urgent follow-up':saved.clinician_view.record.assessment_status_label);
    assert.equal(ids.get('clinicianPacket').textContent,JSON.stringify(saved.clinician_view.packet,null,2));
    assert.equal(saved.clinician_view.packet.provisional_diagnosis.primary,saved.report.primary);
  }
}
assert(forms>100);
for(const [title,course] of [["MDD · recurrent","recurrent"],["MDD · uncertain separation","not_yet_determined"]]){
  demo.visit(title);ids.get("viewResults").onclick();
  const current=demo.data.scenarios[demo.getState().scenario];
  assert.equal(current.report.primary,"MDD");assert.equal(current.report.course,course);
  assert(ids.get("clinicalSections").textContent.includes("MDD episode history"));
  assert(current.steps.some(q=>q.id==="E03"));
}
demo.visit("PMDD · menstrual anxiety in focused review");
const anxietyIndex=demo.data.scenarios.findIndex(s=>s.title==="PMDD · menstrual anxiety in focused review");
demo.openCase(anxietyIndex,demo.data.scenarios[anxietyIndex].steps.findIndex(q=>q.id==="PM_REVIEW"));
assert(ids.get("options").textContent.includes("anxiety"));
assert(demo.data.scenarios[anxietyIndex].steps.find(q=>q.id==="PM_REVIEW").selections.menstrual_anxiety);
assert.equal(stages,demo.data.coverage.clinician_actions);
demo.visit("PDD review · whole-period exclusions cleared");
ids.get("viewResults").onclick();
for(let i=0;i<4;i++)ids.get("reviewNext").onclick();
assert.equal(demo.getState().reviewStage,4);
assert.equal(ids.get("reviewNext").disabled,true);
assert.equal(ids.get("result").textContent,demo.data.scenarios[demo.getState().scenario].after.trail.at(-1).clinician_view.record.direction);
assert(ids.get("clinicalSections").textContent.includes("provisional"));
assert.equal(demo.data.scenarios[demo.getState().scenario].after.report.primary,"PDD");
ids.get("reviewReset").onclick();assert.equal(demo.getState().reviewStage,0);
demo.visit("PDD · adult duration boundary",0);
ids.get("viewResults").onclick();
assert.equal(ids.get("walkthrough").hidden,true);
assert.equal(ids.get("resultPanel").hidden,false);
assert.equal(ids.get("result").textContent,demo.data.scenarios[demo.getState().scenario].clinician_view.record.direction);
ids.get("backToWalk").onclick();assert.equal(ids.get("walkthrough").hidden,false);
ids.get("scenarioSearch").value="NO SUCH FICTIONAL CASE";ids.get("scenarioSearch").oninput();assert.equal(ids.get("caseContent").hidden,true);
ids.get("scenarioSearch").value="";ids.get("scenarioSearch").oninput();assert.equal(ids.get("caseContent").hidden,false);
ids.get("library").value="client";ids.get("library").onchange();
assert.equal(ids.get("scenarioList").children.length,demo.data.client_scenarios.length);
assert(!ids.get("scenarioList").textContent.includes("Option ·"));
ids.get("library").value="qa";ids.get("library").onchange();
assert.equal(ids.get("scenarioList").children.length,demo.data.scenarios.length);
assert(demo.data.coverage.categorical_controls.exercised>0);
assert(demo.data.coverage.categorical_controls.exercised<=demo.data.coverage.categorical_controls.options);
demo.visit("PMDD · provisional pattern");
const pmddIndex=demo.getState().scenario;
demo.openCase(pmddIndex,demo.data.scenarios[pmddIndex].steps.length-1);
assert(ids.get("next").textContent.includes("View clinician results"));
ids.get("next").onclick();
assert.equal(ids.get("resultPanel").hidden,false);
assert.equal(ids.get("walkthrough").hidden,true);
assert(ids.get("clinicalSections").textContent.includes("PMDD / menstrual assessment"));
assert.equal(ids.get("result").textContent,demo.data.scenarios[pmddIndex].clinician_view.record.direction);
assert.equal(demo.data.scenarios[pmddIndex].report.pmdd_assessment.prospective_support.state,"unresolved");
assert(ids.get("clinicalSections").textContent.includes("Prospective confirmation"));
for(const title of ["PMDD review · two cycles supported","PMDD review · records completed after intake"]){
  demo.visit(title);ids.get("viewResults").onclick();
  for(let i=0;i<4;i++)ids.get("reviewNext").onclick();
  const after=demo.data.scenarios[demo.getState().scenario].after.report;
  assert.equal(after.primary,"PMDD");
  assert.equal(after.pmdd_assessment.diagnosis_established,true);
  assert.equal(after.pmdd_assessment.prospective_support.confirmed_symptomatic_cycles,2);
  assert.equal(ids.get("result").textContent,demo.data.scenarios[demo.getState().scenario].after.trail.at(-1).clinician_view.record.direction);
}
for(const title of ["PMDD review · records insufficient","PMDD review · records contradict pattern"]){
  demo.visit(title);ids.get("viewResults").onclick();
  for(let i=0;i<4;i++)ids.get("reviewNext").onclick();
  const after=demo.data.scenarios[demo.getState().scenario].after.report;
  assert.equal(after.pmdd_assessment.diagnosis_established,false);
  assert.notEqual(after.primary,"PMDD");
  if(title.endsWith("contradict pattern"))assert(ids.get("clinicalSections").textContent.includes("do not confirm"));
}
demo.visit("PMDD review · medication LIKELY");
ids.get("viewResults").onclick();
ids.get("reviewNext").onclick();
assert.equal(ids.get("result").textContent,demo.data.scenarios[demo.getState().scenario].after.trail[0].clinician_view.record.direction);
assert(ids.get("clinicalSections").textContent.includes("secondary pathway review"));
demo.visit("Safety · ability to stay safe ABSENT");
ids.get("viewResults").onclick();
assert(ids.get("result").textContent.includes("Safety urgent"));
const urgent=demo.data.scenarios[demo.getState().scenario];
assert(urgent.report.consolidated_formulation.safety_priority);
assert.equal(urgent.endpoint_projections.record_cds.consolidated_formulation.summary,"Safety urgent");
assert.equal(urgent.endpoint_projections.packet.consolidated_formulation.summary,"Safety urgent");
assert(!ids.get("clinicalSections").textContent.includes("Live endpoint discrepancies"));
demo.tab("bank");assert.equal(ids.get("catalog").children.length,demo.data.coverage.registered);
demo.tab("qa");assert.equal(ids.get("qa").hidden,false);
console.log(`Viewer DOM contract passed: ${steps} question renders, ${forms} contextual forms, ${stages} clinician stages; filters and clinician results checked.`);
