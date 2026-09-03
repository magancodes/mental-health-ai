import { QRef } from "@/components/Tag";
import Tag from "@/components/Tag";
import { record } from "@/lib/data";

const MIN = 21;
const SPAN = 14;
const x = (age) => 30 + ((age - MIN) / SPAN) * 900;

export default function Timeline() {
  const eps = record.timeline.episodes;

  return (
    <div className="max-w-[1100px]">
      <div className="flex flex-wrap items-end justify-between gap-3 mb-3.5">
        <div>
          <h2 className="font-serif text-[26px] lg:text-[30px] leading-none">Fourteen years, five episodes</h2>
          <p className="text-[13px] text-dim mt-1.5 max-w-[60ch]">
            Above the line is raised energy, below is low mood. Bar depth is her reported severity, width is duration.
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <Tag tone="purple">Depressive</Tag>
          <Tag tone="lime">Activation</Tag>
          <Tag tone="grey">Uncertain recall</Tag>
          <Tag tone="red">Risk event</Tag>
        </div>
      </div>

      <div className="panelc px-3 py-2 mb-3.5 overflow-x-auto">
        <svg viewBox="0 0 980 250" className="w-full min-w-[640px] h-[250px]" role="img" aria-label="Lifetime mood episode timeline">
          <line x1="30" y1="132" x2="960" y2="132" stroke="rgba(255,255,255,.28)" />
          {[22, 24, 26, 28, 30, 32, 34].map((a) => (
            <line key={a} x1={x(a)} y1="18" x2={x(a)} y2="212" stroke="rgba(255,255,255,.06)" />
          ))}

          {eps.map((e, i) => {
            const w = e.months ? Math.max(10, e.months * 9) : 10;
            const h = Math.max(14, e.severity * 90);
            const left = x(e.age);
            if (e.kind === "low") {
              return (
                <g key={i}>
                  <rect
                    x={left}
                    y={132}
                    width={w}
                    height={h}
                    rx="5"
                    fill="#6B3DF5"
                    opacity={e.current ? 1 : 0.85}
                    stroke={e.current ? "#DCF35A" : "none"}
                    strokeWidth={e.current ? 1.6 : 0}
                  />
                  {e.risk && (
                    <>
                      <circle cx={left + w / 2} cy={132 + h + 12} r="6" fill="#FF5A45" />
                      <text
                        x={left + w / 2}
                        y={132 + h + 33}
                        fill="#9C9AA2"
                        fontFamily="var(--font-mono), monospace"
                        fontSize="9"
                        textAnchor="middle"
                      >
                        {e.risk}
                      </text>
                    </>
                  )}
                  {e.label && (
                    <text
                      x={left + w / 2}
                      y={132 + h + 16}
                      fill="#DCF35A"
                      fontFamily="var(--font-mono), monospace"
                      fontSize="9"
                      textAnchor="middle"
                    >
                      {e.label}
                    </text>
                  )}
                </g>
              );
            }
            return (
              <g key={i}>
                <rect
                  x={left}
                  y={132 - h}
                  width={e.uncertain ? 9 : 11}
                  height={h}
                  rx="4"
                  fill={e.uncertain ? "none" : "#DCF35A"}
                  stroke={e.uncertain ? "#DCF35A" : "none"}
                  strokeWidth={e.uncertain ? 1.6 : 0}
                  strokeDasharray={e.uncertain ? "3 2" : undefined}
                />
                <text
                  x={left + 5}
                  y={132 - h - 8}
                  fill="#DCF35A"
                  fontFamily="var(--font-mono), monospace"
                  fontSize="9"
                  textAnchor="middle"
                >
                  {e.label}
                </text>
              </g>
            );
          })}

          {[22, 24, 26, 28, 30, 32, 34].map((a) => (
            <text
              key={a}
              x={x(a)}
              y="20"
              fill="#6A6870"
              fontFamily="var(--font-mono), monospace"
              fontSize="10"
              textAnchor="middle"
            >
              {a}
            </text>
          ))}
          <text x="30" y="20" fill="#6A6870" fontFamily="var(--font-mono), monospace" fontSize="9">
            age
          </text>
        </svg>
      </div>

      <div className="grid gap-3.5 md:grid-cols-2 xl:grid-cols-3">
        <div className="panelc">
          <p className="eyebrow mb-2.5">What the shape shows</p>
          <p className="text-[12px] text-dim leading-relaxed">
            Episodic, with clear return to baseline between them. Three of the five episodes are depressive and two are
            short activations, both under a week. That pattern sits with Bipolar II rather than Bipolar I or a chronic
            course.
          </p>
          <div className="flex flex-wrap gap-1 mt-2.5">
            <QRef>E01 to E06</QRef>
            <QRef>E02 yes</QRef>
            <QRef>CR02 episodic</QRef>
          </div>
        </div>

        <div className="panelc">
          <p className="eyebrow mb-2.5">Order symptoms appeared this time</p>
          <div className="flex flex-col gap-2.5">
            {record.timeline.onsetOrder.map((o) => (
              <div key={o.when} className="flex items-center gap-2.5">
                <span className="font-mono text-[11px] text-faint w-[50px] shrink-0">{o.when}</span>
                <span className="flex-1 h-1.5 rounded bg-panel3 overflow-hidden">
                  <span
                    className={`block h-full rounded ${o.alarm ? "bg-alarm" : "bg-pink"}`}
                    style={{ width: `${o.pct}%` }}
                  />
                </span>
                <span className="text-[11px] text-dim w-[76px] shrink-0">{o.what}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="panelc">
          <p className="eyebrow mb-2.5">Between episodes</p>
          <p className="text-[12px] text-dim leading-relaxed mb-3">
            She reports feeling mostly like herself for stretches of a year or more, which argues against persistent
            depressive disorder and against cyclothymia.
          </p>
          <div className="flex items-center gap-2.5 mb-2">
            <span className="font-mono text-[11px] text-faint w-[86px] shrink-0">longest well</span>
            <span className="flex-1 h-1.5 rounded bg-panel3 overflow-hidden">
              <span className="block h-full rounded bg-green" style={{ width: "84%" }} />
            </span>
            <span className="text-[11px] text-dim">3 yrs</span>
          </div>
          <div className="flex items-center gap-2.5">
            <span className="font-mono text-[11px] text-faint w-[86px] shrink-0">episodes 12 mo</span>
            <span className="flex-1 h-1.5 rounded bg-panel3 overflow-hidden">
              <span className="block h-full rounded bg-lime" style={{ width: "26%" }} />
            </span>
            <span className="text-[11px] text-dim">2</span>
          </div>
          <p className="text-[11px] text-faint mt-2.5">Two in twelve months does not reach rapid cycling.</p>
        </div>
      </div>
    </div>
  );
}
