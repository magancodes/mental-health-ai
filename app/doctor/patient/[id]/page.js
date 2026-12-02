"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";
import { doctorApi } from "@/lib/api";
import { evidencePresentation } from "@/lib/clinicalEvidence.mjs";
import RemissionReview from "@/components/RemissionReview";
import SpecifierReview from "@/components/SpecifierReview";
import ClinicalReviewFields from "@/components/ClinicalReviewFields";

function StatusList({ items }) {
  if (!items?.length) return null;
  return (
    <ul className="flex flex-col gap-1.5">
      {items.map((item, i) => {
        const presentation = evidencePresentation(item.state, item.ok);
        return (
          <li key={`${item.text}-${i}`} className="flex gap-2 text-[13px] leading-snug">
            <span className={`${presentation.tone} shrink-0`} aria-hidden>
              {presentation.symbol}
            </span>
            <span className={item.ok ? "text-fg" : "text-dim"}>{item.text}</span>
          </li>
        );
      })}
    </ul>
  );
}

function onsetValue(finding, draft, key) {
  return draft?.[key] ?? (finding.review?.valid ? finding.review?.[key] : undefined) ?? finding.suggested_onset?.[key] ?? "";
}

function Section({ eyebrow, children, className = "", action }) {
  return (
    <section className={`border-t border-line pt-5 mt-5 ${className}`}>
      <div className="flex items-baseline justify-between gap-3 mb-3">
        <p className="eyebrow">{eyebrow}</p>
        {action || null}
      </div>
      {children}
    </section>
  );
}

function SnapCell({ label, value }) {
  return (
    <div className="min-w-0">
      <p className="font-mono text-[9px] tracking-[0.12em] uppercase text-faint mb-1">{label}</p>
      <p className="text-[13px] leading-snug truncate">{value || "—"}</p>
    </div>
  );
}

