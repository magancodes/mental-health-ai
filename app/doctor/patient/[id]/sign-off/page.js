"use client";

import { useState } from "react";
import Tag from "@/components/Tag";
import { record, clinician } from "@/lib/data";

const decisions = [
  { key: "confirm", label: "Confirm as proposed", cls: "pill-lime" },
  { key: "modify", label: "Modify", cls: "pill-purple" },
  { key: "reject", label: "Reject", cls: "pill-ghost" },
];

const seedReason =
  "Agree with Bipolar II. Sister confirmed by phone that Meera was visibly different for about five days in June, which resolves B04. Keeping severe and anxious distress. Starting a mood stabiliser, holding antidepressants, TSH and full blood count sent, reviewing in 72 hours with her sister present.";

export default function SignOff() {
  const [decision, setDecision] = useState("confirm");
  const [reason, setReason] = useState(seedReason);
  const [signed, setSigned] = useState(false);
  const needsReason = decision !== "confirm";

  return (
    <div className="max-w-[1100px] grid gap-3.5 xl:grid-cols-[1fr_320px]">
      <div>
        <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
          <div>
            <h2 className="font-serif text-[28px] lg:text-[32px] leading-none">Your decision, on the record</h2>
            <p className="text-[13px] text-dim mt-1.5 max-w-[64ch]">
              Karma's output stays frozen underneath whatever you decide. Both versions are kept for validation.
            </p>
          </div>
          <Tag tone="grey">Frozen 3 Sep, 10:22</Tag>
        </div>

        <div className="panelc mb-3.5">
          <p className="eyebrow mb-2.5">Karma proposed</p>
          <p className="font-serif text-[24px] lg:text-[27px] leading-tight mb-2.5">
            Bipolar II disorder, current episode depressed, severe, with anxious distress
          </p>
          <div className="flex flex-wrap gap-1.5">
            <Tag tone="purple">Lifetime hypomania, unconfirmed baseline change</Tag>
            <Tag tone="amber">Melancholic features partial</Tag>
            <Tag tone="red">Active suicidal ideation with plan, no intent</Tag>
            <Tag tone="lime">QIDS 18</Tag>
            <Tag tone="grey">Thyroid unexcluded</Tag>
          </div>
        </div>

        <div className="grid gap-3.5 md:grid-cols-2 mb-3.5">
          <div className="panelc">
            <p className="eyebrow mb-2.5">Reviewed</p>
            <div className="flex flex-col gap-2">
              {[
                ["green", "Read", "Symptom evidence and duration"],
                ["green", "Read", "Episode timeline and longitudinal history"],
                ["green", "Read", "Risk assessment and disposition"],
                ["green", "Read", "QIDS profile, accepted at 18"],
                ["amber", "Pending", "Family history weighting"],
              ].map(([tone, label, text]) => (
                <div key={text} className="flex gap-2.5 items-start">
                  <Tag tone={tone}>{label}</Tag>
                  <span className="text-[12px] text-dim leading-relaxed">{text}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="panelc">
            <p className="eyebrow mb-2.5">Still unresolved when you sign</p>
            <div className="flex flex-col gap-2">
              {record.unresolved.map((u) => (
                <div key={u.code} className="flex gap-2.5 items-start">
                  <Tag tone="amber">{u.code}</Tag>
                  <span className="text-[12px] text-dim leading-relaxed">{u.text}</span>
                </div>
              ))}
            </div>
            <p className="text-[11px] text-faint leading-relaxed mt-3">
              These are written into the record alongside your decision so the next clinician sees what was open at the
              time.
            </p>
          </div>
        </div>

        <div className="panelc border-line2">
          <p className="eyebrow mb-3">Your decision</p>
          <div className="flex flex-wrap gap-2.5 mb-4">
            {decisions.map((d) => (
              <button
                key={d.key}
                onClick={() => setDecision(d.key)}
                className={`pill h-11 text-[11px] ${
                  decision === d.key ? d.cls : "pill-ghost opacity-60"
                }`}
              >
                {d.label}
              </button>
            ))}
          </div>

          <label className="eyebrow block mb-2">
            What changed your conclusion{needsReason ? ", required" : ", optional when you confirm"}
          </label>
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={4}
            className="w-full rounded-xl border border-line bg-panel2 px-4 py-3.5 text-[12.5px] leading-relaxed text-dim outline-none focus:border-line2 resize-y"
          />

          {signed && (
            <div className="mt-3.5 rounded-xl border border-green/30 bg-green/5 px-4 py-3">
              <p className="text-[12.5px] text-green">
                Signed by {clinician.name}, {clinician.reg}. Record locked and written to the validation set.
              </p>
            </div>
          )}
        </div>
      </div>

      <aside className="flex flex-col gap-3">
        <p className="eyebrow">What gets written</p>
        {[
          ["To her clinical record", "Your confirmed diagnosis, severity, specifiers, risk status, plan and review date."],
          [
            "To the validation set",
            "Karma's frozen output, your decision, whether they agreed, and the reason you gave. This is the comparison that the 500 case study counts.",
          ],
          [
            "Back to her app",
            "Nothing diagnostic. She sees only that you have reviewed her answers and the time of her next appointment.",
          ],
        ].map(([t, b]) => (
          <div key={t} className="border border-line rounded-xl p-3.5">
            <p className="eyebrow mb-1.5">{t}</p>
            <p className="text-[12px] text-dim leading-relaxed">{b}</p>
          </div>
        ))}
        <div className="border border-green/30 bg-green/5 rounded-xl p-3.5">
          <p className="eyebrow mb-1.5 text-green">Audit entry</p>
          <p className="text-[12px] text-dim leading-relaxed">
            {clinician.reg}, 3 Sep 2026 10:31, rules version 1.4.0, model version mood 2a.7.
          </p>
        </div>
        <button
          onClick={() => setSigned(true)}
          disabled={needsReason && !reason.trim()}
          className="pill pill-lime w-full disabled:opacity-40 disabled:cursor-not-allowed"
        >
          {signed ? "Signed" : "Sign and close"}
        </button>
      </aside>
    </div>
  );
}
