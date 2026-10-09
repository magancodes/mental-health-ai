"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import Tag from "@/components/Tag";
import { useRecord } from "@/components/RecordContext";
import { doctorApi } from "@/lib/api";

function StatusList({ items }) {
  if (!items?.length) return null;
  return (
    <ul className="flex flex-col gap-2">
      {items.map((item, i) => (
        <li key={`${item.text}-${i}`} className="flex gap-2.5 text-[14px] leading-snug">
          <span
            className={`shrink-0 mt-0.5 text-[12px] font-semibold ${
              item.ok ? "text-[color:var(--color-success)]" : "text-faint"
            }`}
            aria-hidden
          >
            {item.ok ? "●" : "○"}
          </span>
          <span className={item.ok ? "text-fg" : "text-dim"}>
            <span className="sr-only">{item.ok ? "Met: " : "Not met: "}</span>
            {item.text}
          </span>
        </li>
      ))}
    </ul>
  );
}

function Section({ title, children, className = "", action, id }) {
  return (
    <section id={id} className={`scroll-mt-4 ${className}`}>
      <div className="flex items-baseline justify-between gap-3 mb-3">
        <h2 className="text-[16px] font-semibold text-fg">{title}</h2>
        {action || null}
      </div>
      {children}
    </section>
  );
}

function SnapCell({ label, value }) {
  return (
    <div className="min-w-0">
      <p className="text-[12px] font-medium text-dim mb-1">{label}</p>
      <p className="text-[14px] leading-snug text-fg truncate">{value || "—"}</p>
    </div>
  );
}

const ACTIVATION_ASSOCIATED_LABELS = new Set([
  "Decreased need for sleep",
  "Grandiosity",
  "Increased / pressured speech",
  "Racing thoughts / flight of ideas",
  "Distractibility",
  "Increased goal-directed activity",
  "Risky / high-consequence activity",
]);

function episodeStatusLabel(status) {
  if (status === "met") return "met";
  if (status === "candidate") return "candidate";
  if (status === "subthreshold") return "subthreshold";
  if (status === "unknown_incomplete") return "incomplete";
  return "not established";
}

/** Shared present-first symptom matrix (depression domains + activation associated). */
function SymptomEvidenceMatrix({
  domains = [],
  strip = [],
  stripEmphasis = false,
  presentHeading = "Present",
  presentEmpty = "No items marked present.",
  otherLabel = "other domains",
  checklistTitle = "Criteria checklist",
  checklistItems = null,
}) {
  const [showOther, setShowOther] = useState(false);
  const present = domains.filter((d) => d.status === "present");
  const other = domains.filter((d) => d.status !== "present");
  const parts = strip.filter(Boolean);

  return (
    <div className="clinician-surface overflow-hidden">
      {parts.length > 0 ? (
        <div className="px-5 py-3.5 border-b border-line bg-raised/50 flex flex-wrap items-center gap-x-2 gap-y-1">
          <span
            className={`text-[14px] font-semibold ${
              stripEmphasis ? "text-[color:var(--color-success)]" : "text-fg"
            }`}
          >
            {parts[0]}
          </span>
          {parts.slice(1).map((part) => (
            <span key={part} className="text-[13px] text-dim">
              <span className="text-faint mx-1" aria-hidden>
                ·
              </span>
              {part}
            </span>
          ))}
        </div>
      ) : null}

      <div className="px-5 pt-4 pb-2">
        <p className="text-[12px] font-semibold text-dim mb-2">
          {presentHeading}
          <span className="font-mono font-normal text-faint ml-1.5">{present.length}</span>
        </p>
        {!present.length ? (
          <p className="text-[13px] text-faint mb-3">{presentEmpty}</p>
        ) : (
          <ul className="flex flex-col border border-line rounded-md overflow-hidden mb-3 divide-y divide-[color:var(--color-border)]">
            {present.map((d) => (
              <li
                key={d.id}
                className="grid sm:grid-cols-[minmax(150px,0.9fr)_minmax(200px,1.4fr)] gap-2 sm:gap-4 px-3.5 py-2.5 bg-[color:var(--color-success-bg)]/55"
              >
                <div className="flex items-baseline gap-2 min-w-0">
                  <span
                    className="text-[10px] font-semibold text-[color:var(--color-success)] shrink-0"
                    aria-label="Present"
                  >
                    ●
                  </span>
                  <p className="text-[13px] font-medium text-fg leading-snug">{d.label}</p>
                </div>
                <p className="text-[13px] text-dim leading-relaxed italic min-w-0">
                  {d.quotes?.[0] ? (
                    <>“{d.quotes[0]}”</>
                  ) : (
                    <span className="not-italic font-mono text-[12px] text-faint">
                      {(d.question_ids || []).join(", ") || "no quote stored"}
                    </span>
                  )}
                </p>
              </li>
            ))}
          </ul>
        )}
      </div>

      {other.length > 0 ? (
        <div className="px-5 pb-4">
          <button
            type="button"
            className="text-[13px] font-medium text-action hover:text-action-hover"
            aria-expanded={showOther}
            onClick={() => setShowOther((v) => !v)}
          >
            {showOther ? "Hide" : "Show"} {otherLabel} ({other.length})
          </button>
          {showOther ? (
            <ul className="mt-2 flex flex-col border border-line rounded-md overflow-hidden divide-y divide-[color:var(--color-border)]">
              {other.map((d) => {
                const absent = d.status === "absent";
                return (
                  <li
                    key={d.id}
                    className="grid sm:grid-cols-[minmax(150px,0.9fr)_88px_minmax(160px,1.2fr)] gap-2 sm:gap-3 px-3.5 py-2.5"
                  >
                    <p className="text-[13px] font-medium text-fg leading-snug">{d.label}</p>
                    <p
                      className={`text-[12px] font-semibold ${
                        absent ? "text-dim" : "text-faint"
                      }`}
                    >
                      {absent ? "Absent" : "Not assessed"}
                    </p>
                    <p className="text-[12px] text-faint font-mono leading-snug">
                      {(d.question_ids || []).join(", ") ||
                        (d.quotes?.[0] ? `“${d.quotes[0]}”` : "—")}
                    </p>
                  </li>
                );
              })}
            </ul>
          ) : null}
        </div>
      ) : null}

      {Array.isArray(checklistItems) && checklistItems.length > 0 ? (
        <div className="px-5 pb-5 border-t border-line pt-4">
          <p className="text-[12px] font-semibold text-dim mb-2">{checklistTitle}</p>
          <StatusList items={checklistItems} />
        </div>
      ) : null}
    </div>
  );
}

