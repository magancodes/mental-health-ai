import Tag from "@/components/Tag";
import { record } from "@/lib/data";

const rowBg = { amber: "bg-caution/[0.05]", red: "bg-alarm/[0.06]" };

export default function Transcript() {
  return (
    <div className="max-w-[1100px]">
      <div className="flex flex-wrap items-end justify-between gap-3 mb-3.5">
        <div>
          <h2 className="font-serif text-[26px] lg:text-[30px] leading-none">47 answers, 2 sessions</h2>
          <p className="text-[13px] text-dim mt-1.5 max-w-[74ch]">
            Answered in Bengali, shown translated. Skipped questions are listed with the reason they were skipped,
            because an unasked question can change a diagnosis.
          </p>
        </div>
        <div className="flex gap-1.5">
          <Tag tone="grey">Session 1, 30 Aug</Tag>
          <Tag tone="lime">Session 2, 3 Sep</Tag>
        </div>
      </div>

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
            {record.transcript.map((t) => (
              <tr
                key={t.id + t.m}
                className={`border-t border-line align-top ${rowBg[t.row] || ""} ${t.skipped ? "opacity-50" : ""}`}
              >
                <td className={`px-2.5 py-3 w-[70px] font-mono text-[11px] ${t.row === "red" ? "text-[#FF8875]" : "text-faint"}`}>
                  {t.id}
                </td>
                <td className="px-2.5 py-3 w-[300px]">{t.q}</td>
                <td className={`px-2.5 py-3 leading-relaxed ${t.skipped ? "text-faint" : "text-dim"}`}>{t.a}</td>
                <td className="px-2.5 py-3 w-[120px] font-mono text-[11px] text-faint">{t.m}</td>
                <td className="px-2.5 py-3 w-[120px]">{t.note && <Tag tone={t.note.t}>{t.note.l}</Tag>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="lg:hidden flex flex-col gap-2.5">
        {record.transcript.map((t) => (
          <div
            key={t.id + t.m}
            className={`panelc ${t.row === "red" ? "border-alarm/35" : ""} ${t.skipped ? "opacity-55" : ""}`}
          >
            <div className="flex items-center justify-between gap-3 mb-2">
              <span className={`font-mono text-[11px] ${t.row === "red" ? "text-[#FF8875]" : "text-faint"}`}>{t.id}</span>
              <div className="flex items-center gap-2">
                {t.note && <Tag tone={t.note.t}>{t.note.l}</Tag>}
                <span className="font-mono text-[10px] text-faint">{t.m}</span>
              </div>
            </div>
            <p className="text-[13px] mb-1.5">{t.q}</p>
            <p className={`text-[12.5px] leading-relaxed ${t.skipped ? "text-faint" : "text-dim"}`}>{t.a}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
