"use client";

import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";

export default function Summary() {
  const { record } = useRecord();
  const safety = record.safety;
  const showSafety = safety && safety.level !== "clear";
  const rows = record.transcript || [];
  const impression = record.impression || record.direction || "Intake in progress";
  const findings = record.findings || "";

  return (
    <div className="max-w-[720px]">
      {record.degraded && <DegradedNotice reason={record.degraded_reason} className="mb-4" />}

      {showSafety && (
        <p className="text-[11px] text-[#FF8875] mb-3">Safety flagged — {safety.headline}</p>
      )}

      <p className="eyebrow mb-2">Working impression</p>
      <h2 className="font-serif text-[28px] leading-[1.1] mb-3">{impression}</h2>
      {findings ? <p className="text-[14px] text-dim leading-relaxed mb-8 max-w-[62ch]">{findings}</p> : null}

      <p className="eyebrow mb-3">Questions and answers</p>
      {!rows.length ? (
        <EmptyNote label="No questions yet">This intake has not produced a question list yet.</EmptyNote>
      ) : (
        <div className="flex flex-col">
          {rows.map((t, i) => (
            <div key={`${t.id}-${i}`} className="py-3.5 border-t border-line">
              <p className="text-[13px] leading-snug mb-1">{t.q}</p>
              <p className={`text-[13px] leading-relaxed ${t.pending ? "text-faint italic" : "text-dim"}`}>
                {t.pending ? "Not answered yet" : t.a}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
