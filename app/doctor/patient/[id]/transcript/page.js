"use client";

import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";

export default function Transcript() {
  const { record } = useRecord();
  const rows = record.transcript || [];

  return (
    <div className="max-w-[1100px]">
      {record.degraded && <DegradedNotice reason={record.degraded_reason} className="mb-4" />}
      <h2 className="font-serif text-[24px] lg:text-[27.5px] leading-none mb-3.5">Questions and answers</h2>
      {!rows.length ? (
        <EmptyNote label="Transcript empty">Nothing has been recorded for this intake yet.</EmptyNote>
      ) : (
        <div className="flex flex-col gap-0 panelc overflow-hidden p-0">
          {rows.map((t, i) => (
            <div
              key={`${t.id}-${i}`}
              className={`px-4 py-3.5 border-t border-line first:border-t-0 ${
                t.pending ? "bg-caution/[0.04]" : ""
              }`}
            >
              <p className="text-[12.5px] leading-snug mb-1.5">{t.q}</p>
              <p className={`text-[12px] leading-relaxed ${t.pending ? "text-faint italic" : "text-dim"}`}>
                {t.pending ? "Not answered yet" : t.a}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
