import Tag, { QRef } from "@/components/Tag";
import { record } from "@/lib/data";

export default function Evidence() {
  return (
    <div className="max-w-[1100px]">
      <div className="flex flex-wrap items-end justify-between gap-3 mb-3.5">
        <div>
          <h2 className="font-serif text-[26px] lg:text-[30px] leading-none">Current depressive episode</h2>
          <p className="text-[13px] text-dim mt-1.5 max-w-[70ch]">
            Seven of nine symptoms established, both core symptoms present, duration six weeks. Every row shows what she
            actually said.
          </p>
        </div>
        <div className="flex gap-1.5">
          <Tag tone="green">Established</Tag>
          <Tag tone="amber">Partial</Tag>
          <Tag tone="grey">Not present</Tag>
        </div>
      </div>

      <div className="hidden lg:block">
        <table className="w-full border-collapse text-[12.5px]">
          <thead>
            <tr>
              {["Criterion", "Status", "In her words", "Source"].map((h) => (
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
            {record.evidence.map((r) => (
              <tr key={r.c} className={`border-t align-top ${r.strong ? "border-line2" : "border-line"}`}>
                <td className="px-2.5 py-3 w-[200px]">{r.strong ? <b>{r.c}</b> : r.c}</td>
                <td className="px-2.5 py-3 w-[120px]">
                  <Tag tone={r.s}>{r.sl}</Tag>
                </td>
                <td className="px-2.5 py-3 text-dim leading-relaxed">{r.w}</td>
                <td className="px-2.5 py-3 w-[190px]">
                  <div className="flex flex-wrap gap-1">
                    {r.r.map((x) => (
                      <QRef key={x}>{x}</QRef>
                    ))}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="lg:hidden flex flex-col gap-2.5">
        {record.evidence.map((r) => (
          <div key={r.c} className="panelc">
            <div className="flex items-start justify-between gap-3 mb-2">
              <p className="text-[14px] font-semibold">{r.c}</p>
              <Tag tone={r.s}>{r.sl}</Tag>
            </div>
            <p className="text-[12.5px] text-dim leading-relaxed mb-2.5">{r.w}</p>
            <div className="flex flex-wrap gap-1">
              {r.r.map((x) => (
                <QRef key={x}>{x}</QRef>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
