"use client";

import { useState } from "react";
import { doctorApi } from "@/lib/api";
import ClinicalReviewFields from "@/components/ClinicalReviewFields";

const inputClass = "w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg";
const newEpisode = () => ({ episode_type: "depressed", start_date: "", end_date: "", full_criteria_met: false,
  criteria_met_within_window: false, causal_exclusions_cleared: false, remission_between_confirmed: false });

export default function SpecifierReview({ finding, sessionId, onSaved, editable }) {
  const [episodes, setEpisodes] = useState(finding.review?.findings?.episodes || []);
  const [findings, setFindings] = useState(finding.review?.findings || finding.suggested_findings || {});
  const [decision, setDecision] = useState("");
  const [rationale, setRationale] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  function update(index, key, value) { setEpisodes(rows => rows.map((row, i) => i === index ? { ...row, [key]: value } : row)); }
  async function save() {
    if (!decision || !rationale.trim()) { setError("Choose a determination and add your clinical rationale."); return; }
    setBusy(true); setError("");
    try {
      await doctorApi.reviewSpecifier(sessionId, { specifier: finding.id, decision, rationale: rationale.trim(),
        target_disorder: finding.target_disorder, evidence_hash: finding.evidence_hash,
        findings: finding.id === "rapid_cycling" ? { episodes } : findings });
      await onSaved();
    } catch (cause) { setError(cause.message || "Could not save assessment"); }
    finally { setBusy(false); }
  }
  if (["deferred", "not_applicable"].includes(finding.status)) return null;
  return <section className="border-t border-line pt-5 mt-5">
    <p className="eyebrow">{finding.title || "Rapid cycling"} · {finding.target_disorder}</p>
    <p className="text-[13px] text-fg mt-2">{finding.status.replaceAll("_", " ")}{finding.qualified_count != null ? ` · ${finding.qualified_count} qualified episodes` : ""}</p>
    <p className="text-[12px] text-dim mt-2">{finding.reason}{finding.window_start ? ` Review window: ${finding.window_start} to ${finding.window_end}.` : ""}</p>
    {(finding.missing_information || []).map((text, index) => <p key={index} className="text-[12px] text-dim mt-1">{text}</p>)}
    {finding.exclusion_review ? <p className="text-[12px] text-dim mt-2">A recorded clinician assessment of {finding.exclusion_review.specifier.replaceAll("_", " ")} applies to this period: {finding.exclusion_review.rationale}</p> : null}
    {(finding.evidence || []).map(item => <p key={item.question_id} className="text-[12px] text-dim mt-1">{item.question_id}: {item.evidence || item.value}</p>)}
    {finding.review ? <p className="text-[12px] text-dim mt-2">{finding.review.rationale}{finding.review.stale ? " · Evidence changed; re-review required." : ""}</p> : null}
    {finding.review?.valid && finding.review_fields?.length ? <details className="text-[12px] text-dim mt-2"><summary>Recorded clinical findings</summary>
      <ClinicalReviewFields readOnly fields={finding.review_fields} values={finding.review.findings} />
    </details> : null}
    {editable ? <div className="flex flex-col gap-3 mt-3">
      {finding.id === "rapid_cycling" ? <>
      <p className="text-[12px] text-dim">List episodes in chronological order and verify the full syndrome and duration. Day-to-day mood changes are not qualifying episodes. Leave the end date blank only for an ongoing episode.</p>
      {episodes.map((row, index) => {
        const samePole = index > 0 && (episodes[index - 1].episode_type === "depressed") === (row.episode_type === "depressed");
        return <fieldset key={index} className="rounded border border-line p-3 flex flex-col gap-2">
          <legend className="text-[12px] text-fg">Episode {index + 1}</legend>
          <label className="text-[12px] text-dim">Episode type<select className={inputClass} value={row.episode_type} onChange={e => update(index, "episode_type", e.target.value)}>
            <option value="depressed">Major depressive episode</option><option value="manic">Manic episode</option><option value="hypomanic">Hypomanic episode</option>
          </select></label>
          <div className="grid grid-cols-2 gap-2">{[["start_date", "Episode onset"], ["end_date", "Episode end"]].map(([key, label]) => <label key={key} className="text-[12px] text-dim">{label}<input type="date" max={finding.window_end} className={inputClass} value={row[key] || ""} onChange={e => update(index, key, e.target.value)} /></label>)}</div>
          {[["full_criteria_met", "Full episode criteria, including required duration, are met"], ["criteria_met_within_window", "Qualifying symptoms occurred within the review window"], ["causal_exclusions_cleared", "Substance, medication and medical causes have been excluded"], ["hospitalization_required", "Hospitalization was necessary because of this episode"], ["psychosis_present", "Psychosis occurred during this episode"]].map(([key, label]) => <label key={key} className="text-[12px] text-dim"><input type="checkbox" checked={row[key] === true} onChange={e => update(index, key, e.target.checked)} /> {label}</label>)}
          {samePole ? <>
            <label className="text-[12px] text-dim"><input type="checkbox" checked={row.remission_between_confirmed === true} onChange={e => update(index, "remission_between_confirmed", e.target.checked)} /> Partial or full remission between the episodes was confirmed</label>
            <div className="grid grid-cols-2 gap-2">{[["remission_start", "Remission began"], ["remission_end", "Remission ended"]].map(([key, label]) => <label key={key} className="text-[12px] text-dim">{label}<input type="date" max={finding.window_end} className={inputClass} value={row[key] || ""} onChange={e => update(index, key, e.target.value)} /></label>)}</div>
            <p className="text-[12px] text-dim">At least two months of remission are required between same-pole episodes. Mania and hypomania are the same pole.</p>
          </> : null}
          <button type="button" className="pill pill-ghost pill-sm self-start" onClick={() => setEpisodes(rows => rows.filter((_, i) => i !== index))}>Remove episode</button>
        </fieldset>;
      })}
      <button type="button" className="pill pill-ghost pill-sm self-start" disabled={episodes.length >= 100} onClick={() => setEpisodes(rows => [...rows, newEpisode()])}>Add episode</button>
      </> : <>
        <p className="text-[12px] text-dim">Review the existing episode answers above. Establish the specific qualifying findings, and clarify anything that remains unresolved.</p>
        <ClinicalReviewFields fields={finding.review_fields} values={findings} onChange={(key, value) => setFindings(current => ({ ...current, [key]: value }))} />
      </>}
      <label className="text-[12px] text-dim">Clinical determination<select className={inputClass} value={decision} onChange={e => setDecision(e.target.value)}>
        <option value="">Select determination</option><option value="CONFIRM">Criteria established</option><option value="NOT_SUPPORTED">Not supported</option><option value="DEFER">Further assessment needed</option>
      </select></label>
      <label className="text-[12px] text-dim">Clinical rationale<textarea maxLength={2000} className={inputClass} value={rationale} onChange={e => setRationale(e.target.value)} /></label>
      <button type="button" className="pill pill-ghost pill-sm self-start" disabled={busy} onClick={save}>{busy ? "Saving…" : "Save assessment"}</button>
      {error ? <p role="alert" className="text-[12px] text-clay">{error}</p> : null}
    </div> : null}
  </section>;
}
