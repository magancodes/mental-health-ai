/** DOM contract test for the static replay viewer; no browser or model services. */
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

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
assert(demo.data.scenarios.length>=180);
assert.equal(demo.data.coverage.demonstrated+demo.data.coverage.fallback_only.length,demo.data.coverage.registered);
assert.deepEqual([...demo.data.coverage.unvisited].sort(),["MED01_PM","MEDC01_PM","SUB01_PM"].sort());
assert(ids.get("result").textContent.includes("PMDD"));
assert.equal(ids.get("library").value,"client");
assert.equal(ids.get("scenarioList").children.length,demo.data.client_scenarios.length);
assert(demo.data.client_scenarios.length<=30);
assert.equal(ids.get("scenarioMetric").textContent,String(demo.data.client_scenarios.length));
let steps=0,stages=0,forms=0;
for(let i=0;i<demo.data.scenarios.length;i++){
  const s=demo.data.scenarios[i];
  for(let j=0;j<s.steps.length;j++){
    demo.openCase(i,j);steps++;
    assert.equal(ids.get("question").textContent,s.steps[j].text);
    if(s.steps[j].answer_form){forms++;assert(ids.get("options").children.length>=s.steps[j].answer_form.fields.length);}
  }
  for(let stage=1;stage<=(s.after?.trail.length||0);stage++){
    demo.openCase(i,0,stage);stages++;
    assert(ids.get("reviewWorkbench").textContent.includes("Saved determination"));
  }
}
assert(forms>100);
demo.visit("PDD · typed twelve-week interval");
const typedIndex=demo.data.scenarios.findIndex(s=>s.title==="PDD · typed twelve-week interval");
demo.openCase(typedIndex,demo.data.scenarios[typedIndex].steps.findIndex(q=>q.id==="PDD04"));
assert(ids.get("options").textContent.includes("12 weeks"));
assert.equal(ids.get("options").children[0].children.find(x=>x.tagName==="SELECT").value,"INTERMITTENT_CURRENT");
assert.equal(stages,demo.data.coverage.clinician_actions);
demo.visit("PDD review · whole-period exclusions cleared");
for(let i=0;i<4;i++)ids.get("reviewNext").onclick();
assert.equal(demo.getState().reviewStage,4);
assert.equal(ids.get("reviewNext").disabled,true);
ids.get("reviewReset").onclick();assert.equal(demo.getState().reviewStage,0);
demo.visit("PDD · adult duration boundary",0);
ids.get("patientTab").onclick();assert.equal(ids.get("patientResult").hidden,false);assert(!ids.get("patientSummary").textContent.includes("F34"));
ids.get("clinicianTab").onclick();assert.equal(ids.get("clinicianResult").hidden,false);
ids.get("scenarioSearch").value="NO SUCH FICTIONAL CASE";ids.get("scenarioSearch").oninput();assert.equal(ids.get("caseContent").hidden,true);
ids.get("scenarioSearch").value="";ids.get("scenarioSearch").oninput();assert.equal(ids.get("caseContent").hidden,false);
ids.get("library").value="client";ids.get("library").onchange();
assert.equal(ids.get("scenarioList").children.length,demo.data.client_scenarios.length);
assert(!ids.get("scenarioList").textContent.includes("Option ·"));
ids.get("library").value="qa";ids.get("library").onchange();
assert.equal(ids.get("scenarioList").children.length,demo.data.scenarios.length);
assert.equal(demo.data.coverage.categorical_controls.unexercised.length,0);
assert.equal(demo.data.coverage.categorical_controls.exercised,demo.data.coverage.categorical_controls.options);
demo.visit("PMDD · provisional pattern");
assert(ids.get("clinicalSections").textContent.includes("PMDD / menstrual assessment"));
assert(ids.get("result").textContent.includes("Provisional PMDD pattern"));
assert(ids.get("clinicalSections").textContent.includes("not assessed"));
ids.get("patientTab").onclick();
assert(ids.get("patientSummary").textContent.includes("not a confirmed diagnosis"));
ids.get("clinicianTab").onclick();
demo.visit("PMDD review · medication LIKELY");
ids.get("reviewNext").onclick();
assert(ids.get("result").textContent.includes("causal alternative"));
assert(ids.get("clinicalSections").textContent.includes("secondary pathway review"));
demo.visit("Safety · ability to stay safe ABSENT");
assert(ids.get("result").textContent.includes("Safety urgent"));
assert(ids.get("clinicalSections").textContent.includes("Live endpoint discrepancies"));
assert(ids.get("clinicalSections").textContent.includes("Incomplete assessment"));
demo.tab("bank");assert(ids.get("catalog").children.length>=159);
demo.tab("qa");assert.equal(ids.get("qa").hidden,false);
console.log(`Viewer DOM contract passed: ${steps} question renders, ${forms} contextual forms, ${stages} clinician stages; filters, reset and patient view checked.`);
