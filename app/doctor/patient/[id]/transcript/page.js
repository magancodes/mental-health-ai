"use client";

import { useMemo, useState } from "react";
import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";

function toneBorder(tone) {
  if (tone === "safety") return "border-l-[#FF8875]";
  if (tone === "gate") return "border-l-lime";
  if (tone === "positive") return "border-l-green";
  if (tone === "pending") return "border-l-line2";
  return "border-l-line";
}

function TrailCard({ item }) {
  const [open, setOpen] = useState(!item.pending);

  return (
    <article
      className={`border border-line border-l-[3px] ${toneBorder(item.tone)} rounded-md overflow-hidden bg-panel/40`}
    >
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full text-left px-3.5 py-3 flex items-start gap-3 hover:bg-panel/60"
      >
        <span className="font-mono text-[10px] text-faint shrink-0 pt-0.5 w-6">
          {String(item.n).padStart(2, "0")}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="font-mono text-[10px] text-faint">{item.question_id}</span>
            {item.block ? (
              <span className="font-mono text-[9px] tracking-[0.1em] uppercase text-faint">
                {item.block}
              </span>
            ) : null}
            {item.pending ? (
              <span className="font-mono text-[9px] tracking-[0.1em] uppercase text-caution">
                pending
              </span>
            ) : item.safety_interrupt || item.stored_value === "SAFETY_INTERRUPT" ? (
              <span className="font-mono text-[9px] tracking-[0.1em] uppercase text-[#FF8875]">
                safety trigger
              </span>
            ) : (
              <span className="font-mono text-[10px] text-fg">{String(item.stored_value)}</span>
            )}
          </div>
          <p className="text-[13px] leading-snug">{item.question}</p>
          {!open && item.patient_said ? (
            <p className="text-[12px] text-dim mt-1.5 line-clamp-1">{item.patient_said}</p>
          ) : null}
        </div>
        <span className="text-faint text-[12px] shrink-0 pt-0.5">{open ? "−" : "+"}</span>
      </button>

      {open ? (
        <div className="px-3.5 pb-3.5 pt-0 border-t border-line/70 ml-9">
          <div className="grid gap-3 pt-3">
            <div>
              <p className="eyebrow mb-1.5">Patient reply</p>
              <p
                className={`text-[13px] leading-relaxed ${
                  item.pending && !item.patient_said ? "text-faint italic" : "text-dim"
                }`}
              >
                {item.patient_said
                  ? item.patient_said
                  : item.pending
                    ? "Not answered yet"
                    : "—"}
              </p>
            </div>

            {!item.pending || item.safety_interrupt || item.stored_value === "SAFETY_INTERRUPT" ? (
              <div className="grid sm:grid-cols-2 gap-3">
                <div>
                  <p className="eyebrow mb-1.5">Stored from this answer</p>
                  <p className="font-mono text-[12px] text-fg break-all">
                    {item.feature_label ? `${item.feature_label} → ` : ""}
                    {String(item.stored_value)}
                  </p>
                  {item.feature ? (
                    <p className="font-mono text-[10px] text-faint mt-1">{item.feature}</p>
                  ) : null}
                </div>
                <div>
                  <p className="eyebrow mb-1.5">Evidence quote</p>
                  <p className="text-[12px] text-dim italic leading-relaxed">
                    {item.evidence ? `“${item.evidence}”` : "No verbatim span stored"}
                  </p>
                </div>
              </div>
            ) : null}

            {!item.pending || item.decisions?.length ? (
              <div>
                <p className="eyebrow mb-1.5">Decisions from this response</p>
                {item.decisions?.length ? (
                  <ul className="flex flex-col gap-1.5">
                    {item.decisions.map((d, i) => (
                      <li key={`${item.question_id}-d-${i}`} className="flex gap-2 text-[12.5px] leading-snug">
                        <span className="text-lime shrink-0" aria-hidden>
                          →
                        </span>
                        <span className="text-fg">{d}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[12px] text-dim">Recorded with no additional routing impact.</p>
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
  const [view, setView] = useState("trail"); // trail | chat
  const [filter, setFilter] = useState("all"); // all | answered | gates | safety

  const trail = useMemo(() => {
    const rows = [
      ...(record.interview_trail?.length
        ? record.interview_trail
        : record.mvp_cds?.interview_trail || []),
    ];
    // Patient presentation order — never re-rank by catalog/block.
    rows.sort((a, b) => {
      const an = Number.isFinite(Number(a?.n)) ? Number(a.n) : Number.MAX_SAFE_INTEGER;
      const bn = Number.isFinite(Number(b?.n)) ? Number(b.n) : Number.MAX_SAFE_INTEGER;
      return an - bn;
    });
    if (filter === "answered") return rows.filter((r) => !r.pending);
    if (filter === "gates")
      return rows.filter((r) => r.tone === "gate" || r.question_id === "B01" || r.block === "rule_out");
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

  const chat = useMemo(() => {
    const rows = [...(record.chat_log || [])];
    rows.sort((a, b) => {
      const at = Number.isFinite(Number(a?.ts)) ? Number(a.ts) : null;
      const bt = Number.isFinite(Number(b?.ts)) ? Number(b.ts) : null;
      if (at != null && bt != null && at !== bt) return at - bt;
      if (at != null && bt == null) return -1;
      if (at == null && bt != null) return 1;
      return 0;
    });
    return rows;
  }, [record.chat_log]);

  return (
    <div className="max-w-[920px]">
      {record.degraded && <DegradedNotice reason={record.degraded_reason} className="mb-4" />}

      <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
        <div>
          <h2 className="font-serif text-[24px] lg:text-[27.5px] leading-none">
            {view === "trail" ? "Interview trail" : "Full conversation"}
          </h2>
          <p className="text-[12px] text-dim mt-1.5 max-w-[70ch]">
            {view === "trail"
              ? "Each Mood MVP item in the exact order shown to the patient: the question asked, what they said, the normalized value stored, and any routing or criteria decision that followed."
              : "Raw assistant and patient turns in the exact order shown to the patient — unedited chat log for this intake."}
          </p>
        </div>
        <div className="flex gap-1.5">
          <button
            type="button"
            className={`pill pill-sm ${view === "trail" ? "pill-lime" : "pill-ghost"}`}
            onClick={() => setView("trail")}
          >
            Structured trail
          </button>
          <button
            type="button"
            className={`pill pill-sm ${view === "chat" ? "pill-lime" : "pill-ghost"}`}
            onClick={() => setView("chat")}
          >
            Full chat
          </button>
        </div>
      </div>

      {view === "trail" ? (
        <>
          <div className="flex flex-wrap gap-1.5 mb-4">
            {[
              { key: "all", label: "All items" },
              { key: "answered", label: "Answered" },
              { key: "gates", label: "Gates & rule-outs" },
              { key: "safety", label: "Safety" },
            ].map((f) => (
              <button
                key={f.key}
                type="button"
                className={`pill pill-sm ${filter === f.key ? "pill-lime" : "pill-ghost"}`}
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
            <div className="flex flex-col gap-2.5">
              {trail.map((item) => (
                <TrailCard key={`${item.question_id}-${item.n}`} item={item} />
              ))}
            </div>
          )}
        </>
      ) : !chat.length ? (
        <EmptyNote label="Chat empty">Nothing has been recorded in the conversation log yet.</EmptyNote>
      ) : (
        <div className="flex flex-col gap-0 panelc overflow-hidden p-0">
          {chat.map((t, i) => (
            <div
              key={`${t.role}-${i}`}
              className="px-4 py-3.5 border-t border-line first:border-t-0"
            >
              <p className="font-mono text-[9px] tracking-[0.12em] uppercase text-faint mb-1.5">
                {t.role === "assistant" ? "Karma" : "Patient"}
                {t.source ? ` · ${t.source}` : ""}
              </p>
              <p
                className={`text-[13px] leading-relaxed whitespace-pre-wrap ${
                  t.role === "assistant" ? "text-fg" : "text-dim"
                }`}
              >
                {t.text}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
