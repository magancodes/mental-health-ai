// Formatting helpers for the clinician console. Everything here is defensive:
// a real early-stage intake can arrive with nulls in almost every field.

/** "Dr. Ananya Mehta" -> "AM". Falls back to a dash so nothing prints "null". */
export function initialsFrom(name) {
  const words = String(name || "")
    .replace(/[^A-Za-z\s.]/g, " ")
    .split(/\s+/)
    .filter((w) => w && !/^(dr|mr|mrs|ms|prof)\.?$/i.test(w));
  if (!words.length) return "--";
  const letters = words.slice(0, 2).map((w) => w[0].toUpperCase());
  return letters.join("");
}

/** The mono identity line under a patient name, skipping whatever is unknown. */
export function identityParts(patient) {
  if (!patient) return [];
  const out = [];
  const ageSex = [patient.age, patient.sex].filter((v) => v !== null && v !== undefined && v !== "");
  if (ageSex.length) out.push(ageSex.join(" "));
  else out.push("age and sex not given");
  if (patient.mrn) out.push(`MRN ${patient.mrn}`);
  if (patient.language) out.push(patient.language);
  return out;
}

/** Short "34 F" for table rows, or an honest placeholder. */
export function ageSexLabel(patient) {
  const bits = [patient?.age, patient?.sex].filter((v) => v !== null && v !== undefined && v !== "");
  return bits.length ? bits.join(" ") : "anonymous";
}

/** Appointment strings sort to real clock order, unscheduled last. */
export function appointmentRank(value) {
  const raw = String(value || "").trim().toLowerCase();
  const m = raw.match(/^(\d{1,2})(?::(\d{2}))?\s*(am|pm)?/);
  if (!m) return Number.MAX_SAFE_INTEGER;
  let hours = parseInt(m[1], 10);
  const mins = m[2] ? parseInt(m[2], 10) : 0;
  if (m[3] === "pm" && hours < 12) hours += 12;
  if (m[3] === "am" && hours === 12) hours = 0;
  return hours * 60 + mins;
}

/** Safety-triggered first, then other urgent/red, then appointment, then newest. */
export function sortCaseload(rows) {
  return [...rows].sort((a, b) => {
    const triggered =
      Number(!!b.safety_triggered || b.safetyLabel === "Safety triggered") -
      Number(!!a.safety_triggered || a.safetyLabel === "Safety triggered");
    if (triggered) return triggered;
    const urgent = Number(!!b.immediate_attention) - Number(!!a.immediate_attention);
    if (urgent) return urgent;
    const flagged = Number(b.safety === "red") - Number(a.safety === "red");
    if (flagged) return flagged;
    const appt = appointmentRank(a.appointment) - appointmentRank(b.appointment);
    if (appt) return appt;
    return (b.created_at || 0) - (a.created_at || 0);
  });
}

const REF_GROUP = /\(([A-Z]{1,6}\d{1,3}(?:[^()]{0,40}?)?(?:,\s*[A-Z]{1,6}\d{1,3}(?:[^()]{0,40}?)?)*)\)/g;
const REF_ID = /^[A-Z]{1,6}\d{1,3}\b/;

/**
 * Pull "(D01, D18)" style citations out of a model answer so they can render as
 * QRef chips instead of sitting inline twice.
 */
export function splitCitations(answer) {
  const text = String(answer || "");
  const refs = [];
  let prose = text.replace(REF_GROUP, (whole, inner) => {
    const parts = inner
      .split(",")
      .map((p) => p.trim())
      .filter((p) => REF_ID.test(p));
    if (parts.length !== inner.split(",").length) return whole;
    parts.forEach((p) => {
      if (!refs.includes(p)) refs.push(p);
    });
    return "";
  });
  prose = prose
    .replace(/[ \t]{2,}/g, " ")
    .replace(/ ([.,;:])/g, "$1")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
  return { prose, refs };
}

/** Unix seconds -> "3 Sep, 10:22". Empty string when the backend gave nothing. */
export function formatStamp(seconds) {
  if (!seconds && seconds !== 0) return "";
  const d = new Date(Number(seconds) * 1000);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function plural(n, one, many) {
  return `${n} ${n === 1 ? one : many}`;
}
