"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";
import { doctorApi } from "@/lib/api";

function StatusList({ items }) {
  if (!items?.length) return null;
  return (
    <ul className="flex flex-col gap-1.5">
      {items.map((item, i) => (
        <li key={`${item.text}-${i}`} className="flex gap-2 text-[13px] leading-snug">
          <span className={item.ok ? "text-green shrink-0" : "text-faint shrink-0"} aria-hidden>
            {item.ok ? "✓" : "✗"}
          </span>
          <span className={item.ok ? "text-fg" : "text-dim"}>{item.text}</span>
        </li>
      ))}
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

function domainTone(status) {
  if (status === "present") return "border-green/40 bg-green/10 text-green";
  if (status === "absent") return "border-line text-dim";
  return "border-line text-faint";
}

export default function Summary() {
  const { record, patient, sessionId, reload } = useRecord();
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
        <p className="text-[12px] text-dim">
          Confidence: {cds.confidence}
          {cds.completeness_pct != null ? ` · ${cds.completeness_pct}% route covered` : ""}
        </p>
        {cds.engine_result && cds.engine_result !== cds.direction ? (
          <p className="text-[11px] text-faint mt-2">Engine result: {cds.engine_result}</p>
        ) : null}
      </Section>

      {cds.ai_rationale && Number(cds.completeness_pct) >= 100 ? (
        <Section eyebrow="AI clinical rationale">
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
            Stored once after the interview completes. AI paraphrase of the Mood MVP
            rule-engine result — not a clinical diagnosis.
            {cds.ai_rationale.source === "fallback"
              ? " · Template rationale (model unavailable)."
              : ""}
          </p>
        </Section>
      ) : null}

      <Section eyebrow="Depressive symptom domains">
        <p className="text-[12px] text-dim mb-3">
          Result:{" "}
          <span className={cds.mde?.met ? "text-green" : "text-dim"}>
            {cds.mde?.met ? "MDE MET" : "MDE NOT MET"}
          </span>
          {cds.mde?.domain_count != null ? ` · ${cds.mde.domain_count} / 9 domains` : ""}
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 mb-4">
          {domains.map((d) => (
            <div
              key={d.id}
              className={`rounded-md border px-3 py-2.5 ${domainTone(d.status)}`}
            >
              <div className="flex items-center justify-between gap-2 mb-1">
                <p className="text-[12px] leading-snug text-fg">{d.label}</p>
                <span className="font-mono text-[9px] uppercase tracking-wider shrink-0">
                  {d.status === "present" ? "yes" : d.status === "absent" ? "no" : "—"}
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
        <Section eyebrow="Historical activation">
          <StatusList items={cds.activation?.items} />
        </Section>
      ) : null}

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
            Current suicidal ideation:{" "}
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
        <ul className="text-[13px] leading-relaxed text-dim flex flex-col gap-1">
          <li>
            Substance contributor:{" "}
            <span className="text-fg">{cds.rule_outs?.substance || "—"}</span>
          </li>
          <li>
            Medication contributor:{" "}
            <span className="text-fg">{cds.rule_outs?.medication || "—"}</span>
          </li>
          <li>
            New medical / neurological contributor:{" "}
            <span className="text-fg">{cds.rule_outs?.medical || "—"}</span>
          </li>
        </ul>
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
