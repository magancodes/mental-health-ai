import Tag, { QRef } from "@/components/Tag";
import { record } from "@/lib/data";

function DomainRow({ d }) {
  return (
    <div className="flex items-center gap-2.5">
      <span className={`text-[12px] w-[110px] shrink-0 ${d.alarm ? "text-[#FF8875]" : "text-dim"}`}>{d.name}</span>
      <span className="flex gap-[3px] flex-1">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className={`flex-1 h-2.5 rounded-sm ${
              d.score !== null && i < d.score ? (d.alarm ? "bg-alarm" : "bg-purple") : "bg-panel3"
            }`}
          />
        ))}
      </span>
      {d.score !== null ? (
        <span className="font-mono text-[11px] w-3.5 shrink-0">{d.score}</span>
      ) : (
        <Tag tone="amber">{d.note}</Tag>
      )}
    </div>
  );
}

export default function Scales() {
  const q = record.qids;
  return (
    <div className="max-w-[1100px]">
      <div className="grid gap-3.5 xl:grid-cols-2 mb-3.5">
        <div className="panelc">
          <div className="flex flex-wrap items-start justify-between gap-3 mb-3.5">
            <div>
              <p className="eyebrow mb-1.5">QIDS, self report, last seven days</p>
              <div className="flex items-baseline gap-2.5">
                <span className="font-serif text-[52px] leading-none">{q.total}</span>
                <Tag tone="amber">{q.band}</Tag>
              </div>
            </div>
            <div className="text-right">
              <p className="text-[11px] text-faint mb-1">Previous intakes</p>
              <p className="font-mono text-[12px] text-dim">
                {q.previous.join("  /  ")} &nbsp;/&nbsp; <span className="text-lime">{q.total}</span>
              </p>
            </div>
          </div>

          <p className="text-[11px] text-faint leading-relaxed mb-2.5">
            Read the shape before the total. This {q.total} is built from sleep, mood and interest, not from somatic
            items.
          </p>

          <div className="flex flex-col gap-2.5">
            {q.domains.map((d) => (
              <DomainRow key={d.name} d={d} />
            ))}
          </div>

          <div className="flex flex-wrap gap-2.5 mt-4 pt-3.5 border-t border-line">
            <button className="pill pill-lime pill-sm h-10">Accept score</button>
            <button className="pill pill-ghost pill-sm h-10">Re rate an item</button>
          </div>
        </div>

        <div className="flex flex-col gap-3.5">
          <div className="panelc">
            <p className="eyebrow mb-2.5">YMRS</p>
            <p className="font-serif text-[26px] leading-tight mb-2">Not generated for this intake</p>
            <p className="text-[12px] text-dim leading-relaxed mb-3">
              Her activation history is positive but no activation is current, and YMRS rates the previous 48 hours.
              Producing a score now would be a number about nothing.
            </p>
            <div className="flex flex-wrap gap-1.5">
              <QRef>B01 yes</QRef>
              <QRef>B03 4 to 6 days</QRef>
              <QRef>no current activation</QRef>
            </div>
          </div>

          <div className="panelc">
            <p className="eyebrow mb-1">Evidence held for the next activation</p>
            <p className="text-[11px] text-faint leading-relaxed mb-3">
              Patient reported detail across the YMRS domains, stored against the historical episode. If she presents
              activated, these seed the proposed rating and you verify each domain.
            </p>
            <div className="flex flex-col gap-2">
              {record.ymrsHeld.map((y) => (
                <div key={y.d} className="flex justify-between items-center gap-3">
                  <span className="text-[12px] text-dim">{y.d}</span>
                  <QRef>{y.r}</QRef>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      <div className="panelc border-dashed">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div>
            <p className="eyebrow mb-1">Verification step, shown for reference</p>
            <p className="text-[11px] text-faint">
              This is how each YMRS domain appears when activation is current. Both your rating and the proposed rating
              are kept.
            </p>
          </div>
          <Tag tone="grey">Inactive for this patient</Tag>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          {[
            { d: "Elevated mood", v: "2", n: "Proposed from B05 and B15" },
            { d: "Speech", v: "4", n: "Proposed from B08, scored 0 to 8" },
          ].map((c) => (
            <div key={c.d} className="border border-line rounded-xl p-3">
              <div className="flex justify-between items-baseline mb-1.5">
                <span className="text-[12px]">{c.d}</span>
                <span className="font-mono text-[12px] text-lime">{c.v}</span>
              </div>
              <p className="text-[11px] text-faint mb-2.5">{c.n}</p>
              <div className="flex gap-2">
                <button className="pill pill-lime pill-sm h-8">Confirm</button>
                <button className="pill pill-ghost pill-sm h-8">Modify</button>
              </div>
            </div>
          ))}
          <div className="border border-caution/40 bg-caution/5 rounded-xl p-3">
            <div className="flex justify-between items-baseline mb-1.5 gap-2">
              <span className="text-[12px]">Appearance</span>
              <span className="font-mono text-[12px] text-caution">no proposal</span>
            </div>
            <p className="text-[11px] text-faint mb-2.5">
              Observation only, Karma will not guess this from self report
            </p>
            <button className="pill pill-purple pill-sm h-8">Rate it yourself</button>
          </div>
        </div>
      </div>
    </div>
  );
}
