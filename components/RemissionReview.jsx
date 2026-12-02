"use client";
import { useState } from "react";
import ClinicalReviewFields from "./ClinicalReviewFields";
import { doctorApi } from "../lib/api";

export default function RemissionReview({ finding, sessionId, viewRole, onSaved }) {
  const [draft, setDraft] = useState({ decision: "", rationale: "", findings: finding.review?.valid ? finding.review.findings : {} });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save() {
    if (!draft.decision || !draft.rationale.trim()) { setError("Choose a determination and enter your clinical rationale."); return; }
    setBusy(true); setError("");
    try {
      await doctorApi.reviewBipolarRemission(sessionId, { ...draft, target_disorder: finding.target_disorder, evidence_hash: finding.evidence_hash });
      await onSaved();
    } catch (e) { setError(e.message || "Could not save remission review"); }
    finally { setBusy(false); }
  }
  return <div className="flex flex-col gap-2">
    <p className="text-[13px]">{finding.target_disorder} · {finding.remission ? `In ${finding.remission} remission` : finding.status.replaceAll("_", " ")}</p>
    {finding.target_disorder === "PDD" ? <p className="text-[12px] text-dim">The chronic disorder still requires clinician validation; this assessment does not establish a primary PDD diagnosis.</p> : null}
    {(finding.evidence || []).map(e => <p key={e.question_id} className="text-[12px] text-dim">{e.question_id}: {String(e.value ?? "Unresolved")} · “{e.evidence}”</p>)}
    {(finding.missing_information || []).map(text => <p key={text} className="text-[12px] text-dim">{text}</p>)}
    {finding.review ? <p className="text-[12px]">{finding.review.decision} · {finding.review.rationale}{finding.review.stale ? " · Evidence changed; re-review required" : ""}</p> : null}
    {viewRole === "clinician" ? <>
      <select className="input" aria-label={`${finding.target_disorder} remission determination`} value={draft.decision} onChange={e => setDraft(d => ({...d, decision: e.target.value}))}>
        <option value="">Choose a determination</option><option value="PARTIAL">Partial remission</option><option value="FULL">Full remission</option><option value="NOT_IN_REMISSION">Not in remission</option><option value="UNRESOLVED">Unresolved</option>
      </select>
      <ClinicalReviewFields fields={finding.review_fields} values={draft.findings} onChange={(id, value) => setDraft(d => ({...d, findings: {...d.findings, [id]: value}}))} />
      <textarea className="input" aria-label="Remission clinical rationale" placeholder="Current assessment, recovery duration and rationale" value={draft.rationale} onChange={e => setDraft(d => ({...d, rationale: e.target.value}))} />
      <button type="button" className="pill pill-ghost pill-sm self-start" disabled={busy} onClick={save}>{busy ? "Saving…" : "Save remission determination"}</button>
      {error ? <p role="alert" className="text-[12px]">{error}</p> : null}
    </> : <ClinicalReviewFields fields={finding.review_fields} values={finding.review?.valid ? finding.review.findings : {}} readOnly />}
  </div>;
}
