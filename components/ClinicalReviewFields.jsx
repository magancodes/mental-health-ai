"use client";

const inputClass = "w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg";

export default function ClinicalReviewFields({ fields, values, onChange, readOnly = false }) {
  return (fields || []).map(field => {
    const value = values?.[field.id];
    if (readOnly) {
      const text = value === true ? "Established" : value === false ? "Absent" : field.options?.find(option => option.value === value)?.label ?? value ?? "Unresolved";
      return <p key={field.id} className="text-[12px] text-dim mt-1">{field.label}: {text}</p>;
    }
    return <label key={field.id} className="text-[12px] text-dim">{field.label}
      {field.kind === "text" || field.kind === "number" ? <input className={inputClass} type={field.kind === "number" ? "number" : "text"}
        min={field.kind === "number" ? 0 : undefined} step={field.kind === "number" ? 1 : undefined} maxLength={2000}
        value={value ?? ""} onChange={e => onChange(field.id, field.kind === "number" ? e.target.value === "" ? null : Number(e.target.value) : e.target.value)} />
        : <select className={inputClass} value={field.kind === "choice" ? value || "" : value === true ? "YES" : value === false ? "NO" : "UNSURE"}
          onChange={e => onChange(field.id, field.kind === "choice" ? e.target.value || null : e.target.value === "YES" ? true : e.target.value === "NO" ? false : null)}>
          {field.kind === "choice" ? <option value="">Select / unresolved</option> : null}
          {(field.kind === "choice" ? field.options : [{ value: "UNSURE", label: "Unresolved" }, { value: "YES", label: "Established" }, { value: "NO", label: "Absent" }]).map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>}
    </label>;
  });
}
