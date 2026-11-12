const PRESENT = Object.freeze({
  label: "Present", symbol: "✓", tone: "text-green",
  domainTone: "border-green/40 bg-green/10 text-green",
});
const ABSENT = Object.freeze({
  label: "Absent", symbol: "✗", tone: "text-faint",
  domainTone: "border-line text-dim",
});
const UNCERTAIN = Object.freeze({
  label: "Uncertain", symbol: "?", tone: "text-clay",
  domainTone: "border-clay/40 bg-clay/10 text-clay",
});
const NOT_ASSESSED = Object.freeze({
  label: "Not assessed", symbol: "—", tone: "text-faint",
  domainTone: "border-line text-faint",
});

// Explicit evidence states take precedence over legacy checklist booleans.
export function evidencePresentation(state, legacyOk) {
  if (state == null && typeof legacyOk === "boolean") {
    return legacyOk ? PRESENT : ABSENT;
  }
  switch (state) {
    case "present": return PRESENT;
    case "absent": return ABSENT;
    case "uncertain": return UNCERTAIN;
    default: return NOT_ASSESSED;
  }
}
