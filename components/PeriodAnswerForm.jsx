"use client";

import { useState } from "react";
import { serializePeriodAnswer } from "@/lib/periodAnswers.mjs";

export default function PeriodAnswerForm({ form, busy, onSubmit }) {
  const [selections, setSelections] = useState({});
  const answer = serializePeriodAnswer(form, selections);
  return (
    <form className="space-y-4" onSubmit={event => { event.preventDefault(); if (answer && !busy) onSubmit(answer); }}>
      <p className="text-[13px] text-dim">{["adjustment","exposure"].includes(form.kind) ? "Use your own wording for dates or events. You can write or select “Not sure”." : "Choose what fits each description. You can select “Not sure” when needed."}</p>
      {form.context_evidence?.length ? <div className="text-[12px] text-dim space-y-2">{form.context_evidence.map((item,index) => <p key={index}>Previously recorded {index + 1}: {item.value}</p>)}</div> : null}
      {form.fields.map(field => (
        <label key={field.id} className="block text-[13px] text-fg">
          <span className="block mb-2">{field.label}</span>
          {field.type === "text" ? <input className="field w-full text-[13px]" type="text" maxLength={1000}
            value={selections[field.id] || ""} placeholder={field.placeholder} disabled={busy}
            onChange={event => setSelections(previous => ({ ...previous, [field.id]: event.target.value }))} /> : <select className="field w-full text-[13px]" value={selections[field.id] || ""} disabled={busy}
            onChange={event => setSelections(previous => ({ ...previous, [field.id]: event.target.value }))}>
            <option value="" disabled>Choose an answer</option>
            {field.options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
          </select>}
        </label>
      ))}
      <button type="submit" className="pill pill-lime w-full" disabled={busy || !answer}>Continue</button>
    </form>
  );
}
