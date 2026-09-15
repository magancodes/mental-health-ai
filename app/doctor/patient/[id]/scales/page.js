"use client";

import { useState } from "react";
import Tag, { QRef } from "@/components/Tag";
import { DegradedNotice, NotPersistedNotice } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";
import { doctorApi } from "@/lib/api";

function DomainRow({ d }) {
  const scored = d.score !== null && d.score !== undefined;
  return (
    <div className="flex items-center gap-2.5">
      <span className={`text-[11px] w-[110px] shrink-0 ${d.alarm ? "text-[#FF8875]" : "text-dim"}`}>{d.name}</span>
      <span className="flex gap-[3px] flex-1">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className={`flex-1 h-2.5 rounded-sm ${
              scored && i < d.score ? (d.alarm ? "bg-alarm" : "bg-purple") : "bg-panel3"
            }`}
          />
        ))}
      </span>
      {scored ? (
        <span className="font-mono text-[10px] w-3.5 shrink-0">{d.score}</span>
      ) : (
        <Tag tone="amber">{d.note || "Not asked"}</Tag>
      )}
    </div>
  );
}

export default function Scales() {
  const { record, sessionId } = useRecord();
  const q = record.qids;
  const held = record.ymrsHeld;
  const [notice, setNotice] = useState("");
  const [saved, setSaved] = useState("");

  async function annotate(action, extra) {
    if (!sessionId) return;
    try {
      await doctorApi.annotate(sessionId, { action, ...(extra || {}) });
      setNotice("");
      setSaved(action === "accept" ? "Score accepted on the record." : "Annotation saved on the record.");
    } catch (err) {
      setSaved("");
      setNotice(err?.message || "Could not save that annotation.");
    }
  }
  const scorable = q.total !== null && q.total !== undefined;
  const scoredDomains = q.domains.filter((d) => d.score !== null && d.score !== undefined);

  return (
    <div className="max-w-[1100px]">
      {record.degraded && <DegradedNotice reason={record.degraded_reason} className="mb-3.5" />}

      <div className="grid gap-3.5 xl:grid-cols-2 mb-3.5">
        <div className="panelc">
          <div className="flex flex-wrap items-start justify-between gap-3 mb-3.5">
            <div>
              <p className="eyebrow mb-1.5">QIDS, self report, last seven days</p>
              <div className="flex items-baseline gap-2.5">
                <span className="font-serif text-[48px] leading-none">{scorable ? q.total : "--"}</span>
                <Tag tone={scorable ? "amber" : "grey"}>{q.band || "Not scorable"}</Tag>
              </div>
            </div>
            <div className="text-right max-w-[190px]">
              <p className="text-[10px] text-faint mb-1">Previous intakes</p>
              <p className="text-[10px] text-faint leading-relaxed">
                No earlier intake is stored yet, so there is no trend to read.
              </p>
            </div>
          </div>

          <p className="text-[10px] text-faint leading-relaxed mb-2.5">
            {scorable
              ? `Read the shape before the total. This ${q.total} is built from ${scoredDomains.length} scored ${
                  scoredDomains.length === 1 ? "domain" : "domains"
                } — the unscored ones below were never asked.`
              : "Fewer than five domains were answerable, so no total is produced. A number here would be a score about nothing."}
          </p>

          {q.domains.length ? (
            <div className="flex flex-col gap-2.5">
              {q.domains.map((d) => (
                <DomainRow key={d.name} d={d} />
              ))}
            </div>
          ) : (
            <p className="text-[11px] text-faint leading-relaxed">
              No QIDS domain has been established yet. The nine domains fill in as the intake covers
              sleep, mood, interest, appetite, concentration, self view, suicidal thoughts, energy
              and psychomotor change.
            </p>
          )}

          {q.domains.length > 0 && (
            <div className="flex flex-wrap gap-2.5 mt-4 pt-3.5 border-t border-line">
              <button
                onClick={() => annotate("accept", { score: q.total })}
                className="pill pill-lime pill-sm h-10"
              >
                Accept score
              </button>
              <button
                onClick={() => annotate("rerate", { comment: "clinician will re-rate" })}
                className="pill pill-ghost pill-sm h-10"
              >
                Re rate an item
              </button>
            </div>
          )}

          {notice && <NotPersistedNotice className="mt-3">{notice}</NotPersistedNotice>}
          {saved && !notice && (
            <p className="text-[11px] text-dim mt-3">{saved}</p>
          )}
        </div>

        <div className="flex flex-col gap-3.5">
          <div className="panelc">
            <p className="eyebrow mb-2.5">YMRS</p>
            <p className="font-serif text-[24px] leading-tight mb-2">Not generated for this intake</p>
            <p className="text-[11px] text-dim leading-relaxed mb-3">
              {held.length
                ? "Activation is reported in the history but none is current, and YMRS rates the previous 48 hours. Producing a score now would be a number about nothing."
                : "No activation was reported, so no YMRS items are held and nothing is proposed. That is an unscreened pathway rather than a negative one."}
            </p>
            {held.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                <QRef>no current activation</QRef>
                <QRef>{`${held.length} domains touched`}</QRef>
              </div>
            )}
          </div>

          <div className="panelc">
            <p className="eyebrow mb-1">Evidence held for the next activation</p>
            <p className="text-[10px] text-faint leading-relaxed mb-3">
              {held.length
                ? "Patient reported detail across the YMRS domains, stored against the historical episode. If they present activated, these seed the proposed rating and you verify each domain."
                : "Nothing is held. Until activation is reported there is no domain detail to carry forward."}
            </p>
            {held.length > 0 && (
              <div className="flex flex-col gap-2">
                {held.map((y, i) => (
                  <div key={`${y.d}-${i}`} className="flex justify-between items-center gap-3">
                    <span className="text-[11px] text-dim">{y.d}</span>
                    {y.r ? <QRef>{y.r}</QRef> : <span className="text-[10px] text-faint">no citation</span>}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {held.length > 0 && (
        <div className="panelc border-dashed">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
            <div>
              <p className="eyebrow mb-1">Verification step, shown for reference</p>
              <p className="text-[10px] text-faint">
                This is how each held domain appears when activation is current. Karma proposes no
                number from self report — you rate it, and both ratings are kept.
              </p>
            </div>
            <Tag tone="grey">Inactive for this patient</Tag>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            {held.slice(0, 2).map((y, i) => (
              <div key={`${y.d}-card-${i}`} className="border border-line rounded-xl p-3">
                <div className="flex justify-between items-baseline mb-1.5 gap-2">
                  <span className="text-[11px]">{y.d}</span>
                  <span className="font-mono text-[11px] text-caution">no proposal</span>
                </div>
                <p className="text-[10px] text-faint mb-2.5">{y.r || "held from the history"}</p>
                <button
                  onClick={() => annotate("ymrs", { domain: y.d })}
                  className="pill pill-purple pill-sm h-8"
                >
                  Rate it yourself
                </button>
              </div>
            ))}
            <div className="border border-caution/40 bg-caution/5 rounded-xl p-3">
              <div className="flex justify-between items-baseline mb-1.5 gap-2">
                <span className="text-[11px]">Appearance</span>
                <span className="font-mono text-[11px] text-caution">no proposal</span>
              </div>
              <p className="text-[10px] text-faint mb-2.5">
                Observation only, Karma will not guess this from self report
              </p>
              <button
                onClick={() => annotate("ymrs", { domain: "Appearance" })}
                className="pill pill-purple pill-sm h-8"
              >
                Rate it yourself
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
