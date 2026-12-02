/** Exercise the published read-only viewer against every curated question and review stage. */
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

class Element {
  constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.attrs={};this.dataset={};this.style={};this.hidden=false;this._text="";this._value="";this.className="";this.classList={add:name=>{this.className+=" "+name;}};}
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
  scrollIntoView(){this.scrolled=true;}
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
assert(demo.data.curated && demo.data.first_review_only && demo.data.coverage.http_verified);
assert.equal(demo.data.scenarios.length,76);
assert.equal(ids.get("scenarioList").children.length,76);
assert(!template.includes("brandmark")&&!template.includes("Pathway lab"));
assert(ids.has("overviewTab")&&!ids.has("intakeView"));
assert(!ids.has("scenarioMetric")&&!ids.has("questionMetric")&&!ids.has("actionMetric"));
assert.equal(demo.getState().view,"overview");
assert(!ids.has("library")&&!ids.has("reviewState")&&!ids.has("patientTab"));
assert.equal(ids.get("caseTitle").textContent,"MDD · current single episode");
for(const key of ["MDD","PDD","PMDD","BP1","BP2"])assert(ids.get("family").options.some(o=>o.value===key));
assert.equal(ids.get("featureCoverage").children.length,10);
let steps=0,forms=0;
for(let i=0;i<demo.data.scenarios.length;i++){
 const s=demo.data.scenarios[i],original=JSON.stringify(s.clinician_snapshot);
 assert.equal(s.actions.length,0);assert.equal(s.after,null);assert(!("patient_view" in s));
 demo.openCase(i);
 assert.equal(ids.get("result").textContent,s.clinician_snapshot.direction||s.clinician_snapshot.diagnosis_label||s.clinician_snapshot.primary);
 assert.equal(ids.get("currentState").textContent,s.clinician_snapshot.current_state);
 assert(ids.get("reviewCueTitle").textContent);assert(ids.get("reviewCueDetail").textContent);
 assert.equal(ids.get("report").textContent,JSON.stringify(s.clinician_snapshot,null,2));
 assert(!ids.get("clinicalSections").textContent.includes("Saved determination"));
 for(let j=0;j<s.steps.length;j++){
  demo.openCase(i,j);steps++;
  assert.equal(ids.get("question").textContent,s.steps[j].text);
  assert.equal(ids.get("counter").textContent,`${j+1} / ${s.steps.length}`);
  if(s.steps[j].answer_form){forms++;assert(ids.get("options").children.length>=s.steps[j].answer_form.fields.length);}
 }
 assert.equal(JSON.stringify(s.clinician_snapshot),original);
}
ids.get("family").value="BP1";ids.get("family").onchange();
assert(ids.get("specifierFilter").options.some(o=>o.value==="Rapid cycling"));
for(const name of ["Melancholic features","Atypical features","Catatonia"])assert(!ids.get("specifierFilter").options.some(o=>o.value===name));
ids.get("family").value="MDD";ids.get("family").onchange();assert(!ids.get("specifierFilter").options.some(o=>o.value==="Rapid cycling"));
ids.get("family").value="PDD";ids.get("family").onchange();assert(ids.get("specifierFilter").options.some(o=>o.value==="Atypical features"));
ids.get("family").value="PMDD";ids.get("family").onchange();assert(ids.get("specifierFilter").disabled);
ids.get("clearFilters").onclick();assert.equal(ids.get("scenarioList").children.length,76);
ids.get("scenarioSearch").value="NO SUCH FICTIONAL CASE";ids.get("scenarioSearch").oninput();assert(ids.get("caseContent").hidden);
ids.get("clearFilters").onclick();assert(!ids.get("caseContent").hidden);
demo.visit("Rapid cycling · Bipolar II reported episode history");
assert(ids.get("clinicalSections").textContent.includes("requires clinician review"));
assert(ids.get("reviewCueDetail").textContent.includes("Rapid cycling: requires clinician review"));
ids.get("jumpFeature").onclick();assert.equal(demo.getState().view,"responses");assert.equal(demo.data.scenarios[demo.getState().scenario].steps[demo.getState().step].id,"RC01");
ids.get("stepSearch").value="RC01";ids.get("stepSearch").oninput();assert.equal(ids.get("steps").children.length,1);
ids.get("stepSearch").value="";ids.get("stepSearch").oninput();ids.get("overviewTab").onclick();assert.equal(demo.getState().view,"overview");
demo.visit("Catatonia · current immobility and mutism concerns");assert.equal(demo.getState().view,"overview");assert.equal(ids.get("reviewCueTitle").textContent,"Clinical concern flagged");assert(ids.get("clinicalSections").textContent.includes("Clinical review alert"));assert(!ids.get("clinicalSections").textContent.includes("Clinical signs established"));
demo.visit("Safety · ability to stay safe ABSENT");assert.equal(ids.get("reviewCueTitle").textContent,"Safety alert in this intake");assert(ids.get("result").textContent.includes("Safety"));
demo.tab("bank");assert.equal(ids.get("catalog").children.length,demo.data.catalog.length);
ids.get("search").value="CAT01";ids.get("search").oninput();assert.equal(ids.get("catalog").children.length,1);
demo.tab("qa");assert(!ids.get("qa").hidden);ids.get("featureCoverage").children[0].onclick();assert(!ids.get("walk").hidden);
assert.equal(demo.data.coverage.clinician_actions,0);
console.log(`First-open clinician viewer passed: 76 snapshots, ${steps} recorded questions, ${forms} contextual forms; pathway-specific specifiers, pending findings, safety, filters and response navigation checked. No clinician submissions or patient outcome controls.`);
