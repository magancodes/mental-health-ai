import Tag, { QRef } from "@/components/Tag";
import { record, getPatient } from "@/lib/data";

function Anchors({ n }) {
  return (
    <div className="flex gap-[3px] items-center shrink-0">
      {[0, 1, 2, 3, 4].map((i) => (
        <span key={i} className={`w-6 h-[5px] rounded-[3px] ${i < n ? "bg-lime" : "bg-panel3"}`} />
      ))}
    </div>
  );
}

export default function Summary({ params }) {
  const patient = getPatient(params.id);
  const d = record.differential;

  return (
    <div className="max-w-[1100px]">
      {patient.safety === "red" && (
        <div className="panelc border-alarm/45 bg-gradient-to-b from-alarm/10 to-alarm/[0.02] mb-4">
          <div className="flex flex-wrap items-start gap-3.5">
            <span className="w-[30px] h-[30px] rounded-full bg-alarm grid place-items-center shrink-0 mt-0.5">
              <svg width="15" height="15" viewBox="0 0 20 20" aria-hidden="true">
                <path d="M10 4v8M10 15.4v.6" stroke="#1A0F0D" strokeWidth="2.6" strokeLinecap="round" />
              </svg>
            </span>
            <div className="flex-1 min-w-[240px]">
              <p className="text-[14.5px] font-semibold mb-1.5">{record.safety.headline}</p>
              <p className="text-[12px] text-dim leading-relaxed mb-2.5">{record.safety.body}</p>
              <div className="flex flex-wrap gap-1.5">
                {record.safety.refs.map((r) => (
                  <QRef key={r}>{r}</QRef>
                ))}
              </div>
            </div>
            <button className="pill pill-danger pill-sm">Open risk view</button>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
        <p className="eyebrow">Ranked differential, provisional</p>
        <span className="text-[11px] text-faint">Nothing below is a diagnosis until you sign off</span>
      </div>

      <div className="panelc border-line2 mb-2.5">
        <div className="flex flex-wrap items-baseline gap-3 mb-3">
          <span className="font-mono text-[18px] font-bold text-lime leading-none">{d[0].rank}</span>
          <div className="flex-1 min-w-[200px]">
            <p className="text-base font-semibold">{d[0].name}</p>
            <p className="text-[11px] text-faint mt-1">{d[0].note}</p>
          </div>
          <Anchors n={d[0].anchors} />
        </div>
        <div className="grid gap-3.5 md:grid-cols-3">
          {[
            { k: "Evidence for", c: "text-green", v: d[0].for },
            { k: "Evidence against", c: "text-[#FF8875]", v: d[0].against },
            { k: "Missing evidence", c: "text-caution", v: d[0].missing },
          ].map((col) => (
            <div key={col.k}>
              <p className={`eyebrow mb-1.5 ${col.c}`}>{col.k}</p>
              <p className="text-[12px] text-dim leading-relaxed">{col.v.text}</p>
              <div className="flex flex-wrap gap-1 mt-2">
                {col.v.refs.map((r) => (
                  <QRef key={r}>{r}</QRef>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>

      {d.slice(1).map((x) => (
        <div key={x.rank} className="panelc mb-2.5">
          <div className="flex flex-wrap items-baseline gap-3">
            <span className="font-mono text-[18px] font-bold text-dim leading-none">{x.rank}</span>
            <div className="flex-1 min-w-[200px]">
              <p className="text-[15px] font-semibold">{x.name}</p>
              <p className="text-[12px] text-dim leading-relaxed mt-1">{x.note}</p>
            </div>
            <Anchors n={x.anchors} />
          </div>
        </div>
      ))}

      <div className="grid gap-3.5 md:grid-cols-2 mt-4">
        <div className="panelc">
          <p className="eyebrow mb-2.5">Ruled out during intake</p>
          <div className="flex flex-col gap-2">
            {record.ruledOut.map((r) => (
              <div key={r.text} className="flex gap-2.5 items-start">
                <Tag tone={r.tone}>{r.label}</Tag>
                <span className="text-[12px] text-dim leading-relaxed">{r.text}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="panelc">
          <p className="eyebrow mb-2.5">What Karma could not resolve</p>
          <div className="flex flex-col gap-2">
            {record.unresolved.map((r) => (
              <div key={r.code} className="flex gap-2.5 items-start">
                <Tag tone="amber">{r.code}</Tag>
                <span className="text-[12px] text-dim leading-relaxed">{r.text}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