function DomainEvidenceMatrix({ domains = [], mde, snap }) {
  const count = mde?.domain_count != null ? mde.domain_count : domains.filter((d) => d.status === "present").length;
  const duration = snap?.duration && snap.duration !== "—" ? snap.duration : null;
  const impact = snap?.function && snap.function !== "—" ? snap.function : null;

  return (
    <SymptomEvidenceMatrix
      domains={domains}
      strip={[
        mde?.met ? "MDE met" : "MDE not met",
        `${count} / 9 domains`,
        duration,
        impact,
      ]}
      stripEmphasis={Boolean(mde?.met)}
      presentEmpty="No depressive domains marked present."
      otherLabel="other domains"
      checklistTitle="Criteria checklist"
      checklistItems={mde?.items}
    />
  );
}

function ActivationEvidenceMatrix({ activation }) {
  const domains = Array.isArray(activation?.domains) ? activation.domains : [];
  const assocCount =
    activation?.associated_count != null
      ? activation.associated_count
      : domains.filter((d) => d.status === "present").length;
  const assocTotal = activation?.associated_total || 7;
  const days = Number(activation?.duration_days) || 0;
  const gateItems = (activation?.items || []).filter(
    (item) => !ACTIVATION_ASSOCIATED_LABELS.has(item.text)
  );

  // Fallback when older payloads lack domains: derive from flat checklist labels.
  const fallbackDomains =
    domains.length > 0
      ? domains
      : (activation?.items || [])
          .filter((item) => ACTIVATION_ASSOCIATED_LABELS.has(item.text))
          .map((item, i) => ({
            id: `assoc-${i}`,
            label: item.text,
            status: item.ok ? "present" : "absent",
            quotes: [],
            question_ids: [],
          }));

  return (
    <SymptomEvidenceMatrix
      domains={fallbackDomains}
      strip={[
        `Hypomania ${episodeStatusLabel(activation?.hypomania_status)}`,
        `Mania ${episodeStatusLabel(activation?.mania_status)}`,
        `${assocCount} / ${assocTotal} associated`,
        days > 0 ? `Duration ${days} days` : "Duration not established",
      ]}
      stripEmphasis={
        activation?.hypomania_status === "met" || activation?.mania_status === "met"
      }
      presentHeading="Associated present"
      presentEmpty="No associated activation symptoms marked present."
      otherLabel="other associated symptoms"
      checklistTitle="Core gates & severity"
      checklistItems={gateItems}
    />
  );
}

