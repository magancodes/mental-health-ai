"use client";

import Link from "next/link";
import Tag, { QRef } from "@/components/Tag";
import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";

function Anchors({ n }) {
  const filled = Math.max(0, Math.min(5, Number(n) || 0));
  return (
    <div className="flex gap-[3px] items-center shrink-0" title={`${filled} of 5 anchors`}>
      {[0, 1, 2, 3, 4].map((i) => (
        <span key={i} className={`w-6 h-[5px] rounded-[3px] ${i < filled ? "bg-lime" : "bg-panel3"}`} />
      ))}
    </div>
  );
}

function Column({ label, colour, column, fallback }) {
  const text = column?.text?.trim();
  const refs = Array.isArray(column?.refs) ? column.refs : [];
  return (
    <div>
      <p className={`eyebrow mb-1.5 ${colour}`}>{label}</p>
      <p className={`text-[11px] leading-relaxed ${text ? "text-dim" : "text-faint"}`}>
        {text || fallback}
      </p>
      {refs.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-2">
          {refs.map((r) => (
            <QRef key={r}>{r}</QRef>
          ))}
        </div>
      )}
    </div>
  );
}

function noteTitle(n) {
  if (typeof n === "string") return n;
  if (n?.title) return n.title;
  const t = n?.when || n?.created_at;
  if (!t) return "Session note";
  return new Date(t * 1000).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export default function Summary() {
  const { record, sessionId, patient } = useRecord();
  const d = record.differential;
  const lead = d[0];
  const safety = record.safety;
  const showSafety = safety && safety.level !== "clear";
  const notes = (patient?.notes?.length ? patient.notes : patient?.history) || [];

  return (
    <div className="max-w-[1100px]">
      {record.degraded && <DegradedNotice reason={record.degraded_reason} className="mb-4" />}

      {showSafety && (
        <div
          className={`panelc mb-4 ${
            safety.level === "red"
              ? "border-alarm/45 bg-gradient-to-b from-alarm/10 to-alarm/[0.02]"
              : "border-caution/40 bg-caution/[0.05]"
          }`}
        >
          <div className="flex flex-wrap items-start gap-3.5">
            <span
              className={`w-[30px] h-[30px] rounded-full grid place-items-center shrink-0 mt-0.5 ${
                safety.level === "red" ? "bg-alarm" : "bg-caution"
              }`}
            >
              <svg width="15" height="15" viewBox="0 0 20 20" aria-hidden="true">
                <path d="M10 4v8M10 15.4v.6" stroke="#1A0F0D" strokeWidth="2.6" strokeLinecap="round" />
              </svg>
            </span>
            <div className="flex-1 min-w-[240px]">
              <p className="text-[13.5px] font-semibold mb-1.5">{safety.headline}</p>
              <p className="text-[11px] text-dim leading-relaxed mb-2.5">
                {safety.body || "No detail was recorded beyond the gate itself."}
              </p>
              <div className="flex flex-wrap gap-1.5">
                {(safety.refs || []).map((r) => (
                  <QRef key={r}>{r}</QRef>
                ))}
              </div>
            </div>
            <Link href={`/doctor/patient/${sessionId}/transcript`}>
              <button className={`pill pill-sm ${safety.level === "red" ? "pill-danger" : "pill-ghost"}`}>
                Open risk answers
              </button>
            </Link>
          </div>
        </div>
      )}

      {record.direction && (
        <div className="panelc mb-2.5">
          <p className="eyebrow mb-1.5">Karma&apos;s leading direction</p>
          <p className="text-[12px] leading-relaxed">{record.direction}</p>
        </div>
      )}

      <div className="panelc mb-2.5">
        <p className="eyebrow mb-2.5">Calls and dated notes</p>
        {notes.length ? (
          <div className="flex flex-col gap-3">
            {notes.map((n, i) => {
              const text = typeof n === "string" ? n : n?.note || "";
              return (
                <div key={(typeof n === "object" && n?.session_id) || `note-${i}`}>
                  <p className="font-mono text-[9px] tracking-[0.1em] uppercase text-faint mb-1">
                    {noteTitle(n)}
                  </p>
                  <p className="text-[12px] text-dim leading-relaxed">
                    {text || patient?.intakeNote || "Intake opened; nothing useful captured yet."}
                  </p>
                </div>
              );
            })}
          </div>
        ) : (
          <p className="text-[11px] text-faint leading-relaxed">
            {patient?.intakeNote || "No dated notes yet. They appear as the patient talks."}
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
        <p className="eyebrow">Ranked differential, provisional</p>
        <span className="text-[10px] text-faint">Nothing below is a diagnosis until you sign off</span>
      </div>

      {!lead ? (
        <EmptyNote label="No differential yet" className="mb-2.5">
          Karma has not ranked anything for this intake. Too little was answered to support even a
          provisional direction, so nothing is being proposed rather than something being hidden.
        </EmptyNote>
      ) : (
        <div className="panelc border-line2 mb-2.5">
          <div className="flex flex-wrap items-baseline gap-3 mb-3">
            <span className="font-mono text-[16.5px] font-bold text-lime leading-none">{lead.rank}</span>
            <div className="flex-1 min-w-[200px]">
              <p className="text-base font-semibold">{lead.name}</p>
              {lead.note ? <p className="text-[10px] text-faint mt-1">{lead.note}</p> : null}
            </div>
            <Anchors n={lead.anchors} />
          </div>
          <div className="grid gap-3.5 md:grid-cols-3">
            <Column
              label="Evidence for"
              colour="text-green"
              column={lead.for}
              fallback="No supporting evidence was written up for this."
            />
            <Column
              label="Evidence against"
              colour="text-[#FF8875]"
              column={lead.against}
              fallback="Nothing in the record argues against this yet."
            />
            <Column
              label="Missing evidence"
              colour="text-caution"
              column={lead.missing}
              fallback="No specific gap was named for this line."
            />
          </div>
        </div>
      )}

      {d.slice(1).map((x) => (
        <div key={x.rank} className="panelc mb-2.5">
          <div className="flex flex-wrap items-baseline gap-3">
            <span className="font-mono text-[16.5px] font-bold text-dim leading-none">{x.rank}</span>
            <div className="flex-1 min-w-[200px]">
              <p className="text-[14px] font-semibold">{x.name}</p>
              {x.note ? <p className="text-[11px] text-dim leading-relaxed mt-1">{x.note}</p> : null}
            </div>
            <Anchors n={x.anchors} />
          </div>
        </div>
      ))}

      <div className="grid gap-3.5 md:grid-cols-2 mt-4">
        <div className="panelc">
          <p className="eyebrow mb-2.5">Ruled out during intake</p>
          {record.ruledOut.length ? (
            <div className="flex flex-col gap-2">
              {record.ruledOut.map((r) => (
                <div key={r.text} className="flex gap-2.5 items-start">
                  <Tag tone={r.tone}>{r.label}</Tag>
                  <span className="text-[11px] text-dim leading-relaxed">{r.text}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-[11px] text-faint leading-relaxed">
              Nothing was excluded during this intake. Every alternative on the list above is still
              open — an empty list here is a gap, not a clearance.
            </p>
          )}
        </div>
        <div className="panelc">
          <p className="eyebrow mb-2.5">What Karma could not resolve</p>
          {record.unresolved.length ? (
            <div className="flex flex-col gap-2">
              {record.unresolved.map((r) => (
                <div key={r.code} className="flex gap-2.5 items-start">
                  <Tag tone="amber">{r.code}</Tag>
                  <span className="text-[11px] text-dim leading-relaxed">{r.text}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-[11px] text-faint leading-relaxed">
              No core item is outstanding. Everything on the required spine was answered, and any
              pathway the answers opened was followed to the end.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
