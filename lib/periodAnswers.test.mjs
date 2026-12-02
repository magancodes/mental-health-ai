import assert from "node:assert/strict";
import { serializePeriodAnswer } from "./periodAnswers.mjs";

const form = {fields:[
  {id:"episode",label:"Particular low-mood period — energy",options:[{value:"LOW",label:"Low energy nearly every day"}]},
  {id:"energy",label:"Longer-term low mood — low energy or fatigue",options:[{value:"ABSENT",label:"Absent during that longer-term pattern"}]},
]};
assert.equal(serializePeriodAnswer(form,{}),null);
assert.equal(serializePeriodAnswer(form,{episode:"LOW"}),null);
assert.equal(serializePeriodAnswer(form,{episode:"LOW",energy:"invented"}),null);
assert.equal(serializePeriodAnswer(form,{episode:"LOW",energy:"ABSENT"}),
  "Particular low-mood period — energy: Low energy nearly every day\nLonger-term low mood — low energy or fatigue: Absent during that longer-term pattern");
assert.equal(serializePeriodAnswer(null,{}),null);
const impact = {fields:[
  {id:"episode",label:"Particular low-mood period — daily impact from its symptoms",options:[{value:"NONE_OR_MINIMAL",label:"No or minimal impact"}]},
  {id:"functioning",label:"Longer-term low mood — daily impact from its symptoms",options:[{value:"MAJOR_DISRUPTION",label:"Major disruption or needing help"}]},
]};
assert.equal(serializePeriodAnswer(impact,{episode:"NONE_OR_MINIMAL"}),null);
assert.equal(serializePeriodAnswer(impact,{episode:"NONE_OR_MINIMAL",functioning:"MAJOR_DISRUPTION"}),
  "Particular low-mood period — daily impact from its symptoms: No or minimal impact\nLonger-term low mood — daily impact from its symptoms: Major disruption or needing help");
const course = {kind:"course",fields:[{id:"course",label:"Full depressive episode course during the last two years",options:[
  {value:"PURE_DYSTHYMIC",label:"No full depressive episode at any time in the last two years"},
]}]};
assert.equal(serializePeriodAnswer(course,{}),null);
assert.equal(serializePeriodAnswer(course,{course:"PURE_DYSTHYMIC"}),
  "Full depressive episode course during the last two years: No full depressive episode at any time in the last two years");
console.log("Period answer serialization passed");
const stressor = {fields:[{id:"event",label:"Stressor",type:"text"}]};
assert.equal(serializePeriodAnswer(stressor,{event:"  "}),null);
assert.equal(serializePeriodAnswer(stressor,{event:" Job loss\nlast year "}),"Stressor: Job loss last year");
