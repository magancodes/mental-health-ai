"use client";

import Tag from "@/components/Tag";
import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";
import { plural } from "@/lib/doctorFormat";

const rowBg = { amber: "bg-caution/[0.05]", red: "bg-alarm/[0.06]" };

export default function Transcript() {
  const { record, patient } = useRecord();
  const rows = record.transcript;
  const risky = rows.filter((t) => t.row === "red").length;

  return (
    <div className="max-w-[1100px]">
      {record.degraded && <DegradedNotice reason={record.degraded_reason} className="mb-4" />}

      <div className="flex flex-wrap items-end justify-between gap-3 mb-3.5">
        <div>
          <h2 className="font-serif text-[26px] lg:text-[30px] leading-none">
            {rows.length ? `${plural(rows.length, "answer", "answers")} on the record` : "No answers yet"}
          </h2>
          <p className="text-[13px] text-dim mt-1.5 max-w-[74ch]">
            {rows.length
              ? `Every extracted answer, with the question it came from and how it was given.${
                  patient?.language ? ` Answered in ${patient.language}, shown translated.` : ""
                } A question that was never asked simply has no row — an unasked question can change a diagnosis.`
              : "Nothing has been extracted from this session yet. The rows appear as the interview answers questions."}
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {patient?.intake ? <Tag tone={patient.intake.tone}>{patient.intake.label}</Tag> : null}
          {risky > 0 && <Tag tone="red">{plural(risky, "risk answer", "risk answers")}</Tag>}
        </div>
      </div>

      {!rows.length ? (
        <EmptyNote label="Transcript empty">
          The interview has not produced a structured answer yet. Until it does, nothing on the other
          tabs can be treated as a negative finding.
        </EmptyNote>
      ) : (
        <>
          <div className="hidden lg:block">
            <table className="w-full border-collapse text-[12.5px]">
              <thead>
                <tr>
                  {["ID", "Question asked", "Answer", "Mode", "Note"].map((h) => (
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
                {rows.map((t, i) => (
                  <tr key={`${t.id}-${i}`} className={`border-t border-line align-top ${rowBg[t.row] || ""}`}>
                    <td
                      className={`px-2.5 py-3 w-[70px] font-mono text-[11px] ${
                        t.row === "red" ? "text-[#FF8875]" : "text-faint"
                      }`}
                    >
                      {t.id}
                    </td>
                    <td className="px-2.5 py-3 w-[300px]">{t.q}</td>
                    <td className="px-2.5 py-3 leading-relaxed text-dim">{t.a}</td>
                    <td className="px-2.5 py-3 w-[120px] font-mono text-[11px] text-faint">{t.m}</td>
                    <td className="px-2.5 py-3 w-[120px]">{t.note && <Tag tone={t.note.t}>{t.note.l}</Tag>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="lg:hidden flex flex-col gap-2.5">
            {rows.map((t, i) => (
              <div key={`${t.id}-${i}`} className={`panelc ${t.row === "red" ? "border-alarm/35" : ""}`}>
                <div className="flex items-center justify-between gap-3 mb-2">
                  <span className={`font-mono text-[11px] ${t.row === "red" ? "text-[#FF8875]" : "text-faint"}`}>
                    {t.id}
                  </span>
                  <div className="flex items-center gap-2">
                    {t.note && <Tag tone={t.note.t}>{t.note.l}</Tag>}
                    <span className="font-mono text-[10px] text-faint">{t.m}</span>
                  </div>
                </div>
                <p className="text-[13px] mb-1.5">{t.q}</p>
                <p className="text-[12.5px] leading-relaxed text-dim">{t.a}</p>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
