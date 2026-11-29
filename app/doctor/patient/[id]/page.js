"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";
import { doctorApi } from "@/lib/api";
import { evidencePresentation } from "@/lib/clinicalEvidence.mjs";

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

  async function saveCausality(source, scope, evidenceHash) {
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
          <p className="eyebrow mb-2">Verify the prediction</p>
          <p className="text-[13px] text-dim leading-relaxed max-w-[68ch] mb-3">
            Karma suspected this diagnosis from the intake. Was the prediction right?
          </p>
          <p className="font-serif text-[26px] leading-tight">{cds.direction}</p>
          <p className="text-[13px] text-dim mt-2">
            {cds.assessment_status_label || cds.assessment_status?.replaceAll("_", " ")}
          </p>
          <p className="text-[12px] text-faint mt-1 mb-4">
            Predicted result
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

      <Section eyebrow="Current state">
        <p className="font-serif text-[22px] leading-tight">{cds.current_state}</p>
      </Section>

      <Section eyebrow="Provisional clinical direction">
        <h2 className="font-serif text-[28px] leading-[1.1] mb-2">{cds.direction}</h2>
        <p className="text-[13px] text-dim mb-2">{cds.assessment_status_label || cds.assessment_status?.replaceAll("_", " ")}</p>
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

      {cds.mixed_features ? (
        <Section eyebrow="Mixed features">
          <p className="text-[13px] text-fg">
            {cds.mixed_features.status.replaceAll("_", " ")}
            {" · "}{cds.mixed_features.confirmed_count} qualifying opposite-pole symptoms confirmed
          </p>
          <p className="text-[12px] text-dim mt-1">
            {cds.mixed_features.episode_scope?.replaceAll("_", " ") || "Episode unresolved"}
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

      {cds.anxious_distress ? (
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
                  Competing psychotic disorder finding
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
        {Object.entries(cds.episode_exclusions && Object.keys(cds.episode_exclusions).length
          ? cds.episode_exclusions : { legacy: cds.exclusions || {} }).map(([episode, exclusion]) => (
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
                        Causation finding for {source}
                        <select className="w-full mt-1 rounded border border-line bg-panel px-3 py-2 text-fg"
                          value={causeDraft[draftKey]?.decision || ""}
                          onChange={(event) => setCauseDraft((prev) => ({ ...prev, [draftKey]: { ...prev[draftKey], decision: event.target.value } }))}>
                          <option value="">Select finding</option>
                          <option value="LIKELY">Likely causal — hold primary mood diagnosis</option>
                          <option value="UNLIKELY">Primary causal attribution unlikely</option>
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
                        {causeBusy === draftKey ? "Saving…" : "Save causality review"}
                      </button>
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        ))}
        {causeError ? <p role="alert" className="text-[12px] text-clay mt-3">{causeError}</p> : null}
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
