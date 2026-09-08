"use client";

import Tag from "@/components/Tag";
import { DegradedNotice, EmptyNote } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";

const LEFT = 30;
const WIDTH = 900;

/** Duration of one episode in years, from whichever unit the model gave. */
function years(e) {
  if (e.months) return e.months / 12;
  if (e.days) return e.days / 365;
  return 0;
}

function axis(aged) {
  const ages = aged.map((e) => e.age);
  const lo = Math.floor(Math.min(...ages)) - 1;
  const hi = Math.max(Math.ceil(Math.max(...ages.map((a, i) => a + years(aged[i])))) + 1, lo + 4);
  const span = hi - lo;
  const step = Math.max(1, Math.round(span / 6));
  const ticks = [];
  for (let a = lo; a <= hi; a += step) ticks.push(a);
  return { lo, hi, span, ticks };
}

export default function Timeline() {
  const { record } = useRecord();
  const { episodes, onsetOrder } = record.timeline;
  const aged = episodes.filter((e) => typeof e.age === "number" && !Number.isNaN(e.age));
  const undated = episodes.filter((e) => !aged.includes(e));
  const lows = episodes.filter((e) => e.kind === "low").length;
  const highs = episodes.filter((e) => e.kind === "high").length;

  const chart = aged.length ? axis(aged) : null;
  const x = (age) => (chart ? LEFT + ((age - chart.lo) / chart.span) * WIDTH : LEFT);

  const sorted = [...aged].sort((a, b) => a.age - b.age);
  let longestWell = 0;
  for (let i = 1; i < sorted.length; i += 1) {
    const gap = sorted[i].age - (sorted[i - 1].age + years(sorted[i - 1]));
    if (gap > longestWell) longestWell = gap;
  }
  const newest = sorted.length ? sorted[sorted.length - 1].age : null;
  const lastYear = newest === null ? 0 : sorted.filter((e) => e.age >= newest - 1).length;

  const ages = aged.map((e) => e.age);
  const spanYears = ages.length ? Math.round(Math.max(...ages) - Math.min(...ages)) : 0;
  const heading = !episodes.length
    ? "No episode history established"
    : episodes.length === 1
      ? "One episode on the record"
      : spanYears >= 1
        ? `${spanYears} years, ${episodes.length} episodes`
        : `${episodes.length} episodes on the record`;

  return (
    <div className="max-w-[1100px]">
      {record.degraded && <DegradedNotice reason={record.degraded_reason} className="mb-4" />}

      <div className="flex flex-wrap items-end justify-between gap-3 mb-3.5">
        <div>
          <h2 className="font-serif text-[24px] lg:text-[27.5px] leading-none">{heading}</h2>
          <p className="text-[12px] text-dim mt-1.5 max-w-[60ch]">
            {episodes.length
              ? "Above the line is raised energy, below is low mood. Bar depth is the reported severity, width is duration."
              : "Karma reconstructs this from what the patient said about past periods. Nothing was said about them in this intake."}
          </p>
        </div>
        {episodes.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {lows > 0 && <Tag tone="purple">Depressive</Tag>}
            {highs > 0 && <Tag tone="lime">Activation</Tag>}
            {episodes.some((e) => e.uncertain) && <Tag tone="grey">Uncertain recall</Tag>}
            {episodes.some((e) => e.risk) && <Tag tone="red">Risk event</Tag>}
          </div>
        )}
      </div>

      {!chart ? (
        <EmptyNote label="Longitudinal history not established" className="mb-3.5">
          The lifetime course was never established, so there is no axis to draw. This is a gap in
          the intake, not a flat history — past episodes, their length and any risk events are all
          still unknown.
        </EmptyNote>
      ) : (
        <div className="panelc px-3 py-2 mb-3.5 overflow-x-auto">
          <svg
            viewBox="0 0 980 250"
            className="w-full min-w-[640px] h-[250px]"
            role="img"
            aria-label="Lifetime mood episode timeline"
          >
            <line x1="30" y1="132" x2="960" y2="132" stroke="rgba(255,255,255,.28)" />
            {chart.ticks.map((a) => (
              <line key={a} x1={x(a)} y1="18" x2={x(a)} y2="212" stroke="rgba(255,255,255,.06)" />
            ))}

            {aged.map((e, i) => {
              const w = e.months ? Math.max(10, e.months * 9) : 10;
              const h = Math.max(14, (e.severity || 0.5) * 90);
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
                  {e.label && (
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
                  )}
                </g>
              );
            })}

            {chart.ticks.map((a) => (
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
      )}

      {undated.length > 0 && (
        <div className="panelc mb-3.5">
          <p className="eyebrow mb-2.5">Episodes with no age given</p>
          <div className="flex flex-col gap-2">
            {undated.map((e, i) => (
              <div key={i} className="flex gap-2.5 items-start">
                <Tag tone={e.kind === "high" ? "lime" : "purple"}>{e.kind === "high" ? "Activation" : "Depressive"}</Tag>
                <span className="text-[11px] text-dim leading-relaxed">
                  {e.label ||
                    (e.days
                      ? `about ${e.days} days`
                      : e.months
                        ? `about ${e.months} months`
                        : "duration not given")}
                  {" — the patient did not place this in time, so it cannot be plotted."}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid gap-3.5 md:grid-cols-2 xl:grid-cols-3">
        <div className="panelc">
          <p className="eyebrow mb-2.5">What the shape shows</p>
          {episodes.length ? (
            <p className="text-[11px] text-dim leading-relaxed">
              {`${lows} depressive ${lows === 1 ? "episode" : "episodes"} and ${highs} ${
                highs === 1 ? "activation" : "activations"
              } on the record.`}{" "}
              {episodes.some((e) => e.uncertain)
                ? "At least one is recalled with uncertainty, so its length should be checked with the patient."
                : ""}{" "}
              {record.direction}
            </p>
          ) : (
            <p className="text-[11px] text-faint leading-relaxed">
              With no episodes established, the course cannot be called episodic or chronic. That
              distinction has to come from you.
            </p>
          )}
        </div>

        <div className="panelc">
          <p className="eyebrow mb-2.5">Order symptoms appeared this time</p>
          {onsetOrder.length ? (
            <div className="flex flex-col gap-2.5">
              {onsetOrder.map((o, i) => (
                <div key={`${o.when}-${i}`} className="flex items-center gap-2.5">
                  <span className="font-mono text-[10px] text-faint w-[50px] shrink-0">{o.when}</span>
                  <span className="flex-1 h-1.5 rounded bg-panel3 overflow-hidden">
                    <span
                      className={`block h-full rounded ${o.alarm ? "bg-alarm" : "bg-pink"}`}
                      style={{ width: `${o.pct}%` }}
                    />
                  </span>
                  <span className="text-[10px] text-dim w-[76px] shrink-0">{o.what}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-[11px] text-faint leading-relaxed">
              The patient gave no sequence, so the order the symptoms appeared in is unknown. Which
              symptom came first often separates a primary mood episode from a reactive one.
            </p>
          )}
        </div>

        <div className="panelc">
          <p className="eyebrow mb-2.5">Between episodes</p>
          {sorted.length > 1 ? (
            <>
              <p className="text-[11px] text-dim leading-relaxed mb-3">
                Measured from the dated episodes above. Long well intervals argue against persistent
                depressive disorder and against cyclothymia.
              </p>
              <div className="flex items-center gap-2.5 mb-2">
                <span className="font-mono text-[10px] text-faint w-[86px] shrink-0">longest well</span>
                <span className="flex-1 h-1.5 rounded bg-panel3 overflow-hidden">
                  <span
                    className="block h-full rounded bg-green"
                    style={{ width: `${Math.min(100, (longestWell / 5) * 100)}%` }}
                  />
                </span>
                <span className="text-[10px] text-dim">
                  {longestWell >= 1 ? `${longestWell.toFixed(1)} yrs` : `${Math.round(longestWell * 12)} mo`}
                </span>
              </div>
              <div className="flex items-center gap-2.5">
                <span className="font-mono text-[10px] text-faint w-[86px] shrink-0">episodes 12 mo</span>
                <span className="flex-1 h-1.5 rounded bg-panel3 overflow-hidden">
                  <span
                    className="block h-full rounded bg-lime"
                    style={{ width: `${Math.min(100, (lastYear / 4) * 100)}%` }}
                  />
                </span>
                <span className="text-[10px] text-dim">{lastYear}</span>
              </div>
              <p className="text-[10px] text-faint mt-2.5">
                {lastYear >= 4
                  ? "Four or more in twelve months meets the rapid cycling threshold."
                  : "Fewer than four in twelve months does not reach rapid cycling."}
              </p>
            </>
          ) : (
            <p className="text-[11px] text-faint leading-relaxed">
              Fewer than two dated episodes, so well intervals cannot be measured. Nothing here
              rules cyclothymia or a persistent course in or out.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