function RationaleBlock({ rationale }) {
  const [open, setOpen] = useState(false);
  if (!rationale) return null;

  const sections = Array.isArray(rationale.sections) ? rationale.sections : [];

  return (
    <div className="clinician-surface p-5">
      <div className="flex flex-wrap items-start justify-between gap-3 mb-3">
        <div>
          <p className="provisional-badge mb-2">AI rationale · provisional</p>
          <h3 className="text-[17px] font-semibold leading-snug">
            {rationale.headline || "Why this provisional result"}
          </h3>
        </div>
        <button
          type="button"
          className="pill pill-secondary pill-sm"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
        >
          {open ? "Collapse detail" : "Full rationale"}
        </button>
      </div>

      {rationale.lead ? (
        <p className="text-[15px] text-fg leading-relaxed max-w-[72ch] mb-4">{rationale.lead}</p>
      ) : null}

      {!open && !rationale.lead && rationale.summary ? (
        <p className="text-[14px] text-dim leading-relaxed line-clamp-3 max-w-[72ch]">
          {rationale.summary}
        </p>
      ) : null}

      {open ? (
        <div className="mt-2 flex flex-col gap-5 border-t border-line pt-4">
          {sections.length > 0 ? (
            sections.map((sec, i) => (
              <div key={`rationale-sec-${i}`}>
                {sec?.title ? (
                  <p className="text-[13px] font-semibold text-fg mb-1.5">{sec.title}</p>
                ) : null}
                <p className="text-[14px] text-dim leading-relaxed max-w-[72ch]">{sec?.body}</p>
              </div>
            ))
          ) : rationale.summary ? (
            <p className="text-[14px] text-dim leading-relaxed max-w-[72ch] whitespace-pre-wrap">
              {rationale.summary}
            </p>
          ) : null}

          {Array.isArray(rationale.key_factors) && rationale.key_factors.length > 0 ? (
            <div>
              <p className="text-[13px] font-semibold mb-2">Decisive factors</p>
              <ul className="flex flex-col gap-2">
                {rationale.key_factors.map((factor, i) => (
                  <li
                    key={`factor-${i}`}
                    className="text-[14px] leading-snug text-dim pl-3 border-l-2 border-action/40"
                  >
                    {factor}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {Array.isArray(rationale.still_missing) && rationale.still_missing.length > 0 ? (
            <div>
              <p className="text-[13px] font-semibold mb-2">Still missing</p>
              <ul className="flex flex-col gap-2">
                {rationale.still_missing.map((gap, i) => (
                  <li
                    key={`missing-${i}`}
                    className="text-[14px] leading-snug text-dim pl-3 border-l-2 border-line"
                  >
                    {gap}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {Array.isArray(rationale.caveats) && rationale.caveats.length > 0 ? (
            <div>
              <p className="text-[13px] font-semibold mb-2">Clinical caveats</p>
              <ul className="flex flex-col gap-1.5">
                {rationale.caveats.map((caveat, i) => (
                  <li key={`caveat-${i}`} className="text-[13px] leading-snug text-faint">
                    {caveat}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          <p className="text-[12px] text-faint">
            Stored once after the interview completes. AI paraphrase of the Mood MVP rule-engine
            result — not a clinical diagnosis.
            {rationale.source === "fallback" ? " · Template rationale (model unavailable)." : ""}
          </p>
        </div>
      ) : null}
    </div>
  );
}

export default function Summary() {
  const { record, patient, sessionId, reload } = useRecord();
  const cds = record.mvp_cds;
  const safety = record.safety;

  const [decision, setDecision] = useState("");
  const [finalDx, setFinalDx] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [saved, setSaved] = useState(null);

  useEffect(() => {
    if (patient?.sign_off) setSaved(patient.sign_off);
  }, [patient?.sign_off]);

  useEffect(() => {
    if (cds?.direction && !finalDx) setFinalDx(cds.direction);
  }, [cds?.direction, finalDx]);

  async function submitDecision() {
    if (!decision) {
      setSaveError("Select Confirm, Modify, or Reject before signing.");
      return;
    }
    if ((decision === "modify" || decision === "reject") && !reason.trim()) {
      setSaveError("Add a reason when modifying or rejecting.");
      return;
    }
    setSaving(true);
    setSaveError("");
    try {
      const data = await doctorApi.signOff(sessionId, {
        decision,
        comment: reason,
        final_diagnosis: finalDx,
        checklist: ["Mood MVP CDS reviewed"],
      });
      setSaved(data?.sign_off || { decision, comment: reason, final_diagnosis: finalDx });
      reload?.();
    } catch (err) {
      setSaveError(err?.message || "Could not save the decision");
    } finally {
      setSaving(false);
    }
  }

  if (!cds) {
    return (
      <div>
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
  const safetyHot =
    safety?.level === "red" ||
    Boolean(patient?.safety_triggered) ||
    patient?.safetyLabel === "Safety triggered" ||
    patient?.safety === "red";

  return (
    <div className="flex flex-col gap-8">
      {record.degraded && <DegradedNotice reason={record.degraded_reason} />}

      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="text-[13px] text-dim mb-1">
            {cds.title || "Mood MVP — Clinical Decision Support"}
          </p>
          <h1 className="type-page mb-2">Clinical overview</h1>
          <p className="text-[14px] text-dim leading-relaxed max-w-[62ch]">
            {cds.disclaimer || "Provisional result — clinician verification required"}
          </p>
        </div>
        <Link
          href={`/doctor/patient/${sessionId}/transcript`}
          className="pill pill-secondary pill-sm shrink-0"
        >
          Interview trail ({trailCount})
        </Link>
      </header>

      {/* Overview hero */}
      <div className="grid lg:grid-cols-[1.4fr_1fr] gap-4">
        <div className="clinician-surface p-5">
          <div className="flex flex-wrap items-center gap-2 mb-3">
            <span className="provisional-badge">Provisional AI direction</span>
            {saved ? <Tag tone="green">Signed by clinician</Tag> : <Tag tone="amber">Awaiting sign-off</Tag>}
          </div>
          <p className="text-[13px] text-dim mb-1">Current state</p>
          <p className="text-[16px] text-fg leading-snug mb-4">{cds.current_state}</p>
          <p className="text-[13px] text-dim mb-1">Provisional clinical direction</p>
          <p className="text-[24px] font-semibold leading-tight tracking-[-0.02em] text-fg mb-2">
            {cds.direction}
          </p>
          <p className="text-[13px] text-dim">
            Confidence: {cds.confidence}
            {cds.completeness_pct != null ? ` · ${cds.completeness_pct}% route covered` : ""}
          </p>
          {cds.engine_result && cds.engine_result !== cds.direction ? (
            <p className="text-[12px] text-faint mt-2">Engine result: {cds.engine_result}</p>
          ) : null}
          <p className="text-[12px] text-faint mt-4 border-t border-line pt-3">
            This label is AI-generated and provisional. It is not a confirmed clinician diagnosis
            until you sign below.
          </p>
        </div>

        <div className="clinician-surface p-5">
          <p className="text-[13px] font-semibold mb-3">At a glance</p>
          <div className="grid grid-cols-2 gap-x-4 gap-y-3.5">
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
          <p className="text-[12px] text-faint mt-4">
            {cds.answered_count ?? "—"} of {cds.required_count ?? "—"} route items answered
            {cds.completeness_pct != null ? ` · ${cds.completeness_pct}% covered` : ""}
          </p>
        </div>
      </div>

      {safetyHot ? (
        <div
          role="status"
          className="clinician-surface p-4 border-[color:var(--color-danger)] bg-[color:var(--color-danger-bg)]"
        >
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <Tag tone="red">Safety</Tag>
            <p className="text-[15px] font-semibold text-[color:var(--color-danger)]">
              {safety.headline || "Safety review required"}
            </p>
          </div>
          <p className="text-[13px] text-dim">
            Review the Safety section and interview trail before signing.
          </p>
        </div>
      ) : null}

      {cds.ai_rationale && Number(cds.completeness_pct) >= 100 ? (
        <RationaleBlock rationale={cds.ai_rationale} />
      ) : null}

      <Section title="Depressive symptom domains">
        <DomainEvidenceMatrix domains={domains} mde={cds.mde} snap={snap} />
      </Section>

      {cds.activation?.shown ? (
        <Section title="Historical activation">
          <ActivationEvidenceMatrix activation={cds.activation} />
        </Section>
      ) : null}

      <div className="grid md:grid-cols-2 gap-4">
        <Section title="Rule result">
          <div className="clinician-surface p-5">
            <ul className="text-[14px] leading-relaxed flex flex-col gap-2.5">
              <li className="flex justify-between gap-3">
                <span className="text-dim">Hypomanic episode</span>
                <span className="font-medium text-fg text-right">{rule.hypomanic_episode || "—"}</span>
              </li>
              <li className="flex justify-between gap-3">
                <span className="text-dim">Lifetime mania</span>
                <span className="font-medium text-fg text-right">{rule.lifetime_mania || "—"}</span>
              </li>
              <li className="flex justify-between gap-3">
                <span className="text-dim">Current MDE</span>
                <span className="font-medium text-fg text-right">{rule.current_mde || "—"}</span>
              </li>
            </ul>
          </div>
        </Section>

        <Section title="Rule-out review">
          <div className="clinician-surface p-5">
            <ul className="text-[14px] leading-relaxed flex flex-col gap-2.5">
              <li className="flex justify-between gap-3">
                <span className="text-dim">Substance</span>
                <span className="font-medium text-fg text-right">{cds.rule_outs?.substance || "—"}</span>
              </li>
              <li className="flex justify-between gap-3">
                <span className="text-dim">Medication</span>
                <span className="font-medium text-fg text-right">
                  {cds.rule_outs?.medication || "—"}
                </span>
              </li>
              <li className="flex justify-between gap-3">
                <span className="text-dim">Medical / neurological</span>
                <span className="font-medium text-fg text-right">{cds.rule_outs?.medical || "—"}</span>
              </li>
            </ul>
          </div>
        </Section>
      </div>

      <Section title="Safety">
        <div
          className={`clinician-surface p-5 ${
            safetyHot ? "border-[color:var(--color-danger)]" : ""
          }`}
        >
          {safetyHot ? (
            <p className="text-[14px] font-medium text-[color:var(--color-danger)] mb-3">
              {safety.headline}
            </p>
          ) : null}
          <ul className="text-[14px] leading-relaxed flex flex-col gap-2.5 mb-1">
            <li className="flex justify-between gap-3">
              <span className="text-dim">Current suicidal ideation</span>
              <span className="font-medium text-fg text-right">
                {cds.safety?.ideation || "not established"}
              </span>
            </li>
            <li className="flex justify-between gap-3">
              <span className="text-dim">Acute safety escalation</span>
              <span className="font-medium text-fg text-right">
                {cds.safety?.escalation || "not triggered"}
              </span>
            </li>
          </ul>
          {cds.safety?.trigger?.qid || cds.safety?.trigger?.response ? (
            <div className="mt-4 pt-4 border-t border-line">
              <p className="text-[13px] font-semibold mb-2">Triggering question &amp; reply</p>
              {cds.safety.trigger.qid ? (
                <p className="text-[13px] text-dim mb-1">
                  <span className="font-mono text-faint">{cds.safety.trigger.qid}</span>
                  {cds.safety.trigger.d18_skipped ? (
                    <span className="text-[12px] text-[color:var(--color-danger)] ml-2">
                      D18 skipped
                    </span>
                  ) : null}
                  {cds.safety.trigger.later_interrupt ? (
                    <span className="text-[12px] text-[color:var(--color-danger)] ml-2">
                      after D18
                      {cds.safety.trigger.d18_prior_value
                        ? ` (${cds.safety.trigger.d18_prior_value})`
                        : ""}
                    </span>
                  ) : null}
                </p>
              ) : null}
              {cds.safety.trigger.question ? (
                <p className="text-[14px] text-fg leading-snug mb-2">{cds.safety.trigger.question}</p>
              ) : null}
              {cds.safety.trigger.response ? (
                <p className="text-[14px] text-dim leading-relaxed italic">
                  “{cds.safety.trigger.response}”
                </p>
              ) : null}
              {cds.safety.trigger.evidence &&
              cds.safety.trigger.evidence !== cds.safety.trigger.response ? (
                <p className="text-[13px] text-dim leading-relaxed mt-1">
                  Evidence: “{cds.safety.trigger.evidence}”
                </p>
              ) : null}
              {cds.safety.trigger.reason ? (
                <p className="text-[12px] text-faint mt-2">{cds.safety.trigger.reason}</p>
              ) : null}
            </div>
          ) : null}
        </div>
      </Section>

      <Section
        title="Structured findings"
        action={<span className="text-[12px] text-faint">{findings.length} stored answers</span>}
      >
        {!findings.length ? (
          <p className="text-[14px] text-dim">No structured answers stored yet.</p>
        ) : (
          <div className="clinician-surface overflow-hidden">
            <div
              className="overflow-auto max-h-[min(420px,50vh)]"
              tabIndex={0}
              role="region"
              aria-label="Structured findings table"
            >
              <table className="w-full border-collapse text-[13px] min-w-[640px]">
                <thead className="sticky top-0 z-10">
                  <tr className="border-b border-line bg-raised">
                    {["ID", "What was asked", "Stored", "Evidence"].map((h) => (
                      <th
                        key={h}
                        scope="col"
                        className="text-left text-[12px] font-semibold text-dim px-3 py-2.5 bg-raised"
                      >
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {findings.map((f) => (
                    <tr key={f.question_id} className="border-t border-line align-top hover:bg-accent/30">
                      <td className="px-3 py-3 w-[72px]">
                        <span className="font-mono text-[11px] text-faint">{f.question_id}</span>
                      </td>
                      <td className="px-3 py-3 w-[30%]">
                        <p className="text-fg font-medium leading-snug">{f.label}</p>
                        <p className="text-[12px] text-dim mt-0.5 leading-snug">{f.question}</p>
                      </td>
                      <td className="px-3 py-3 w-[18%]">
                        <span className="font-mono text-[12px]">{String(f.value)}</span>
                      </td>
                      <td className="px-3 py-3 text-dim leading-relaxed">
                        {f.evidence || f.raw ? (
                          <span className="italic">
                            “{(f.evidence || f.raw).slice(0, 220)}”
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
          </div>
        )}
      </Section>

      <Section title="Unresolved / needs verification">
        <div className="clinician-surface p-5">
          {!cds.unresolved?.length ? (
            <p className="text-[14px] text-dim">No open verification items flagged.</p>
          ) : (
            <ul className="text-[14px] text-dim leading-relaxed list-disc pl-4 flex flex-col gap-1.5">
              {cds.unresolved.map((u, i) => (
                <li key={`u-${i}`}>{u}</li>
              ))}
            </ul>
          )}
        </div>
      </Section>

      <Section title="Clinician decision" className="pb-4">
        <div className="clinician-surface p-5 border-action/25">
          <p className="text-[13px] text-dim leading-relaxed mb-4 max-w-[64ch]">
            Separate your judgment from the provisional AI direction above. Signing records your
            decision on this intake; it does not auto-approve the AI label.
          </p>

          {saved ? (
            <div className="rounded-md border border-line bg-accent/50 px-4 py-3 mb-4">
              <p className="text-[12px] font-medium text-action mb-1">Saved on the record</p>
              <p className="text-[15px] font-semibold">
                {(saved.decision || "").toString().toUpperCase()}
                {saved.final_diagnosis ? ` · ${saved.final_diagnosis}` : ""}
              </p>
              {saved.comment ? <p className="text-[13px] text-dim mt-2">{saved.comment}</p> : null}
            </div>
          ) : null}

          <p className="text-[13px] font-semibold mb-2" id="decision-group-label">
            Your decision
          </p>
          <div
            role="radiogroup"
            aria-labelledby="decision-group-label"
            className="flex flex-wrap gap-2 mb-4"
          >
            {[
              { key: "confirm", label: "Confirm as proposed" },
              { key: "modify", label: "Modify" },
              { key: "reject", label: "Reject" },
            ].map((d) => {
              const on = decision === d.key;
              return (
                <button
                  key={d.key}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  onClick={() => setDecision(d.key)}
                  className={`pill pill-sm ${on ? "pill-primary" : "pill-secondary"}`}
                >
                  {d.label}
                </button>
              );
            })}
          </div>

          <label className="block mb-3">
            <span className="block text-[13px] font-medium mb-1.5">Final diagnosis</span>
            <input
              className="field"
              value={finalDx}
              onChange={(e) => setFinalDx(e.target.value)}
              placeholder="e.g. Bipolar II Disorder"
            />
          </label>

          <label className="block mb-4">
            <span className="block text-[13px] font-medium mb-1.5">
              Reason if modified / rejected
            </span>
            <textarea
              className="field py-3 min-h-[88px] resize-y"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Required when modifying or rejecting"
            />
          </label>

          {saveError ? (
            <p role="alert" className="text-[13px] text-[color:var(--color-danger)] mb-3">
              {saveError}
            </p>
          ) : null}

          <button
            type="button"
            className="pill pill-primary"
            disabled={saving || !decision}
            onClick={submitDecision}
          >
            {saving ? "Saving…" : saved ? "Update decision" : "Sign and close"}
          </button>
        </div>
      </Section>
    </div>
  );
}