export default function Summary() {
  const { record, patient, sessionId, reload, viewRole } = useRecord();
  const cds = record.mvp_cds;
  const safety = record.safety;

  const [decision, setDecision] = useState("confirm");
  const [finalDx, setFinalDx] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [saved, setSaved] = useState(null);
  const [verifyOpen, setVerifyOpen] = useState(false);
  const [verifyDx, setVerifyDx] = useState("");
  const [verifyReason, setVerifyReason] = useState("");
  const [causeDraft, setCauseDraft] = useState({});
  const [causeBusy, setCauseBusy] = useState("");
  const [causeError, setCauseError] = useState("");
  const [causeErrorScope, setCauseErrorScope] = useState("");

  async function saveCausality(source, scope, evidenceHash) {
    setCauseErrorScope("causality");
    const key = scope ? `${scope}:${source}` : source;
    const draft = causeDraft[key] || {};
    if (!draft.decision || !draft.rationale?.trim()) {
      setCauseError("Choose a causation finding and add your clinical rationale.");
      return;
    }
    setCauseBusy(key);
    setCauseError("");
    try {
      await doctorApi.reviewCausality(sessionId, {
        source, decision: draft.decision, rationale: draft.rationale.trim(),
        ...(scope ? { episode_scope: scope } : {}),
        evidence_hash: evidenceHash || cds.causality_evidence_hash,
      });
      setCauseDraft({});
      await reload();
    } catch (error) {
      setCauseError(error.message || "Could not save causality review");
    } finally { setCauseBusy(""); }
  }

  async function savePsychosis() {
    setCauseErrorScope("psychosis");
    const draft = causeDraft.psychosis || {};
    if (!draft.decision || !draft.rationale?.trim()) {
      setCauseError("Choose a psychosis review finding and add your clinical rationale.");
      return;
    }
    setCauseBusy("psychosis");
    setCauseError("");
    try {
      const timing = Object.fromEntries(
        Object.entries(draft.timing_findings || {}).filter(([, value]) => value !== "")
          .map(([key, value]) => [key, key === "P05" ? Number(value) : value])
      );
      await doctorApi.reviewPsychosis(sessionId, {
        decision: draft.decision, rationale: draft.rationale.trim(), timing_findings: timing,
        evidence_hash: cds.psychosis_timing.evidence_hash,
      });
      setCauseDraft({});
      await reload();
    } catch (error) {
      setCauseError(error.message || "Could not save psychosis review");
    } finally { setCauseBusy(""); }
  }

  async function saveAdjustment() {
    const draft=causeDraft.adjustment || {};
    setCauseErrorScope("adjustment"); setCauseError(""); setCauseBusy("adjustment");
    try {
      await doctorApi.reviewAdjustment(sessionId,{
        ...draft,
        onset:draft.onset ?? cds.adjustment_assessment.onset,
        continuation:draft.continuation ?? cds.adjustment_assessment.continuation,
        stressor_description:draft.stressor_description ?? cds.adjustment_assessment.stressor_description,
        chronic_reaction:draft.chronic_choice === "YES" ? true : draft.chronic_choice === "NO" ? false : null,
        evidence_hash:cds.adjustment_assessment.evidence_hash,
      });
      setCauseDraft({}); await reload();
    } catch(error) {setCauseError(error.message || "Could not save adjustment review");}
    finally {setCauseBusy("");}
  }

  async function saveMoodCongruence() {
    setCauseErrorScope("congruence");
    const draft = causeDraft.congruence || {};
    const context = cds.psychosis_timing?.mood_congruence;
    if (!draft.finding || !draft.rationale?.trim() || !context) {
      setCauseError("Choose a mood-congruence finding and add your clinical rationale.");
      return;
    }
    setCauseBusy("congruence");
    setCauseError("");
    try {
      await doctorApi.reviewPsychosisCongruence(sessionId, {
        finding: draft.finding, rationale: draft.rationale.trim(),
        evidence_hash: context.evidence_hash, context_hash: context.context_hash,
        episode_scope: context.episode_scope,
        ...(context.requires_phenomenology ? { phenomenology: {
          hallucinations: draft.hallucinations || context.review?.phenomenology?.hallucinations || "UNCERTAIN",
          delusions: draft.delusions || context.review?.phenomenology?.delusions || "UNCERTAIN",
          content: draft.content ?? context.review?.phenomenology?.content ?? "",
        }, pdd_period_relation: draft.pdd_period_relation || "UNSURE" } : {}),
      });
      setCauseDraft({});
      await reload();
    } catch (error) {
      setCauseError(error.message || "Could not save mood congruence");
    } finally { setCauseBusy(""); }
  }

  async function saveContextSpecifier(specifier, finding) {
    setCauseErrorScope(specifier);
    const draft = causeDraft[specifier] || {};
    if (!draft.decision || !draft.rationale?.trim()) {
      setCauseError("Choose a determination and record your clinical evidence and rationale.");
      return;
    }
    setCauseBusy(specifier);
    setCauseError("");
    try {
      const interval = onsetValue(finding, draft, "onset_interval");
      await doctorApi.reviewMddContextSpecifier(sessionId, {
        specifier, decision: draft.decision, rationale: draft.rationale.trim(),
        onset_phase: onsetValue(finding, draft, "onset_phase"),
        onset_interval: interval === "" || interval == null ? null : Number(interval), onset_unit: onsetValue(finding, draft, "onset_unit"),
        evidence_hash: finding.evidence_hash,
        target_disorder: finding.target_disorder,
        findings: draft.findings ?? finding.review?.findings ?? finding.suggested_findings ?? {},
      });
      setCauseDraft({});
      await reload();
    } catch (error) {
      setCauseError(error.message || "Could not save specifier determination");
    } finally { setCauseBusy(""); }
  }

  async function saveRemission() {
    setCauseErrorScope("remission");
    const draft = causeDraft.remission || {};
    if (!draft.decision || !draft.rationale?.trim()) {
      setCauseError("Choose a remission determination and record your clinical rationale.");
      return;
    }
    setCauseBusy("remission");
    setCauseError("");
    try {
      await doctorApi.reviewBipolarRemission(sessionId, {
        ...draft, evidence_hash: cds.remission_assessment.evidence_hash,
      });
      setCauseDraft({});
      await reload();
    } catch (error) { setCauseError(error.message || "Could not save remission review"); }
    finally { setCauseBusy(""); }
  }

  useEffect(() => {
    if (patient?.sign_off) setSaved(patient.sign_off);
  }, [patient?.sign_off]);

  useEffect(() => {
    if (cds?.direction && !finalDx) setFinalDx(cds.direction);
  }, [cds?.direction, finalDx]);

  async function submitDecision(overrides = {}) {
    const nextDecision = overrides.decision || decision;
    const nextReason = overrides.comment !== undefined ? overrides.comment : reason;
    const nextDx = overrides.final_diagnosis !== undefined ? overrides.final_diagnosis : finalDx;
    if ((nextDecision === "modify" || nextDecision === "reject") && !String(nextReason || "").trim()) {
      setSaveError("Add a reason when the prediction was not right.");
      return;
    }
    setSaving(true);
    setSaveError("");
    try {
      const data = await doctorApi.signOff(sessionId, {
        decision: nextDecision,
        comment: nextReason,
        final_diagnosis: nextDx,
        checklist: ["Mood MVP CDS reviewed", "Predicted diagnosis verified"],
      });
      setDecision(nextDecision);
      setReason(nextReason);
      setFinalDx(nextDx);
      setSaved(
        data?.sign_off || {
          decision: nextDecision,
          comment: nextReason,
          final_diagnosis: nextDx,
        }
      );
      setVerifyOpen(false);
      reload?.();
    } catch (err) {
      setSaveError(err?.message || "Could not save the decision");
    } finally {
      setSaving(false);
    }
  }

  function approvePredicted() {
    submitDecision({
      decision: "confirm",
      final_diagnosis: cds?.direction || finalDx,
      comment: reason,
    });
  }

  function saveCorrection() {
    const corrected = verifyDx.trim();
    submitDecision({
      decision: corrected ? "modify" : "reject",
      final_diagnosis: corrected,
      comment: verifyReason,
    });
  }

  if (!cds) {
    return (
      <div className="max-w-[920px]">
        {record.degraded && <DegradedNotice reason={record.degraded_reason} className="mb-4" />}
        <EmptyNote label="Record not ready">
          Mood MVP clinical decision support is not available for this intake yet.
        </EmptyNote>
      </div>
    );
  }

  const rule = cds.rule_result || {};
  const snap = cds.snapshot || {};
  const domains = cds.mde?.domains || [];
  const findings = cds.findings || [];
  const trailCount = (record.interview_trail || cds.interview_trail || []).length;

  return (
    <div className="max-w-[920px]">
      {record.degraded && <DegradedNotice reason={record.degraded_reason} className="mb-4" />}

      <div className="mb-1 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow mb-2">{cds.title || "Mood MVP — Clinical Decision Support"}</p>
          <p className="text-[12px] text-dim leading-relaxed max-w-[62ch]">
            {cds.disclaimer || "Provisional result — clinician verification required"}
          </p>
        </div>
        <Link
          href={`/doctor/patient/${sessionId}/transcript`}
          className="pill pill-ghost pill-sm"
        >
          Open interview trail ({trailCount})
        </Link>
      </div>

      {cds.direction ? (
        <div className="panelc mt-5 border-clay/40">
          <p className="eyebrow mb-2">{cds.consolidated_formulation?.includes_menstrual_finding ? "Review the formulation" : "Verify the prediction"}</p>
          <p className="text-[13px] text-dim leading-relaxed max-w-[68ch] mb-3">
            {cds.consolidated_formulation?.includes_menstrual_finding ? "Review the provisional formulation and the certainty of each condition’s assessment." : "Karma suspected this diagnosis from the intake. Was the prediction right?"}
          </p>
          <p className="font-serif text-[26px] leading-tight">{cds.direction}</p>
          <p className="text-[13px] text-dim mt-2">
            {cds.consolidated_formulation?.includes_menstrual_finding ? "Separate condition assessments — clinician review required" : cds.assessment_status_label || cds.assessment_status?.replaceAll("_", " ")}
          </p>
          <p className="text-[12px] text-faint mt-1 mb-4">
            {cds.consolidated_formulation?.includes_menstrual_finding ? "Provisional formulation" : "Predicted result"}
            {cds.confidence ? ` · ${cds.confidence}` : ""}
          </p>
          {saved?.decision === "confirm" ? (
            <p className="text-[13px] text-green mb-3">
              You confirmed this prediction was right
              {saved.final_diagnosis ? ` · ${saved.final_diagnosis}` : ""}.
            </p>
          ) : saved ? (
            <p className="text-[13px] text-dim mb-3">
              You recorded that this prediction was not right
              {saved.final_diagnosis ? ` · ${saved.final_diagnosis}` : ""}
              {saved.comment ? `. ${saved.comment}` : "."}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="pill pill-lime h-11 px-5"
              disabled={saving}
              onClick={approvePredicted}
            >
              {saving ? "Saving…" : "Approve suspected diagnosis"}
            </button>
            <button
              type="button"
              className={`pill h-11 px-5 ${verifyOpen ? "pill-lime" : "pill-ghost"}`}
              disabled={saving}
              onClick={() => {
                setVerifyOpen(true);
                setSaveError("");
              }}
            >
              Prediction was not right
            </button>
          </div>
          {verifyOpen ? (
            <div className="mt-4 pt-4 border-t border-line">
              <label className="block mb-3">
                <span className="eyebrow mb-1.5 block">Correct diagnosis</span>
                <input
                  className="w-full bg-transparent border border-line rounded-md px-3 py-2 text-[13px]"
                  value={verifyDx}
                  onChange={(e) => setVerifyDx(e.target.value)}
                  placeholder="What should this be instead?"
                />
              </label>
              <label className="block mb-3">
                <span className="eyebrow mb-1.5 block">What was off</span>
                <textarea
                  className="w-full bg-transparent border border-line rounded-md px-3 py-2 text-[13px] min-h-[72px]"
                  value={verifyReason}
                  onChange={(e) => setVerifyReason(e.target.value)}
                  placeholder="Required — say why the prediction was not right"
                />
              </label>
              <button
                type="button"
                className="pill pill-lime pill-sm"
                disabled={saving || !verifyReason.trim()}
                onClick={saveCorrection}
              >
                {saving ? "Saving…" : "Save correction"}
              </button>
            </div>
          ) : null}
          {saveError ? <p className="text-[12px] text-[#FF8875] mt-3">{saveError}</p> : null}
        </div>
      ) : null}

      <Section eyebrow="At a glance">
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-x-4 gap-y-3">
          <SnapCell label="Mood" value={snap.mood} />
          <SnapCell label="Duration" value={snap.duration} />
          <SnapCell
            label="Domains"
            value={
              snap.domains_present != null
                ? `${snap.domains_present} / ${snap.domains_total || 9}`
                : "—"
            }
          />
          <SnapCell label="Function" value={snap.function} />
          <SnapCell label="Bipolar gate" value={snap.bipolar_gate} />
          <SnapCell label="Safety" value={snap.safety} />
        </div>
        <p className="text-[11px] text-faint mt-3">
          {cds.answered_count ?? "—"} of {cds.required_count ?? "—"} route items answered
          {cds.completeness_pct != null ? ` · ${cds.completeness_pct}% covered` : ""}
        </p>
      </Section>

      {cds.pmdd_assessment?.applicable && cds.consolidated_formulation ? (
        <Section eyebrow="Consolidated formulation">
          <p className="font-serif text-[22px] leading-tight">{cds.consolidated_formulation.summary}</p>
          <p className="text-[12px] text-dim mt-2">{cds.consolidated_formulation.selection_reason}</p>
          <ul className="mt-3 space-y-2">
            {cds.consolidated_formulation.assessments.map(item => <li key={item.id} className="text-[12px] text-dim">
              <span className="text-fg">{item.label}</span> · {item.status.toLowerCase().replaceAll("_", " ")}
            </li>)}
          </ul>
          <p className="text-[12px] text-dim mt-3">Each assessment retains its own evidence, uncertainty and exclusions. Interview completion does not establish a diagnosis.</p>
        </Section>
      ) : null}

      <Section eyebrow="Current state">
        <p className="font-serif text-[22px] leading-tight">{cds.current_state}</p>
      </Section>

      <Section eyebrow="Provisional clinical direction">
        <h2 className="font-serif text-[28px] leading-[1.1] mb-2">{cds.direction}</h2>
        <p className="text-[13px] text-dim mb-2">{cds.consolidated_formulation?.includes_menstrual_finding ? "Separate condition assessments — clinician review required" : cds.assessment_status_label || cds.assessment_status?.replaceAll("_", " ")}</p>
        <p className="text-[12px] text-dim">
          Confidence: {cds.confidence}
          {cds.completeness_pct != null ? ` · ${cds.completeness_pct}% route covered` : ""}
        </p>
        {cds.engine_result && cds.engine_result !== cds.direction ? (
          <p className="text-[11px] text-faint mt-2">Engine result: {cds.engine_result}</p>
        ) : null}
      </Section>

      {cds.ai_rationale && Number(cds.completeness_pct) >= 100 ? (
        <Section eyebrow={cds.ai_rationale.source === "fallback" ? "Clinical reasoning" : "AI-assisted clinical rationale"}>
          <p className="font-serif text-[18px] leading-snug mb-3">
            {cds.ai_rationale.headline || "Why this provisional result"}
          </p>
          {cds.ai_rationale.lead ? (
            <p className="text-[13.5px] text-fg leading-relaxed max-w-[68ch] mb-4">
              {cds.ai_rationale.lead}
            </p>
          ) : null}
          {Array.isArray(cds.ai_rationale.sections) && cds.ai_rationale.sections.length > 0 ? (
            <div className="flex flex-col gap-4 max-w-[68ch]">
              {cds.ai_rationale.sections.map((sec, i) => (
                <div key={`rationale-sec-${i}`}>
                  {sec?.title ? (
                    <p className="font-mono text-[9px] tracking-[0.12em] uppercase text-faint mb-1.5">
                      {sec.title}
                    </p>
                  ) : null}
                  <p className="text-[13px] text-dim leading-relaxed">{sec?.body}</p>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-[13px] text-dim leading-relaxed max-w-[68ch] whitespace-pre-wrap">
              {cds.ai_rationale.summary}
            </p>
          )}
          {Array.isArray(cds.ai_rationale.key_factors) &&
          cds.ai_rationale.key_factors.length > 0 ? (
            <div className="mt-5">
              <p className="font-mono text-[9px] tracking-[0.12em] uppercase text-faint mb-2">
                Decisive factors
              </p>
              <ul className="flex flex-col gap-2">
                {cds.ai_rationale.key_factors.map((factor, i) => (
                  <li
                    key={`factor-${i}`}
                    className="text-[13px] leading-snug text-dim pl-3 border-l border-line"
                  >
                    {factor}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {Array.isArray(cds.ai_rationale.still_missing) &&
          cds.ai_rationale.still_missing.length > 0 ? (
            <div className="mt-5">
              <p className="font-mono text-[9px] tracking-[0.12em] uppercase text-faint mb-2">
                What is still missing
              </p>
              <ul className="flex flex-col gap-2">
                {cds.ai_rationale.still_missing.map((gap, i) => (
                  <li
                    key={`missing-${i}`}
                    className="text-[13px] leading-snug text-dim pl-3 border-l border-line"
                  >
                    {gap}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {Array.isArray(cds.ai_rationale.caveats) && cds.ai_rationale.caveats.length > 0 ? (
            <div className="mt-5">
              <p className="font-mono text-[9px] tracking-[0.12em] uppercase text-faint mb-2">
                Clinical caveats
              </p>
              <ul className="flex flex-col gap-2">
                {cds.ai_rationale.caveats.map((caveat, i) => (
                  <li key={`caveat-${i}`} className="text-[12px] leading-snug text-faint">
                    {caveat}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <p className="text-[11px] text-faint mt-5">
            {cds.ai_rationale.source === "fallback"
              ? "Deterministic rule-engine explanation."
              : "AI paraphrase checked against structured rule-engine findings."}
            {" "}Provisional screening result; clinician verification required.
          </p>
        </Section>
      ) : null}

      {cds.pdd_assessment && cds.pdd_assessment.status !== "not_assessed" ? (
        <Section eyebrow="PDD assessment and review">
          <p className="text-[13px] text-fg">{cds.pdd_assessment.status.replaceAll("_", " ")}</p>
          <p className="text-[12px] text-dim mt-2">Interview {cds.pdd_assessment.interview_complete ? "complete" : "in progress"} · clinician review pending. Interview completion does not establish a diagnosis.</p>
          <ul className="space-y-2 mt-3">{cds.pdd_assessment.criteria.map(row => <li key={row.id} className="text-[12px] text-dim"><span className="text-fg">{row.label}: {row.state.replaceAll("_", " ")}</span>{row.review_note ? <p>{row.review_note}</p> : null}</li>)}</ul>
          <p className="text-[12px] text-dim mt-3">Deferred and not assessed: {(cds.pdd_assessment.deferred_assessments || []).map(finding => finding.id.replaceAll("_", " ")).join(", ")}.</p>
          {cds.pdd_assessment.missing_information.map(text => <p key={text} className="text-[12px] text-dim mt-2">Review needed: {text}</p>)}
          {cds.pdd_assessment.alternative_routes.map(row => <p key={row.pathway} className="text-[12px] text-dim mt-2">{row.pathway}: {row.reason}</p>)}
        </Section>
      ) : null}
      {cds.adjustment_assessment && cds.adjustment_assessment.status !== "not_assessed" ? (
        <Section eyebrow="Stressor-related explanation">
          <p className="text-[13px] text-fg">{cds.adjustment_assessment.status.replaceAll("_", " ")}</p>
          <p className="text-[12px] text-dim mt-2">Onset: {cds.adjustment_assessment.onset.replaceAll("_", " ")} · continuation: {cds.adjustment_assessment.continuation.replaceAll("_", " ")}. {cds.adjustment_assessment.route_ready ? "Clinician determination saved." : "Competing explanations and grief/trauma context require clinical review."}</p>
          {cds.adjustment_assessment.evidence.map(row => <p key={row.question_id} className="text-[12px] text-dim mt-2">{row.question_id}{row.stale ? " · earlier evidence; review required" : ""}: “{row.quote}”</p>)}
          {cds.adjustment_assessment.missing_information.map(text => <p key={text} className="text-[12px] text-dim mt-2">{text}</p>)}
          {cds.adjustment_assessment.review ? <p className="text-[12px] text-dim mt-2">{cds.adjustment_assessment.review.decision} · {cds.adjustment_assessment.review.clinician_name || cds.adjustment_assessment.review.clinician_id}{cds.adjustment_assessment.review.stale ? " · evidence changed; review required" : ""} · {cds.adjustment_assessment.review.rationale}</p> : null}
          {viewRole === "clinician" && cds.adjustment_assessment.evidence_hash && cds.adjustment_assessment.no_better_explanation !== "not_assessed" ? (
            <div className="mt-3 space-y-3">
              <label className="block text-[12px]">Adjustment determination<select aria-label="Adjustment determination" className="input w-full" value={causeDraft.adjustment?.decision || ""} onChange={e=>setCauseDraft(d=>({...d,adjustment:{...d.adjustment,decision:e.target.value}}))}>
                <option value="">Select determination</option><option value="SUPPORTED">Clinically supported</option><option value="NOT_SUPPORTED">Not supported</option><option value="DEFER">Further assessment needed</option>
              </select></label>
              {causeDraft.adjustment?.decision === "SUPPORTED" ? <>
                <label className="block text-[12px]">Identifiable stressor<input className="input w-full" maxLength={2000} value={causeDraft.adjustment?.stressor_description ?? cds.adjustment_assessment.stressor_description ?? ""} onChange={e=>setCauseDraft(d=>({...d,adjustment:{...d.adjustment,stressor_description:e.target.value}}))} /></label>
                {[['onset','Symptoms began within three months of stressor onset'],['continuation','Ongoing consequences or post-stressor persistence are compatible']].map(([key,label])=><label className="block text-[12px]" key={key}>{label}<select className="input w-full" value={causeDraft.adjustment?.[key] ?? cds.adjustment_assessment[key]} onChange={e=>setCauseDraft(d=>({...d,adjustment:{...d.adjustment,[key]:e.target.value}}))}><option value="unresolved">Unresolved</option><option value="met">Clinically established</option><option value="not_met">Not supported</option></select></label>)}
                <label className="block text-[12px]">Duration of this stress-related reaction<input className="input w-full" maxLength={2000} placeholder="Timeline established during your review" value={causeDraft.adjustment?.reaction_duration || ""} onChange={e=>setCauseDraft(d=>({...d,adjustment:{...d.adjustment,reaction_duration:e.target.value}}))} /></label>
                <label className="block text-[12px]">Does this represent a chronic reaction?<select className="input w-full" value={causeDraft.adjustment?.chronic_choice || ""} onChange={e=>setCauseDraft(d=>({...d,adjustment:{...d.adjustment,chronic_choice:e.target.value}}))}><option value="">Select finding</option><option value="YES">Yes</option><option value="NO">No</option></select></label>
                {[['clinically_significant_reaction','I assessed significant impairment or disproportionate distress in its cultural and situational context.'],['no_better_explanation','No other disorder better explains this reaction.'],['not_exacerbation','This is not merely worsening of a pre-existing disorder.'],['grief_trauma_reviewed','I reviewed normal bereavement, prolonged grief and relevant trauma-related explanations.']].map(([key,label])=><label key={key} className="block text-[12px]"><input type="checkbox" checked={!!causeDraft.adjustment?.[key]} onChange={e=>setCauseDraft(d=>({...d,adjustment:{...d.adjustment,[key]:e.target.checked}}))} /> {label}</label>)}
              </> : null}
              <textarea aria-label="Adjustment clinical rationale" className="input w-full" maxLength={2000} placeholder="Clinical rationale, clarified dates and any corrections to reported timing" value={causeDraft.adjustment?.rationale || ""} onChange={e=>setCauseDraft(d=>({...d,adjustment:{...d.adjustment,rationale:e.target.value}}))} />
              <button className="pill pill-ghost pill-sm" type="button" disabled={!!causeBusy} onClick={saveAdjustment}>{causeBusy === "adjustment" ? "Saving…" : "Save adjustment review"}</button>
              {causeErrorScope === "adjustment" && causeError ? <p role="alert" className="text-[12px] text-clay">{causeError}</p> : null}
            </div>
          ) : null}
        </Section>
      ) : null}
      {cds.chronic_mood && (cds.chronic_mood.evidence?.length > 0 || cds.chronic_mood.missing_information?.length > 0) ? (
        <Section eyebrow="Chronic mood pattern">
          <p className="text-[13px] text-fg">
            Most of the day, more days than not: {cds.chronic_mood.status.replaceAll("_", " ")}
          </p>
          <p className="text-[12px] text-dim mt-2">
            Mood assessed: {cds.chronic_mood.mood_scope === "depressed_or_irritable" ? "depressed or persistently irritable (child/adolescent)" : "depressed mood"}.
          </p>
          {cds.chronic_mood.evidence?.map(item => item.quote ? (
            <p key={item.question_id} className="text-[13px] text-fg mt-2">Patient evidence: “{item.quote}”</p>
          ) : null)}
          {cds.chronic_mood.duration && cds.chronic_mood.duration.status !== "not_assessed" ? (
            <div className="mt-3 border-t border-line pt-3">
              <p className="text-[13px] text-fg">Chronic duration: {cds.chronic_mood.duration.status.replaceAll("_", " ")}</p>
              {cds.chronic_mood.duration.required_years ? <p className="text-[12px] text-dim mt-1">Required duration at age {cds.chronic_mood.duration.age_years}: at least {cds.chronic_mood.duration.required_years} {cds.chronic_mood.duration.required_years === 1 ? "year" : "years"}.</p> : null}
              {cds.chronic_mood.duration.reported_timeline ? <p className="text-[13px] text-fg mt-1">Reported timeline ({cds.chronic_mood.duration.source_question_id}): “{cds.chronic_mood.duration.reported_timeline}”</p> : null}
            </div>
          ) : null}
          {cds.chronic_mood.associated_features?.applicable ? (
            <div className="mt-3 border-t border-line pt-3">
              <p className="text-[13px] text-fg">Chronic associated features: {cds.chronic_mood.associated_features.confirmed_count} / 6 confirmed · at least 2 required · {cds.chronic_mood.associated_features.status.replaceAll("_", " ")}</p>
              <ul className="mt-2 space-y-2">
                {cds.chronic_mood.associated_features.domains.map(item => <li key={item.id} className="text-[12px] text-dim"><span className="text-fg">{item.label}: {item.state.replaceAll("_", " ")}</span>{item.stale ? " · earlier chronic period changed; review required" : ""}{item.evidence ? <p>“{item.evidence}” · {item.question_id}</p> : null}</li>)}
              </ul>
            </div>
          ) : null}
          {cds.chronic_mood.persistence?.applicable ? (
            <div className="mt-3 border-t border-line pt-3">
              <p className="text-[13px] text-fg">Longest fully symptom-free interval: {cds.chronic_mood.persistence.status.replaceAll("_", " ")}</p>
              <p className="text-[12px] text-dim mt-1">Requirement: no interval longer than two months during the assessed chronic span. Exactly two months is allowed.</p>
              {cds.chronic_mood.persistence.evidence.map((item, index) => <p key={`${item.question_id}-${index}`} className="text-[12px] text-dim mt-2">“{item.gap_quote}” · {item.question_id}</p>)}
              {cds.chronic_mood.persistence.stale_followup ? <p className="text-[12px] text-dim mt-2">Earlier chronic evidence changed; the previous interval answer needs reassessment.</p> : null}
              {cds.chronic_mood.persistence.review_note ? <p className="text-[12px] text-fg mt-2">{cds.chronic_mood.persistence.review_note}</p> : null}
            </div>
          ) : null}
          {cds.chronic_mood.impact?.applicable ? (
            <div className="mt-3 border-t border-line pt-3">
              <p className="text-[13px] text-fg">Distress or impairment from the chronic pattern: {cds.chronic_mood.impact.status.replaceAll("_", " ")}</p>
              <p className="text-[12px] text-dim mt-1">Significant distress or impaired daily functioning attributable to the longer-term mood symptoms supports this criterion.</p>
              <ul className="mt-2 space-y-2">
                {cds.chronic_mood.impact.findings.map(item => <li key={item.id} className="text-[12px] text-dim"><span className="text-fg">{item.id === "functioning" ? "Functional impairment" : "Significant emotional distress"}: {item.state.replaceAll("_", " ")}</span>{item.value ? ` · ${item.value.toLowerCase().replaceAll("_", " ")}` : ""}{item.stale ? " · earlier chronic evidence changed; review required" : ""}{item.evidence ? <p>“{item.evidence}” · {item.question_id}</p> : null}</li>)}
              </ul>
            </div>
          ) : null}
          {cds.chronic_mood.course_assessment?.applicable ? (
            <div className="mt-3 border-t border-line pt-3">
              <p className="text-[13px] text-fg">Chronic-pattern MDE course: {cds.chronic_mood.course_assessment.label}</p>
              <p className="text-[12px] text-dim mt-1">Status: {cds.chronic_mood.course_assessment.status.replaceAll("_", " ")} · review window {cds.chronic_mood.course_assessment.review_window.start || "unclear"} to {cds.chronic_mood.course_assessment.review_window.end || "unclear"}</p>
              <p className="text-[12px] text-dim mt-1">Existing current-MDE assessment: {cds.chronic_mood.course_assessment.current_mde.state.replaceAll("_", " ")}. A historical assessed episode does not establish a current episode.</p>
              {cds.chronic_mood.course_assessment.evidence.map(item => <p key={item.question_id} className="text-[12px] text-dim mt-2">“{item.quote}” · {item.question_id}</p>)}
              {cds.chronic_mood.course_assessment.history_evidence.length ? <p className="text-[12px] text-dim mt-2">Existing episode history: {cds.chronic_mood.course_assessment.history_evidence.map(item => `${item.question_id}: ${item.value}`).join("; ")}. Lifetime counts and shortest recovery intervals do not establish timing within this two-year window.</p> : null}
              {cds.chronic_mood.course_assessment.stale ? <p className="text-[12px] text-dim mt-2">Course evidence changed; re-review is required.</p> : null}
              <p className="text-[12px] text-dim mt-2">Course history remains provisional and does not establish a PDD diagnosis or change the primary mood assessment.</p>
            </div>
          ) : null}
          {cds.chronic_mood.missing_information?.map(item => <p key={item} className="text-[12px] text-dim mt-2">{item}</p>)}
          <p className="text-[12px] text-dim mt-2">{cds.chronic_mood.scope} Clinician validation required.</p>
        </Section>
      ) : null}

      {cds.menstrual_symptoms?.applicable ? (
        <Section eyebrow="Premenstrual symptom domains">
          <p className="text-[13px] text-fg">{cds.menstrual_symptoms.confirmed_count} qualifying domains · {cds.menstrual_symptoms.core_count} core affective domains</p>
          <p className="text-[12px] text-dim mt-2">Symptom threshold: {cds.menstrual_symptoms.status.replaceAll("_", " ")}. Requires at least five domains, including at least one core affective domain. These findings alone do not establish PMDD.</p>
          <ul className="mt-3 space-y-3">
            {cds.menstrual_symptoms.domains.map(item => <li key={item.id} className="text-[12px] text-dim">
              <span className="text-fg">{item.label}: {item.state.replaceAll("_", " ")}{item.core ? " · core" : ""}</span>
              {item.stale ? <p>Earlier menstrual context changed; clarification required.</p> : null}
              {item.evidence.map((source, index) => source.evidence ? <p key={`${source.question_id}-${index}`}>“{source.evidence}” · {source.question_id}</p> : null)}
            </li>)}
          </ul>
          {cds.menstrual_symptoms.conflicts.length ? <p className="text-[12px] text-fg mt-3">Clarify conflicting symptom or postmenstrual timing evidence: {cds.menstrual_symptoms.conflicts.join(", ")}</p> : null}
        </Section>
      ) : null}

      {cds.menstrual_impact?.applicable ? (
        <Section eyebrow="Premenstrual distress and interference">
          <p className="text-[13px] text-fg">Criterion: {cds.menstrual_impact.status.replaceAll("_", " ")}</p>
          <p className="text-[12px] text-dim mt-2">Requires significant emotional distress or significant interference attributable to the premenstrual symptoms. Noticeable difficulties without significant interference and mild distress do not establish this finding.</p>
          <ul className="mt-3 space-y-3">
            {cds.menstrual_impact.findings.map(item => <li key={item.id} className="text-[12px] text-dim">
              <span className="text-fg">{item.label}: {item.state.replaceAll("_", " ")}</span>
              {item.stale ? <p>Earlier menstrual context changed; clarify attribution.</p> : null}
              {item.conflict ? <p>Conflicting evidence requires clarification.</p> : null}
              {item.sources.map((source, index) => source.evidence ? <p key={`${source.question_id}-${index}`}>“{source.evidence}” · {source.question_id}</p> : null)}
            </li>)}
          </ul>
          <p className="text-[12px] text-dim mt-3">Episode and longer-term impact are assessed separately. This finding alone does not establish PMDD.</p>
        </Section>
      ) : null}

      {cds.pmdd_assessment?.applicable ? (
        <Section eyebrow="PMDD assessment">
          <p className="text-[13px] text-fg">{cds.pmdd_assessment.label}</p>
          <p className="text-[12px] text-dim mt-2">{cds.pmdd_assessment.symptom_count} qualifying symptom domains · {cds.pmdd_assessment.core_symptom_count} core affective domains</p>
          <p className="text-[12px] text-dim mt-2">Interview {cds.pmdd_assessment.interview_complete ? "complete" : "in progress"} · diagnostic confirmation pending · clinician review {cds.pmdd_assessment.clinician_review_status}</p>
          <p className="text-[12px] text-dim mt-2">Prospective confirmation is not assessed. No reviewed symptomatic cycle count is available.</p>
          <ul className="mt-3 space-y-3">
            {cds.pmdd_assessment.criteria.map(row => <li key={row.id} className="text-[12px] text-dim">
              <span className="text-fg">{row.label}: {row.state.replaceAll("_", " ")}</span>
              {row.reason ? <p>{row.reason}</p> : null}
              {row.evidence.map((source,index) => source.quote ? <p key={`${source.question_id}-${index}`}>“{source.quote}” · {source.question_id}{source.stale ? " · earlier evidence; review" : ""}</p> : null)}
            </li>)}
          </ul>
          {cds.pmdd_assessment.missing_information.map(text => <p key={text} className="text-[12px] text-dim mt-2">Review needed: {text}</p>)}
          {cds.pmdd_assessment.alternative_routes.map((route,index) => <p key={`${route.pathway}-${index}`} className="text-[12px] text-dim mt-2">{route.reason}</p>)}
          {cds.pmdd_assessment.next_step ? <p className="text-[12px] text-fg mt-3">{cds.pmdd_assessment.next_step}</p> : null}
        </Section>
      ) : null}

      {cds.menstrual_differentiation?.applicable ? (
        <Section eyebrow="Menstrual relationship and existing assessments">
          <p className="text-[13px] text-fg">Review direction: {cds.menstrual_differentiation.status.replaceAll("_", " ")}</p>
          <p className="text-[12px] text-dim mt-2">Existing mood criteria and exclusions are retained. Outside-window symptoms alone do not establish PME or an underlying diagnosis.</p>
          <ul className="mt-3 space-y-3">
            {cds.menstrual_differentiation.symptom_comparisons.map(item => <li key={item.id} className="text-[12px] text-dim">
              <span className="text-fg">{item.label}: {item.value.toLowerCase().replaceAll("_", " ")}</span>
              {item.conflict || item.stale ? <p>Conflicting or changed evidence requires clarification.</p> : null}
              {item.sources.map((source,index) => source.evidence ? <p key={`${source.question_id}-${index}`}>“{source.evidence}” · {source.question_id}</p> : null)}
            </li>)}
            {cds.menstrual_differentiation.period_relations.map(item => <li key={item.id} className="text-[12px] text-dim">
              <span className="text-fg">Assessed {item.id} period: {item.value.toLowerCase().replaceAll("_", " ")}</span>
              {item.sources.map((source,index) => source.evidence ? <p key={`${source.question_id}-${index}`}>“{source.evidence}” · {source.question_id}</p> : null)}
            </li>)}
          </ul>
          {cds.menstrual_differentiation.routes.map(route => <p key={route.pathway} className="text-[12px] text-dim mt-3">{route.reason}</p>)}
          <p className="text-[12px] text-dim mt-3">These comparisons do not establish PMDD or a new underlying diagnosis. Clinician validation remains required.</p>
        </Section>
      ) : null}

      <Section eyebrow="Depressive symptom domains">
        <p className="text-[12px] text-dim mb-2">
          Assessed period: {(cds.episode_context?.depression_timing || "not assessed").replaceAll("_", " ")}
        </p>
        <p className="text-[12px] text-dim mb-3">
          Result:{" "}
          <span className={cds.mde?.met ? "text-green" : "text-dim"}>
            {cds.mde?.result_label || (cds.mde?.met ? "MDE screen criteria met" : "MDE not established")}
          </span>
          {cds.mde?.domain_count != null ? ` · ${cds.mde.domain_count} / 9 domains` : ""}
        </p>
        {cds.depressive_period_explanation ? <p className="text-[13px] text-fg mb-4">{cds.depressive_period_explanation}</p> : null}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 mb-4">
          {domains.map((d) => (
            <div
              key={d.id}
              className={`rounded-md border px-3 py-2.5 ${evidencePresentation(d.status).domainTone}`}
            >
              <div className="flex items-center justify-between gap-2 mb-1">
                <p className="text-[12px] leading-snug text-fg">{d.label}</p>
                <span className="font-mono text-[9px] uppercase tracking-wider shrink-0">
                  {evidencePresentation(d.status).label}
                </span>
              </div>
              {d.quotes?.[0] ? (
                <p className="text-[11px] text-dim leading-relaxed line-clamp-2">
                  &ldquo;{d.quotes[0]}&rdquo;
                </p>
              ) : (
                <p className="text-[11px] text-faint">
                  {(d.question_ids || []).join(", ") || "not asked"}
                </p>
              )}
            </div>
          ))}
        </div>
        <StatusList items={cds.mde?.items} />
      </Section>

      {cds.depressive_details && Object.values(cds.depressive_details).some(group => group.presence === "PRESENT" || group.findings.energy_direction?.value || group.conflicts.length) ? (
        <Section eyebrow="Energy, sleep, appetite and weight details">
          {Object.entries(cds.depressive_details).filter(([, group]) => group.presence === "PRESENT" || group.findings.energy_direction?.value || group.conflicts.length).map(([qid, group]) => (
            <div key={qid} className="mb-3">
              <p className="text-[12px] text-dim">{qid} · Assessed depressive period</p>
              {Object.entries(group.findings).map(([field, finding]) => (
                <p key={field} className="text-[12px] text-dim mt-1">
                  {field.replaceAll("_", " ")}: {finding.conflict ? "Conflicting evidence" : finding.value == null ? "Unresolved" : String(finding.value).replaceAll("_", " ")}
                  {finding.evidence.map((source, index) => <span key={index}> · {source.question_id}: “{source.evidence}”</span>)}
                </p>
              ))}
            </div>
          ))}
        </Section>
      ) : null}

      {!cds.remission_assessments && cds.remission_assessment?.applicable ? (
        <Section eyebrow="Bipolar I · remission assessment">
          <p className="text-[13px] text-fg">Assessed manic episode: {cds.assessed_activation_episode?.temporal_status}. Remission: {cds.remission_assessment.remission || "not yet determined"}.</p>
          <p className="text-[12px] text-dim mt-2">A past episode ending does not establish current recovery. Assess current full-episode absence, residual symptoms and duration before determining remission.</p>
          {(cds.remission_assessment.evidence || []).map(item => <p key={item.question_id} className="text-[12px] text-dim mt-2">{item.question_id}: {item.stale ? "Retained previous answer; clarify current duration" : String(item.value)} · “{item.evidence}”</p>)}
          {(cds.remission_assessment.missing_information || []).map(text => <p key={text} className="text-[12px] text-dim mt-2">{text}</p>)}
          {cds.remission_assessment.review ? <p className="text-[12px] mt-2">Clinical determination: {cds.remission_assessment.review.decision} · {cds.remission_assessment.review.rationale}{cds.remission_assessment.review.stale ? " · Evidence changed; re-review required" : ""}</p> : null}
          {viewRole === "clinician" ? <div className="flex flex-col gap-2 mt-3">
            <select aria-label="Remission determination" className="input" value={causeDraft.remission?.decision || ""} onChange={e => setCauseDraft(d => ({...d, remission: {...d.remission, decision: e.target.value}}))}>
              <option value="">Choose a clinical determination</option><option value="PARTIAL">Partial remission</option><option value="FULL">Full remission</option><option value="NOT_IN_REMISSION">Not in remission / assess current episode</option><option value="UNRESOLVED">Unresolved</option>
            </select>
            <label className="text-[12px]"><input type="checkbox" checked={!!causeDraft.remission?.current_full_episode_absent} onChange={e => setCauseDraft(d => ({...d, remission: {...d.remission, current_full_episode_absent: e.target.checked}}))} /> I clinically assessed that no current full manic, hypomanic or depressive episode is present.</label>
            <label className="text-[12px]"><input type="checkbox" checked={!!causeDraft.remission?.residual_symptoms_absent} onChange={e => setCauseDraft(d => ({...d, remission: {...d.remission, residual_symptoms_absent: e.target.checked}}))} /> No significant residual symptoms (required for full remission).</label>
            <textarea className="input" aria-label="Remission clinical rationale" placeholder="Clinical criteria, duration evidence and rationale" value={causeDraft.remission?.rationale || ""} onChange={e => setCauseDraft(d => ({...d, remission: {...d.remission, rationale: e.target.value}}))} />
            <button type="button" className="pill pill-ghost pill-sm self-start" disabled={!!causeBusy} onClick={saveRemission}>{causeBusy === "remission" ? "Saving…" : "Save remission determination"}</button>
            {causeError && causeErrorScope === "remission" ? <p role="alert" className="text-[12px]">{causeError}</p> : null}
          </div> : null}
        </Section>
      ) : null}

      {(cds.remission_assessments || []).map(finding => <Section key={finding.target_disorder} eyebrow={`${finding.target_disorder} · remission assessment`}>
        <RemissionReview key={`${finding.target_disorder}:${finding.evidence_hash}:${finding.review?.reviewed_at || ""}`} finding={finding} sessionId={sessionId} viewRole={viewRole} onSaved={reload} />
      </Section>)}

      {cds.context_specifiers ? Object.entries(cds.context_specifiers).filter(([, finding]) => !["not_applicable", "deferred"].includes(finding.status)).map(([specifier, finding]) => (
        <Section key={specifier} eyebrow={specifier === "seasonal_pattern" ? "Seasonal pattern" : "Pregnancy / postpartum onset"}>
          <p className="text-[13px] text-fg">{finding.status.replaceAll("_", " ")} · {finding.target_disorder || "MDD"} · {finding.episode_scope === "longitudinal" ? "Longitudinal episode pattern" : finding.episode_scope === "assessed_activation" ? `${finding.temporal_status.replaceAll("_", " ")} assessed ${finding.episode_type} episode` : finding.episode_scope === "assessed_depression" ? `${finding.temporal_status.replaceAll("_", " ")} assessed depressive episode` : "Episode not yet identified"}</p>
          <p className="text-[12px] text-dim mt-2">Screening answers require clinical assessment before a specifier is established.</p>
          {[...(finding.evidence || []), ...(finding.episode_history_evidence || [])].map(item => (
            <p key={item.question_id} className="text-[12px] text-dim mt-2">{item.question_id}: {String(item.value ?? "unresolved").replaceAll("_", " ")}{item.evidence ? ` · “${item.evidence}”` : ""}</p>
          ))}
          {finding.review ? <p className="text-[12px] text-dim mt-2">Clinical determination by {finding.review.clinician_name || finding.review.clinician_id}: {finding.review.decision} · {finding.review.rationale}{finding.review.stale ? " · Evidence changed; re-review required" : ""}</p> : null}
          {finding.requires_structured_findings && finding.review?.valid ? <details className="text-[12px] text-dim mt-2"><summary>Recorded clinical findings</summary>
            <ClinicalReviewFields readOnly fields={finding.review_fields} values={finding.review.findings} />
          </details> : null}
          {finding.effective_onset_timing ? <p className="text-[12px] text-dim mt-2">Recorded onset: {finding.effective_onset_phase?.replaceAll("_", " ")} · {finding.effective_onset_timing}</p> : null}
          {(finding.missing_information || []).map(text => <p key={text} className="text-[12px] text-dim mt-2">{text}</p>)}
          {viewRole === "clinician" ? (
            <div className="flex flex-col gap-2 mt-3">
              {finding.requires_structured_findings ? <ClinicalReviewFields fields={finding.review_fields}
                values={causeDraft[specifier]?.findings ?? finding.review?.findings ?? finding.suggested_findings ?? {}}
                onChange={(key, value) => setCauseDraft(prev => ({ ...prev, [specifier]: { ...prev[specifier], findings: {
                  ...(prev[specifier]?.findings ?? finding.review?.findings ?? finding.suggested_findings ?? {}), [key]: value } } }))} /> : null}
              <label className="text-[12px] text-dim">Clinical determination
                <select className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg" value={causeDraft[specifier]?.decision || ""}
                  onChange={e => setCauseDraft(prev => ({ ...prev, [specifier]: { ...prev[specifier], decision: e.target.value } }))}>
                  <option value="">Select determination</option><option value="CONFIRM">Clinically supported</option><option value="NOT_SUPPORTED">Not supported</option><option value="DEFER">Further assessment needed</option>
                </select>
              </label>
              {specifier === "peripartum_onset" && causeDraft[specifier]?.decision === "CONFIRM" ? (
                <>
                  <label className="text-[12px] text-dim">Clinician-established onset phase
                    <select className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg" value={onsetValue(finding, causeDraft[specifier], "onset_phase")}
                      onChange={e => setCauseDraft(prev => ({ ...prev, [specifier]: { ...prev[specifier], onset_phase: e.target.value,
                        ...(finding.requires_structured_findings ? { onset_interval: "", onset_unit: "" } : {}) } }))}>
                      <option value="">Select phase</option><option value="PREGNANCY">During pregnancy</option><option value="POSTPARTUM">After delivery</option>
                    </select>
                  </label>
                  <label className="text-[12px] text-dim">Pregnancy stage or interval from delivery to onset
                    <input type="number" min="0" step="any" className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg" value={onsetValue(finding, causeDraft[specifier], "onset_interval")}
                      onChange={e => setCauseDraft(prev => ({ ...prev, [specifier]: { ...prev[specifier], onset_interval: e.target.value } }))} />
                    <select aria-label="Onset interval unit" className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg" value={onsetValue(finding, causeDraft[specifier], "onset_unit")}
                      onChange={e => setCauseDraft(prev => ({ ...prev, [specifier]: { ...prev[specifier], onset_unit: e.target.value } }))}>
                      <option value="">Select unit</option><option value="DAYS">Days</option><option value="WEEKS">Weeks</option>
                      {!finding.requires_structured_findings || onsetValue(finding, causeDraft[specifier], "onset_phase") !== "POSTPARTUM" ? <option value="MONTHS">Months</option> : null}
                      {onsetValue(finding, causeDraft[specifier], "onset_phase") === "PREGNANCY" ? <option value="TRIMESTER">Trimester</option> : null}
                    </select>
                  </label>
                </>
              ) : null}
              <label className="text-[12px] text-dim">Clinical evidence and rationale
                <textarea maxLength={2000} className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg" value={causeDraft[specifier]?.rationale || ""}
                  onChange={e => setCauseDraft(prev => ({ ...prev, [specifier]: { ...prev[specifier], rationale: e.target.value } }))} />
              </label>
              <button type="button" className="pill pill-ghost pill-sm self-start" disabled={!!causeBusy} onClick={() => saveContextSpecifier(specifier, finding)}>{causeBusy === specifier ? "Saving…" : "Save clinical determination"}</button>
              {causeError && causeErrorScope === specifier ? <p role="alert" className="text-[12px] text-clay">{causeError}</p> : null}
            </div>
          ) : null}
        </Section>
      )) : null}

      {cds.course_assessment?.applicable ? (
        <Section eyebrow="Depressive episode course">
          <p className="text-[12px] text-dim">
            {cds.course === "single_episode" ? "Single episode" : cds.course === "recurrent" ? "Recurrent episodes" : "Course not yet determined"}
            {" · "}Provisional history, clinician validation required
          </p>
          {cds.course_assessment.reported_qualifying_episode_count != null ? (
            <p className="text-[12px] text-dim mt-2">Reported qualifying episodes, including the assessed episode: {cds.course_assessment.reported_qualifying_episode_count}</p>
          ) : null}
          {(cds.course_assessment.evidence || []).map((item) => (
            <p key={item.question_id} className="text-[12px] text-dim mt-2">
              {item.question_id}: {String(item.value ?? "not assessed").replaceAll("_", " ")}
              {item.quote ? ` — “${item.quote}”` : ""}
            </p>
          ))}
          {(cds.course_assessment.missing_information || []).map((text) => (
            <p key={text} className="text-[12px] text-dim mt-2">{text}</p>
          ))}
        </Section>
      ) : null}

      {cds.activation?.shown ? (
        <Section eyebrow="Assessed activation period">
          <p className="text-[12px] text-dim mb-3">Associated activation symptoms confirmed: {cds.activation.associated_count ?? "not assessed"} / 7.</p>
          <StatusList items={cds.activation?.items} />
          <p className="text-[12px] text-dim mt-3">
            Psychosis during assessed activation: {cds.episode_context?.activation_psychosis || "not assessed"}.
            {" "}Current activation psychosis: {(cds.episode_context?.current_activation_psychosis || "not assessed").replaceAll("_", " ")}.
            {" "}This does not assess psychosis during a different depressive period.
          </p>
          <p className="text-[12px] text-dim mt-2">
            Other activation periods: {cds.episode_context?.other_activation_periods || "not assessed"}.
            {cds.episode_context?.history_review_required ? " Further lifetime history required." : ""}
          </p>
        </Section>
      ) : null}

      {cds.assessment_coverage ? (
        <Section eyebrow="Assessment coverage">
          {[["Core diagnostic questions", cds.assessment_coverage.core], ["Optional specifier questions", cds.assessment_coverage.specifiers], ["Overall interview questions", cds.assessment_coverage.overall]].map(([label, finding]) => (
            <p key={label} className="text-[12px] text-dim mt-2">{label}: {finding.required ? `${finding.answered} / ${finding.required} answered (${finding.percentage}%)` : "Not applicable"}</p>
          ))}
          <p className="text-[12px] text-dim mt-2">Answered questions do not establish diagnostic certainty or replace clinician review.</p>
          {Object.values(cds.specifier_assessments || {}).some(finding => finding.status === "deferred") ? (
            <p className="text-[12px] text-dim mt-2">Deferred / not assessed in this interview: {Object.values(cds.specifier_assessments).filter(finding => finding.status === "deferred").map(finding => finding.id.replaceAll("_", " ")).join(", ")}.</p>
          ) : null}
        </Section>
      ) : null}

      {cds.specifiers?.applicable ? (
        <Section eyebrow="MDD specifier summary">
          <p className="text-[12px] text-dim mb-3">Assessed depressive episode · {cds.specifiers.temporal_status.replaceAll("_", " ")} · Provisional findings for clinician validation</p>
          {cds.specifiers.assessments.map(finding => (
            <div key={finding.id} className="mt-3">
              <p className="text-[13px] text-fg">{finding.label} · {finding.status.replaceAll("_", " ")}</p>
              {finding.evidence_question_ids.length ? <p className="text-[12px] text-dim">Evidence: {finding.evidence_question_ids.join(", ")}</p> : null}
              {finding.missing_information.map(text => <p key={text} className="text-[12px] text-dim mt-1">{text}</p>)}
            </div>
          ))}
        </Section>
      ) : null}

      {cds.mixed_features && cds.mixed_features.status !== "deferred" ? (
        <Section eyebrow="Mixed features">
          <p className="text-[13px] text-fg">
            {cds.mixed_features.status.replaceAll("_", " ")}
            {" · "}{cds.mixed_features.confirmed_count} qualifying opposite-pole symptoms confirmed
          </p>
          <p className="text-[12px] text-dim mt-1">
            {cds.mixed_features.episode_scope?.replaceAll("_", " ") || "Episode unresolved"}
            {cds.episode_classification?.temporal_status === "historical" ? " · Assessed episode is historical" : ""}
            {" · "}Observable change: {cds.mixed_features.observable_change || "not assessed"}
          </p>
          {cds.mixed_features.distinct_activation_history ? (
            <p className="text-[12px] text-dim mt-1">
              Distinct activation outside depression: {cds.mixed_features.distinct_activation_history}
            </p>
          ) : null}
          {(cds.mixed_features.items || []).map((item) => (
            <div key={item.question_id} className="mt-3 pt-3 border-t border-line">
              <p className="text-[12px] text-fg">{item.question}</p>
              <p className="text-[12px] text-dim mt-1">{item.state.replaceAll("_", " ")}</p>
              {item.evidence ? <p className="text-[12px] text-dim mt-1">“{item.evidence}”</p> : null}
            </div>
          ))}
        </Section>
      ) : null}

      {Object.entries(cds.disorder_specifiers || {}).map(([disorder, group]) => (
        <Section key={disorder} eyebrow={`${disorder} · additional findings`}>
          <p className="text-[12px] text-dim">Underlying assessment: {group.diagnosis_status.replaceAll("_", " ")}. These findings do not confirm the underlying diagnosis.</p>
          {group.assessments.map(finding => <div key={finding.id} className="mt-3">
            <p className="text-[13px] text-fg">{finding.label} · {finding.status.replaceAll("_", " ")}</p>
            <p className="text-[12px] text-dim">{(finding.episode_scope || finding.attachment_scope || "Period unresolved").replaceAll("_", " ")}{finding.confirmed_count != null ? ` · ${finding.confirmed_count} qualifying symptoms confirmed.` : " · Clinician assessment"}</p>
            {finding.reason ? <p className="text-[12px] text-dim mt-1">{finding.reason}</p> : null}
            {finding.clinical_scope_note ? <p className="text-[12px] text-dim mt-1">{finding.clinical_scope_note}</p> : null}
            {finding.chronic_period_relation ? <p className="text-[12px] text-dim mt-1">Episode within the longer-term pattern: {finding.chronic_period_relation.value}. {finding.chronic_period_relation.evidence}</p> : null}
            {(finding.items || []).map(item => <p key={item.question_id} className="text-[12px] text-dim mt-1">{item.question_id}: {item.state.replaceAll("_", " ")}{item.evidence ? ` · “${item.evidence}”` : ""}</p>)}
          </div>)}
        </Section>
      ))}
      {cds.clinical_review_flags?.length ? <Section eyebrow="Clinical review alerts">
        {cds.clinical_review_flags.map(flag => <p key={flag.question_id} className="text-[13px] text-clay">{flag.message}{flag.evidence ? ` “${flag.evidence}”` : ""}</p>)}
      </Section> : null}
      {Object.values(cds.additional_specifiers || {}).map(finding => <SpecifierReview key={`${finding.id}:${finding.target_disorder}:${finding.evidence_hash}:${finding.review?.reviewed_at || ""}`}
        finding={finding} sessionId={sessionId} onSaved={reload} editable={viewRole === "clinician"} />)}

      {cds.anxious_distress && cds.anxious_distress.status !== "deferred" ? (
        <Section eyebrow="Anxious distress">
          <p className="text-[13px] text-fg">
            {cds.anxious_distress.status.replaceAll("_", " ")}
            {" · "}{cds.anxious_distress.confirmed_count} of 5 qualifying symptoms confirmed
          </p>
          <p className="text-[12px] text-dim mt-1">
            {cds.anxious_distress.temporal_status.replaceAll("_", " ")} episode
            {" · "}{cds.anxious_distress.episode_type.replaceAll("_", " ")}
          </p>
          {(cds.anxious_distress.items || []).map((item) => (
            <div key={item.question_id} className="mt-3 pt-3 border-t border-line">
              <p className="text-[12px] text-fg">{item.criterion} · {item.state.replaceAll("_", " ")}</p>
              {item.evidence ? <p className="text-[12px] text-dim mt-1">“{item.evidence}”</p> : null}
            </div>
          ))}
        </Section>
      ) : null}

      <Section eyebrow="Psychosis timing review">
        {(cds.module_routes || []).map((task, index) => (
          <p key={index} className="text-[12px] text-fg mb-2">
            {task.module} review · {task.episode_scope?.replaceAll("_", " ") || "Psychosis timing and competing disorders"} · {task.status}
          </p>
        ))}
        <p className="text-[12px] text-dim mb-2">
          Reported lifetime experiences: {(cds.psychosis_timing?.presence || "not_assessed").replaceAll("_", " ")}.
          {" "}Mood overlap: {cds.psychosis_timing?.during_mood_changes || "not assessed"}.
          {cds.psychosis_timing?.during_mood_evidence_question_ids?.length
            ? ` Source: ${cds.psychosis_timing.during_mood_evidence_question_ids.join(", ")}.` : ""}
        </p>
        <p className="text-[13px] text-dim">
          Outside mood changes: {(cds.psychosis_timing?.outside_mood_state || "not_assessed").replaceAll("_", " ")}.
          {cds.psychosis_timing?.outside_duration_days != null
            ? ` Reported duration: ${cds.psychosis_timing.outside_duration_days} days.` : ""}
        </p>
        <p className="text-[12px] text-dim mt-2">These lifetime answers do not establish current psychosis.</p>
        {cds.psychosis_timing?.competing_explanation_status ? (
          <div className="mt-3 flex flex-col gap-2">
            <p className="text-[12px] text-dim">
              During activation: {cds.psychosis_timing.during_activation_state}.
              {" "}During depression: {cds.psychosis_timing.during_depression_state}.
              {" "}Competing explanation: {cds.psychosis_timing.competing_explanation_status}.
            </p>
            {cds.psychosis_timing.review ? (
              <p className="text-[12px] text-dim">
                Review by {cds.psychosis_timing.review.clinician_name || cds.psychosis_timing.review.clinician_id}
                {" · "}{cds.psychosis_timing.review.decision}
                {cds.psychosis_timing.review.stale ? " · Evidence changed; re-review required" : ""}
                {" · "}{cds.psychosis_timing.review.rationale}
              </p>
            ) : null}
            {viewRole === "clinician" ? (
              <>
                <label className="text-[12px] text-dim">
                  Competing psychotic disorder finding · {cds.psychosis_timing.competing_review_id}
                  <select className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg"
                    value={causeDraft.psychosis?.decision || ""}
                    onChange={(event) => setCauseDraft((prev) => ({ ...prev, psychosis: { ...prev.psychosis, decision: event.target.value } }))}>
                    <option value="">Select finding</option>
                    <option value="NO_BETTER_EXPLANATION">No better psychotic-disorder explanation supported</option>
                    <option value="BETTER_EXPLANATION">A competing psychotic disorder better explains the presentation</option>
                    <option value="UNRESOLVED">Requires further assessment</option>
                  </select>
                </label>
                <details>
                  <summary className="text-[12px] text-dim cursor-pointer">Record clinician timing findings</summary>
                  {[
                    ["P01", "Lifetime psychotic experiences", ["PRESENT", "ABSENT", "UNCERTAIN"]],
                    ["P02", "Experiences overlap mood episodes", ["YES", "NO", "UNSURE"]],
                    ["P03", "Experiences outside mood episodes", ["YES", "NO", "UNSURE"]],
                    ["P06", "Experiences during the assessed depressive period", ["PRESENT", "ABSENT", "UNCERTAIN"]],
                  ].map(([qid, label, values]) => (
                    <label key={qid} className="block text-[12px] text-dim mt-2">
                      {label}
                      <select className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg"
                        value={causeDraft.psychosis?.timing_findings?.[qid] || ""}
                        onChange={(event) => setCauseDraft((prev) => ({ ...prev, psychosis: { ...prev.psychosis,
                          timing_findings: { ...prev.psychosis?.timing_findings, [qid]: event.target.value } } }))}>
                        <option value="">Use recorded evidence</option>
                        {values.map((value) => <option key={value} value={value}>{value}</option>)}
                      </select>
                    </label>
                  ))}
                  <label className="block text-[12px] text-dim mt-2">
                    Duration outside mood episodes in days
                    <input type="number" min="0" step="1" className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg"
                      value={causeDraft.psychosis?.timing_findings?.P05 ?? ""}
                      onChange={(event) => setCauseDraft((prev) => ({ ...prev, psychosis: { ...prev.psychosis,
                        timing_findings: { ...prev.psychosis?.timing_findings, P05: event.target.value } } }))} />
                  </label>
                </details>
                <label className="text-[12px] text-dim">
                  Clinical rationale and basis for any timing corrections
                  <textarea maxLength={2000} className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg"
                    value={causeDraft.psychosis?.rationale || ""}
                    onChange={(event) => setCauseDraft((prev) => ({ ...prev, psychosis: { ...prev.psychosis, rationale: event.target.value } }))} />
                </label>
                <button type="button" className="pill pill-ghost pill-sm self-start" disabled={!!causeBusy}
                  onClick={savePsychosis}>{causeBusy === "psychosis" ? "Saving…" : "Save psychosis review"}</button>
                {causeError && causeErrorScope === "psychosis" ? <p role="alert" className="text-[12px] text-clay">{causeError}</p> : null}
              </>
            ) : null}
          </div>
        ) : null}
        {cds.psychotic_features && !["not_applicable", "deferred"].includes(cds.psychotic_features.status) ? (
          <p className="text-[12px] text-dim mt-3">
            Psychotic features during the assessed {cds.psychotic_features.episode_scope === "assessed_activation" ? "manic" : "depressive"} episode: {cds.psychotic_features.status.replaceAll("_", " ")}.
            {" "}Clinician validation required; lifetime experiences alone do not establish this episode finding.
            {cds.psychotic_features.phenomenology ? ` Hallucinations: ${cds.psychotic_features.phenomenology.hallucinations}; delusions: ${cds.psychotic_features.phenomenology.delusions}. ${cds.psychotic_features.phenomenology.content}` : ""}
          </p>
        ) : null}
        {cds.psychosis_timing?.mood_congruence && cds.psychosis_timing.mood_congruence.status !== "not_applicable" ? (
          <div className="mt-3 pt-3 border-t border-line flex flex-col gap-2">
            <p className="text-[13px] text-fg">P04 · Mood congruence during the assessed {cds.psychosis_timing.mood_congruence.episode_scope === "assessed_activation" ? "manic" : "depressive"} episode</p>
            <p className="text-[12px] text-dim">
              {cds.psychosis_timing.mood_congruence.finding.replaceAll("_", " ")}
              {" · "}{cds.psychosis_timing.mood_congruence.status.replaceAll("_", " ")}
            </p>
            {cds.psychosis_timing.mood_congruence.review ? (
              <p className="text-[12px] text-dim">
                Recorded by {cds.psychosis_timing.mood_congruence.review.clinician_name || cds.psychosis_timing.mood_congruence.review.clinician_id}
                {" · "}{cds.psychosis_timing.mood_congruence.review.rationale}
                {cds.psychosis_timing.mood_congruence.review.stale ? " · Evidence or timing review changed; re-review required" : ""}
              </p>
            ) : null}
            {viewRole === "clinician" ? (
              <>
                {cds.psychosis_timing.mood_congruence.requires_phenomenology ? <>
                  {[ ["hallucinations", "Hallucinations during this episode"], ["delusions", "Delusions during this episode"] ].map(([key, label]) => <label key={key} className="text-[12px] text-dim">{label}
                    <select className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg" value={causeDraft.congruence?.[key] || cds.psychosis_timing.mood_congruence.review?.phenomenology?.[key] || "UNCERTAIN"}
                      onChange={event => setCauseDraft(prev => ({ ...prev, congruence: { ...prev.congruence, [key]: event.target.value } }))}>
                      <option value="UNCERTAIN">Unresolved</option><option value="PRESENT">Established</option><option value="ABSENT">Absent</option>
                    </select>
                  </label>)}
                  <label className="text-[12px] text-dim">Clinical description of the experiences and their relationship to the episode mood
                    <textarea maxLength={2000} className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg" value={causeDraft.congruence?.content ?? cds.psychosis_timing.mood_congruence.review?.phenomenology?.content ?? ""}
                      onChange={event => setCauseDraft(prev => ({ ...prev, congruence: { ...prev.congruence, content: event.target.value } }))} />
                  </label>
                  {cds.psychosis_timing.mood_congruence.pdd_relationship_required ? <label className="text-[12px] text-dim">This depressive episode occurred within the longer-term low-mood pattern
                    <select className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg" value={causeDraft.congruence?.pdd_period_relation || "UNSURE"}
                      onChange={event => setCauseDraft(prev => ({ ...prev, congruence: { ...prev.congruence, pdd_period_relation: event.target.value } }))}>
                      <option value="UNSURE">Unresolved</option><option value="YES">Yes</option><option value="NO">No</option>
                    </select>
                  </label> : null}
                </> : null}
                <label className="text-[12px] text-dim">Mood congruence
                  <select className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg"
                    value={causeDraft.congruence?.finding || ""}
                    onChange={event => setCauseDraft(prev => ({ ...prev, congruence: { ...prev.congruence, finding: event.target.value } }))}>
                    <option value="">Select finding</option>
                    <option value="MOOD_CONGRUENT">Mood-congruent</option>
                    <option value="MOOD_INCONGRUENT">Mood-incongruent</option>
                    <option value="UNCLEAR">Unclear</option>
                  </select>
                </label>
                <label className="text-[12px] text-dim">Clinical rationale for P04
                  <textarea maxLength={2000} className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg"
                    value={causeDraft.congruence?.rationale || ""}
                    onChange={event => setCauseDraft(prev => ({ ...prev, congruence: { ...prev.congruence, rationale: event.target.value } }))} />
                </label>
                <button type="button" className="pill pill-ghost pill-sm self-start" disabled={!!causeBusy}
                  onClick={saveMoodCongruence}>{causeBusy === "congruence" ? "Saving…" : "Save P04 mood congruence"}</button>
                {causeError && causeErrorScope === "congruence" ? <p role="alert" className="text-[12px] text-clay">{causeError}</p> : null}
              </>
            ) : null}
          </div>
        ) : null}
        {(cds.differential || []).map((item) => (
          <div key={item.diagnosis} className="mt-3 pt-3 border-t border-line">
            <p className="text-[13px] text-fg">Consideration for clinician review: {item.diagnosis}</p>
            <p className="text-[12px] text-dim mt-1">{item.reason}. Diagnostic criteria have not been established.</p>
            <ul className="text-[12px] text-dim mt-2 list-disc pl-4">
              {(item.next_discriminators || []).map((text) => <li key={text}>{text}</li>)}
            </ul>
          </div>
        ))}
        {(cds.contradictory_evidence || []).map((text) => (
          <p key={text} className="text-[12px] text-clay mt-2">Clarify: {text}</p>
        ))}
      </Section>

      <Section eyebrow="Rule result">
        <ul className="text-[13px] leading-relaxed text-dim flex flex-col gap-1">
          <li>
            Hypomanic episode:{" "}
            <span className="text-fg">{rule.hypomanic_episode || "—"}</span>
          </li>
          <li>
            Lifetime mania: <span className="text-fg">{rule.lifetime_mania || "—"}</span>
          </li>
          <li>
            Current MDE: <span className="text-fg">{rule.current_mde || "—"}</span>
          </li>
        </ul>
      </Section>

      <Section eyebrow="Safety">
        {safety?.level && safety.level !== "clear" ? (
          <p className="text-[12px] text-[#FF8875] mb-2">{safety.headline}</p>
        ) : null}
        <ul className="text-[13px] leading-relaxed text-dim flex flex-col gap-1">
          <li>
            Death/self-harm thoughts (D18):{" "}
            <span className="text-fg">{cds.safety?.ideation || "not established"}</span>
          </li>
          <li>
            Acute safety escalation:{" "}
            <span className="text-fg">{cds.safety?.escalation || "not triggered"}</span>
          </li>
        </ul>
        {(cds.safety?.trigger?.qid || cds.safety?.trigger?.response) ? (
          <div className="mt-3 pt-3 border-t border-line">
            <p className="font-mono text-[9px] tracking-[0.12em] uppercase text-faint mb-2">
              Triggering question &amp; reply
            </p>
            {cds.safety.trigger.qid ? (
              <p className="text-[12px] text-dim mb-1">
                <span className="font-mono text-faint">{cds.safety.trigger.qid}</span>
                {cds.safety.trigger.d18_skipped ? (
                  <span className="text-[11px] text-[#FF8875] ml-2">D18 skipped</span>
                ) : null}
                {cds.safety.trigger.later_interrupt ? (
                  <span className="text-[11px] text-[#FF8875] ml-2">
                    after D18
                    {cds.safety.trigger.d18_prior_value
                      ? ` (${cds.safety.trigger.d18_prior_value})`
                      : ""}
                  </span>
                ) : null}
              </p>
            ) : null}
            {cds.safety.trigger.question ? (
              <p className="text-[13px] text-fg leading-snug mb-2">
                {cds.safety.trigger.question}
              </p>
            ) : null}
            {cds.safety.trigger.response ? (
              <p className="text-[13px] text-dim leading-relaxed italic">
                “{cds.safety.trigger.response}”
              </p>
            ) : null}
            {cds.safety.trigger.evidence &&
            cds.safety.trigger.evidence !== cds.safety.trigger.response ? (
              <p className="text-[12px] text-dim leading-relaxed mt-1">
                Evidence: “{cds.safety.trigger.evidence}”
              </p>
            ) : null}
            {cds.safety.trigger.reason ? (
              <p className="text-[11px] text-faint mt-2">{cds.safety.trigger.reason}</p>
            ) : null}
          </div>
        ) : null}
      </Section>

      <Section eyebrow="Rule-out review">
        {Object.entries({...(cds.episode_exclusions && Object.keys(cds.episode_exclusions).length
          ? cds.episode_exclusions : { legacy: cds.exclusions || {} }),...(cds.chronic_exclusions?.applicable ? {chronic_pattern:cds.chronic_exclusions} : {}),...(cds.menstrual_exclusions?.applicable ? {menstrual_pattern:cds.menstrual_exclusions} : {})}).map(([episode, exclusion]) => (
          <div key={episode} className="mb-5">
            <p className="text-[13px] text-fg mb-2">
              {episode === "legacy" ? exclusion.scope?.replaceAll("_", " ") : episode.replaceAll("_", " ")}
              {" · "}{exclusion.status}
            </p>
            {Object.entries(exclusion.details || {}).map(([source, detail]) => {
              const scope = episode === "legacy" ? null : episode;
              const draftKey = scope ? `${scope}:${source}` : source;
              return (
                <div key={draftKey} className="mt-4 pt-3 border-t border-line">
                  <p className="text-[13px] text-fg capitalize">
                    {source} · {detail.state} · Exposure/condition {{ YES: "reported", NO: "denied", UNSURE: "uncertain" }[detail.exposure] || "not assessed"}
                  </p>
                  {[...(detail.temporal_association_evidence || []), ...(detail.independence_evidence || [])].map((text, index) => (
                    <p key={index} className="text-[12px] text-dim mt-1">{text}</p>
                  ))}
                  {(detail.evidence || []).map((item,index) => <p key={index} className="text-[12px] text-dim mt-1">“{item.evidence}” · {item.question_id}{item.stale ? " · earlier evidence; review" : ""}{(item.reused_records || []).map((ref,i) => <span key={i} className="block">Previously recorded {ref.question_id}: {ref.value}</span>)}</p>)}
                  {detail.review ? (
                    <p className="text-[12px] text-dim mt-2">
                      {detail.review.decision} · {detail.review.clinician_name || detail.review.clinician_id}
                      {detail.review.stale ? " · Evidence changed; re-review required" : ""}
                      {" · "}{detail.review.rationale}
                    </p>
                  ) : null}
                  {viewRole === "clinician" ? (
                    <div className="mt-2 flex flex-col gap-2">
                      <label className="text-[12px] text-dim">
                        {source === "psychosis" ? "Competing psychotic explanation of the whole chronic pattern" : `Causation finding for ${source}`}
                        <select className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg"
                          value={causeDraft[draftKey]?.decision || ""}
                          onChange={(event) => setCauseDraft((prev) => ({ ...prev, [draftKey]: { ...prev[draftKey], decision: event.target.value } }))}>
                          <option value="">Select finding</option>
                          <option value={source === "psychosis" ? "BETTER_EXPLANATION" : "LIKELY"}>{source === "psychosis" ? "A competing psychotic disorder better explains the whole chronic pattern" : scope === "menstrual_pattern" ? "Likely causal for the menstrual presentation" : "Likely causal for this period"}</option>
                          <option value={source === "psychosis" ? "NO_BETTER_EXPLANATION" : "UNLIKELY"}>{source === "psychosis" ? "No better psychotic-disorder explanation of the whole chronic pattern" : scope === "menstrual_pattern" ? "Primary causal attribution unlikely for the menstrual presentation" : "Primary causal attribution unlikely for this period"}</option>
                          <option value="UNRESOLVED">Causation remains unresolved</option>
                        </select>
                      </label>
                      <label className="text-[12px] text-dim">
                        Clinical rationale for {source}
                        <textarea maxLength={2000} className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg"
                          value={causeDraft[draftKey]?.rationale || ""}
                          onChange={(event) => setCauseDraft((prev) => ({ ...prev, [draftKey]: { ...prev[draftKey], rationale: event.target.value } }))} />
                      </label>
                      <button type="button" className="pill pill-ghost pill-sm self-start" disabled={!!causeBusy}
                        onClick={() => saveCausality(source, scope, exclusion.evidence_hash)}>
                        {causeBusy === draftKey ? "Saving…" : source === "psychosis" ? "Save chronic psychosis review" : "Save causality review"}
                      </button>
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        ))}
        {causeError && causeErrorScope === "causality" ? <p role="alert" className="text-[12px] text-clay mt-3">{causeError}</p> : null}
        {!!cds.missing_information?.length ? (
          <ul className="mt-3 text-[12px] text-dim list-disc pl-4">
            {cds.missing_information.map((text, index) => <li key={index}>{text}</li>)}
          </ul>
        ) : null}
      </Section>

      <Section
        eyebrow="Structured findings"
        action={
          <span className="text-[11px] text-faint">{findings.length} stored answers</span>
        }
      >
        {!findings.length ? (
          <p className="text-[13px] text-dim">No structured answers stored yet.</p>
        ) : (
          <div className="overflow-auto max-h-[min(420px,55vh)] -mx-1 border border-line rounded-md">
            <table className="w-full border-collapse text-[12px] min-w-[640px]">
              <thead className="sticky top-0 bg-ink z-10">
                <tr>
                  {["ID", "What was asked", "Stored", "Evidence"].map((h) => (
                    <th
                      key={h}
                      className="text-left font-mono text-[9px] tracking-[0.12em] uppercase text-faint font-medium px-2 py-2 border-b border-line bg-ink"
                    >
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {findings.map((f) => (
                  <tr key={f.question_id} className="border-t border-line align-top">
                    <td className="px-2 py-2.5 w-[64px]">
                      <span className="font-mono text-[10px] text-faint">{f.question_id}</span>
                    </td>
                    <td className="px-2 py-2.5 w-[28%]">
                      <p className="text-fg leading-snug">{f.label}</p>
                      <p className="text-[11px] text-dim mt-0.5 leading-snug line-clamp-2">
                        {f.question}
                      </p>
                    </td>
                    <td className="px-2 py-2.5 w-[18%]">
                      <span className="font-mono text-[11px]">{String(f.value)}</span>
                    </td>
                    <td className="px-2 py-2.5 text-dim leading-relaxed">
                      {f.evidence || f.raw ? (
                        <span className="italic">
                          &ldquo;{(f.evidence || f.raw).slice(0, 220)}&rdquo;
                        </span>
                      ) : (
                        <span className="text-faint">No quote stored</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <Section eyebrow="Unresolved / needs verification">
        {!cds.unresolved?.length ? (
          <p className="text-[13px] text-dim">No open verification items flagged.</p>
        ) : (
          <ul className="text-[13px] text-dim leading-relaxed list-disc pl-4 flex flex-col gap-1">
            {cds.unresolved.map((u, i) => (
              <li key={`u-${i}`}>{u}</li>
            ))}
          </ul>
        )}
      </Section>

      <Section eyebrow="Clinician decision" className="pb-8">
        {saved ? (
          <div className="panelc mb-4">
            <p className="text-[12px] text-dim mb-1">Saved on the record</p>
            <p className="text-[14px]">
              {(saved.decision || "").toString().toUpperCase()}
              {saved.final_diagnosis ? ` · ${saved.final_diagnosis}` : ""}
            </p>
            {saved.comment ? <p className="text-[12px] text-dim mt-2">{saved.comment}</p> : null}
          </div>
        ) : null}

        <div className="flex flex-wrap gap-2 mb-4">
          {[
            { key: "confirm", label: "Confirm" },
            { key: "modify", label: "Modify" },
            { key: "reject", label: "Reject" },
          ].map((d) => (
            <button
              key={d.key}
              type="button"
              onClick={() => setDecision(d.key)}
              className={`pill pill-sm ${decision === d.key ? "pill-lime" : "pill-ghost"}`}
            >
              {d.label}
            </button>
          ))}
        </div>

        <label className="block mb-3">
          <span className="eyebrow mb-1.5 block">Final diagnosis</span>
          <input
            className="w-full bg-transparent border border-line rounded-md px-3 py-2 text-[13px]"
            value={finalDx}
            onChange={(e) => setFinalDx(e.target.value)}
            placeholder="e.g. Bipolar II Disorder"
          />
        </label>

        <label className="block mb-4">
          <span className="eyebrow mb-1.5 block">Reason if modified / rejected</span>
          <textarea
            className="w-full bg-transparent border border-line rounded-md px-3 py-2 text-[13px] min-h-[72px]"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Optional unless modifying or rejecting"
          />
        </label>

        {saveError ? <p className="text-[12px] text-[#FF8875] mb-3">{saveError}</p> : null}

        <button
          type="button"
          className="pill pill-lime"
          disabled={saving}
          onClick={submitDecision}
        >
          {saving ? "Saving…" : saved ? "Update decision" : "Sign and close"}
        </button>
      </Section>
    </div>
  );
}
