"use client";

import Tag, { QRef } from "@/components/Tag";
import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";
import { plural } from "@/lib/doctorFormat";

export default function Evidence() {
  const { record } = useRecord();
  const rows = record.evidence;
  const established = rows.filter((r) => r.s === "green" || r.s === "red").length;
  const partial = rows.filter((r) => r.s === "amber").length;
  const notEstablished = rows.filter((r) => r.s === "grey").length;

  return (
    <div className="max-w-[1100px]">
      {record.degraded && <DegradedNotice reason={record.degraded_reason} className="mb-4" />}

      <div className="flex flex-wrap items-end justify-between gap-3 mb-3.5">
        <div>
          <h2 className="font-serif text-[26px] lg:text-[30px] leading-none">
            {rows.length ? "Criterion by criterion" : "No criteria assessed yet"}
          </h2>
          <p className="text-[13px] text-dim mt-1.5 max-w-[70ch]">
            {rows.length
              ? `${established} of ${plural(rows.length, "criterion", "criteria")} established, ${partial} partial, ${notEstablished} not established. Every row shows what the patient actually said.`
              : "Karma writes a row per criterion once the answers support one. Nothing has been assessed on this intake so far."}
          </p>
        </div>
        {rows.length > 0 && (
          <div className="flex gap-1.5">
            <Tag tone="green">Established</Tag>
            <Tag tone="amber">Partial</Tag>
            <Tag tone="grey">Not established</Tag>
          </div>
        )}
      </div>

      {!rows.length ? (
        <EmptyNote label="No criterion rows">
          An empty table here means the criteria were never established, not that they were denied.
          Read the Transcript tab for the raw answers before drawing any conclusion.
        </EmptyNote>
      ) : (
        <>
          <div className="hidden lg:block">
            <table className="w-full border-collapse text-[12.5px]">
              <thead>
                <tr>
                  {["Criterion", "Status", "In their words", "Source"].map((h) => (
                    <th
                      key={h}
                      className="text-left font-mono text-[9.5px] tracking-[0.12em] uppercase text-faint font-medium px-2.5 pb-2.5"
                    >
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr
                    key={`${r.c}-${i}`}
                    className={`border-t align-top ${r.strong ? "border-line2" : "border-line"}`}
                  >
                    <td className="px-2.5 py-3 w-[200px]">{r.strong ? <b>{r.c}</b> : r.c}</td>
                    <td className="px-2.5 py-3 w-[120px]">
                      <Tag tone={r.s}>{r.sl}</Tag>
                    </td>
                    <td className="px-2.5 py-3 text-dim leading-relaxed">
                      {r.w || <span className="text-faint">Nothing was quoted for this row.</span>}
                    </td>
                    <td className="px-2.5 py-3 w-[190px]">
                      {r.r?.length ? (
                        <div className="flex flex-wrap gap-1">
                          {r.r.map((x) => (
                            <QRef key={x}>{x}</QRef>
                          ))}
                        </div>
                      ) : (
                        <span className="text-[11px] text-faint">No item cited</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="lg:hidden flex flex-col gap-2.5">
            {rows.map((r, i) => (
              <div key={`${r.c}-${i}`} className="panelc">
                <div className="flex items-start justify-between gap-3 mb-2">
                  <p className="text-[14px] font-semibold">{r.c}</p>
                  <Tag tone={r.s}>{r.sl}</Tag>
                </div>
                <p className={`text-[12.5px] leading-relaxed mb-2.5 ${r.w ? "text-dim" : "text-faint"}`}>
                  {r.w || "Nothing was quoted for this row."}
                </p>
                {r.r?.length ? (
                  <div className="flex flex-wrap gap-1">
                    {r.r.map((x) => (
                      <QRef key={x}>{x}</QRef>
                    ))}
                  </div>
                ) : (
                  <p className="text-[11px] text-faint">No item cited</p>
                )}
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
