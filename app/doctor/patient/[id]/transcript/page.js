"use client";

import { useMemo, useState } from "react";
import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";

function TrailCard({ item }) {
  const [open, setOpen] = useState(false);
  const safety =
    item.safety_interrupt || item.stored_value === "SAFETY_INTERRUPT" || item.tone === "safety";
  const accent = item.pending
    ? "var(--color-border-control)"
    : "var(--color-action)";

  return (
    <article
      className="clinician-surface overflow-hidden"
      style={{ boxShadow: `inset 3px 0 0 ${accent}` }}
    >
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="w-full text-left px-4 py-3.5 flex items-start gap-3 hover:bg-accent/40 transition-colors"
      >
        <span className="font-mono text-[12px] text-faint shrink-0 pt-0.5 w-7 tabular-nums">
          {String(item.n).padStart(2, "0")}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="font-mono text-[11px] text-faint">{item.question_id}</span>
            {item.block ? (
              <span className="text-[11px] text-faint capitalize">{item.block.replace(/_/g, " ")}</span>
            ) : null}
            {item.pending ? (
              <span className="text-[11px] font-semibold text-[color:var(--color-warning)]">
                Pending
              </span>
            ) : safety ? (
              <span className="text-[11px] font-semibold text-[color:var(--color-danger)]">
                Safety trigger
              </span>
            ) : (
              <span className="font-mono text-[12px] text-fg font-medium">
                {String(item.stored_value)}
              </span>
            )}
          </div>
          <p className="text-[14px] leading-snug text-fg">{item.question}</p>
          {!open && item.patient_said ? (
            <p className="text-[13px] text-dim mt-1.5 line-clamp-1">{item.patient_said}</p>
          ) : null}
        </div>
        <span className="text-faint text-[14px] shrink-0 pt-0.5" aria-hidden>
          {open ? "−" : "+"}
        </span>
      </button>

      {open ? (
        <div className="px-4 pb-4 pt-0 border-t border-line ml-10">
          <div className="grid gap-4 pt-3">
            <div>
              <p className="text-[12px] font-semibold text-dim mb-1.5">Patient reply</p>
              <p
                className={`text-[14px] leading-relaxed ${
                  item.pending && !item.patient_said ? "text-faint italic" : "text-fg"
                }`}
              >
                {item.patient_said
                  ? item.patient_said
                  : item.pending
                    ? "Not answered yet"
                    : "—"}
              </p>
            </div>

            {!item.pending || safety ? (
              <div className="grid sm:grid-cols-2 gap-4">
                <div>
                  <p className="text-[12px] font-semibold text-dim mb-1.5">Stored from this answer</p>
                  <p className="font-mono text-[13px] text-fg break-all">
                    {item.feature_label ? `${item.feature_label} → ` : ""}
                    {String(item.stored_value)}
                  </p>
                  {item.feature ? (
                    <p className="font-mono text-[11px] text-faint mt-1">{item.feature}</p>
                  ) : null}
                </div>
                <div>
                  <p className="text-[12px] font-semibold text-dim mb-1.5">Evidence quote</p>
                  <p className="text-[13px] text-dim italic leading-relaxed">
                    {item.evidence ? `“${item.evidence}”` : "No verbatim span stored"}
                  </p>
                </div>
              </div>
            ) : null}

            {!item.pending || item.decisions?.length ? (
              <div>
                <p className="text-[12px] font-semibold text-dim mb-1.5">
                  Decisions from this response
                </p>
                {item.decisions?.length ? (
                  <ul className="flex flex-col gap-1.5">
                    {item.decisions.map((d, i) => (
                      <li
                        key={`${item.question_id}-d-${i}`}
                        className="flex gap-2 text-[13px] leading-snug"
                      >
                        <span className="text-action shrink-0" aria-hidden>
                          →
                        </span>
                        <span className="text-fg">{d}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[13px] text-dim">
                    Recorded with no additional routing impact.
                  </p>
                )}
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </article>
  );
}

export default function Transcript() {
  const { record } = useRecord();
  const [view, setView] = useState("trail");
  const [filter, setFilter] = useState("all");

  const trail = useMemo(() => {
    const rows = record.interview_trail?.length
      ? record.interview_trail
      : record.mvp_cds?.interview_trail || [];
    if (filter === "answered") return rows.filter((r) => !r.pending);
    if (filter === "gates")
      return rows.filter(
        (r) => r.tone === "gate" || r.question_id === "B01" || r.block === "rule_out"
      );
    if (filter === "safety")
      return rows.filter(
        (r) =>
          r.tone === "safety" ||
          r.question_id === "D18" ||
          r.safety_interrupt ||
          r.stored_value === "SAFETY_INTERRUPT" ||
          String(r.question_id || "").startsWith("SR")
      );
    return rows;
  }, [record.interview_trail, record.mvp_cds?.interview_trail, filter]);

  const chat = record.chat_log || [];

  return (
    <div className="flex flex-col gap-6">
      {record.degraded && <DegradedNotice reason={record.degraded_reason} />}

      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="type-page">
            {view === "trail" ? "Interview trail" : "Full conversation"}
          </h1>
          <p className="text-[14px] text-dim mt-2 max-w-[70ch] leading-relaxed">
            {view === "trail"
              ? "Each Mood MVP item: the question asked, what the patient said, the normalized value stored, and any routing or criteria decision that followed."
              : "Assistant and patient turns in order — unedited conversation log for this intake."}
          </p>
        </div>
        <div className="flex gap-1.5" role="tablist" aria-label="Interview view">
          <button
            type="button"
            role="tab"
            aria-selected={view === "trail"}
            className={`pill pill-sm ${view === "trail" ? "pill-primary" : "pill-secondary"}`}
            onClick={() => setView("trail")}
          >
            Structured trail
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={view === "chat"}
            className={`pill pill-sm ${view === "chat" ? "pill-primary" : "pill-secondary"}`}
            onClick={() => setView("chat")}
          >
            Full conversation
          </button>
        </div>
      </header>

      {view === "trail" ? (
        <>
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter trail">
            {[
              { key: "all", label: "All items" },
              { key: "answered", label: "Answered" },
              { key: "gates", label: "Gates & rule-outs" },
              { key: "safety", label: "Safety" },
            ].map((f) => (
              <button
                key={f.key}
                type="button"
                className={`pill pill-sm ${filter === f.key ? "pill-primary" : "pill-secondary"}`}
                onClick={() => setFilter(f.key)}
              >
                {f.label}
              </button>
            ))}
          </div>

          {!trail.length ? (
            <EmptyNote label="Interview empty">
              No Mood MVP questions have been scheduled for this intake yet.
            </EmptyNote>
          ) : (
            <div className="flex flex-col gap-2">
              {trail.map((item) => (
                <TrailCard key={`${item.question_id}-${item.n}`} item={item} />
              ))}
            </div>
          )}
        </>
      ) : !chat.length ? (
        <EmptyNote label="Chat empty">
          Nothing has been recorded in the conversation log yet.
        </EmptyNote>
      ) : (
        <div className="clinician-surface overflow-hidden divide-y divide-[color:var(--color-border)]">
          {chat.map((t, i) => {
            const isKarma = t.role === "assistant";
            return (
              <div key={`${t.role}-${i}`} className="px-5 py-4">
                <div className="flex items-center gap-2 mb-2">
                  <span
                    className={`text-[12px] font-semibold ${
                      isKarma ? "text-action" : "text-fg"
                    }`}
                  >
                    {isKarma ? "Karma" : "Patient"}
                  </span>
                  {t.source ? (
                    <span className="font-mono text-[11px] text-faint">{t.source}</span>
                  ) : null}
                </div>
                <p
                  className={`text-[15px] leading-relaxed whitespace-pre-wrap max-w-[72ch] ${
                    isKarma ? "text-fg" : "text-dim"
                  }`}
                >
                  {t.text}
                </p>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
