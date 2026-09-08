"use client";

import { useEffect, useState } from "react";
import Tag from "@/components/Tag";
import { DegradedNotice, NotPersistedNotice } from "@/components/DoctorStates";
import { useRecord } from "@/components/RecordContext";
import { storedUser } from "@/lib/api";
import { formatStamp } from "@/lib/doctorFormat";

const decisions = [
  { key: "confirm", label: "Confirm as proposed", cls: "pill-lime" },
  { key: "modify", label: "Modify", cls: "pill-purple" },
  { key: "reject", label: "Reject", cls: "pill-ghost" },
];

const REVIEW_ITEMS = [
  "Symptom evidence and duration",
  "Episode timeline and longitudinal history",
  "Risk assessment and disposition",
  "QIDS profile",
  "Transcript of what was actually asked",
];

export default function SignOff() {
  const { record, patient, sessionId, viewRole } = useRecord();
  const [decision, setDecision] = useState("confirm");
  const [reason, setReason] = useState("");
  const [reviewed, setReviewed] = useState([]);
  const [submitted, setSubmitted] = useState(false);
  const [user, setUser] = useState(null);
  const needsReason = decision !== "confirm";
  const lead = record.differential[0];
  const q = record.qids;
  const safety = record.safety;

  useEffect(() => {
    setUser(storedUser.get());
  }, []);

  function toggle(item) {
    setReviewed((prev) => (prev.includes(item) ? prev.filter((x) => x !== item) : [...prev, item]));
  }

  const tags = [];
  if (safety && safety.level !== "clear") {
    tags.push({ tone: safety.level === "red" ? "red" : "amber", label: safety.headline });
  }
  if (q.total !== null && q.total !== undefined) tags.push({ tone: "lime", label: `QIDS ${q.total}` });
  else tags.push({ tone: "grey", label: "QIDS not scorable" });
  if (lead) tags.push({ tone: "purple", label: `${lead.anchors || 0} of 5 anchors` });
  record.ruledOut
    .filter((r) => r.tone === "amber")
    .slice(0, 2)
    .forEach((r) => tags.push({ tone: "amber", label: r.text }));

  return (
    <div className="max-w-[1100px] grid gap-3.5 xl:grid-cols-[1fr_320px]">
      <div>
        {record.degraded && <DegradedNotice reason={record.degraded_reason} className="mb-3.5" />}

        <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
          <div>
            <h2 className="font-serif text-[26px] lg:text-[29.5px] leading-none">Your decision, on the record</h2>
            <p className="text-[12px] text-dim mt-1.5 max-w-[64ch]">
              Karma&apos;s output stays frozen underneath whatever you decide. Both versions are kept for
              validation.
            </p>
          </div>
          {patient?.created_at ? <Tag tone="grey">Session opened {formatStamp(patient.created_at)}</Tag> : null}
        </div>

        <div className="panelc mb-3.5">
          <p className="eyebrow mb-2.5">Karma proposed</p>
          {lead ? (
            <>
              <p className="font-serif text-[22px] lg:text-[25px] leading-tight mb-2.5">{lead.name}</p>
              <div className="flex flex-wrap gap-1.5">
                {tags.map((t, i) => (
                  <Tag key={`${t.label}-${i}`} tone={t.tone}>
                    {t.label}
                  </Tag>
                ))}
              </div>
            </>
          ) : (
            <>
              <p className="font-serif text-[22px] lg:text-[25px] leading-tight mb-2.5">
                Nothing is being proposed
              </p>
              <p className="text-[11px] text-dim leading-relaxed">
                Karma produced no ranked differential for this intake, so there is no proposal to
                confirm or reject. Anything you record below is entirely your own conclusion.
              </p>
            </>
          )}
        </div>

        <div className="grid gap-3.5 md:grid-cols-2 mb-3.5">
          <div className="panelc">
            <p className="eyebrow mb-2.5">Reviewed</p>
            <div className="flex flex-col gap-2">
              {REVIEW_ITEMS.map((text) => {
                const done = reviewed.includes(text);
                return (
                  <button key={text} onClick={() => toggle(text)} className="flex gap-2.5 items-start text-left">
                    <Tag tone={done ? "green" : "amber"}>{done ? "Read" : "Pending"}</Tag>
                    <span className="text-[11px] text-dim leading-relaxed">{text}</span>
                  </button>
                );
              })}
            </div>
            <p className="text-[10px] text-faint leading-relaxed mt-3">
              Tick each section you have actually read. This list is yours — Karma does not know what
              you looked at.
            </p>
          </div>

          <div className="panelc">
            <p className="eyebrow mb-2.5">Still unresolved when you sign</p>
            {record.unresolved.length ? (
              <>
                <div className="flex flex-col gap-2">
                  {record.unresolved.map((u) => (
                    <div key={u.code} className="flex gap-2.5 items-start">
                      <Tag tone="amber">{u.code}</Tag>
                      <span className="text-[11px] text-dim leading-relaxed">{u.text}</span>
                    </div>
                  ))}
                </div>
                <p className="text-[10px] text-faint leading-relaxed mt-3">
                  These are written into the record alongside your decision so the next clinician sees
                  what was open at the time.
                </p>
              </>
            ) : (
              <p className="text-[11px] text-faint leading-relaxed">
                No core item is outstanding. Nothing on the required spine was left unanswered.
              </p>
            )}
          </div>
        </div>

        <div className="panelc border-line2">
          <p className="eyebrow mb-3">Your decision</p>
          <div className="flex flex-wrap gap-2.5 mb-4">
            {decisions.map((d) => (
              <button
                key={d.key}
                onClick={() => {
                  setDecision(d.key);
                  setSubmitted(false);
                }}
                className={`pill h-11 text-[10px] ${decision === d.key ? d.cls : "pill-ghost opacity-60"}`}
              >
                {d.label}
              </button>
            ))}
          </div>

          <label htmlFor="signoff-reason" className="eyebrow block mb-2">
            What changed your conclusion{needsReason ? ", required" : ", optional when you confirm"}
          </label>
          <textarea
            id="signoff-reason"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={4}
            placeholder={
              needsReason
                ? "Say what you disagreed with and what you concluded instead."
                : "Optional — anything worth recording alongside the confirmation."
            }
            className="w-full rounded-xl border border-line bg-panel2 px-4 py-3.5 text-[11.5px] leading-relaxed text-dim outline-none focus:border-line2 resize-y placeholder:text-faint"
          />

          {needsReason && !reason.trim() && (
            <p className="text-[10px] text-caution mt-2">
              A reason is required whenever you do not agree with the proposal.
            </p>
          )}

          {submitted && (
            <NotPersistedNotice className="mt-3.5">
              {`Recorded locally as "${decisions.find((d) => d.key === decision)?.label}" for session ${sessionId}. There is no sign-off endpoint yet, so nothing has been written to the record or the validation set.`}
            </NotPersistedNotice>
          )}
        </div>
      </div>

      <aside className="flex flex-col gap-3">
        <p className="eyebrow">What gets written</p>
        {[
          ["To their clinical record", "Your confirmed diagnosis, severity, specifiers, risk status, plan and review date."],
          [
            "To the validation set",
            "Karma's frozen output, your decision, whether they agreed, and the reason you gave. This is the comparison that the 500 case study counts.",
          ],
          [
            "Back to their app",
            "Nothing diagnostic. They see only that you have reviewed their answers and the time of their next appointment.",
          ],
        ].map(([t, b]) => (
          <div key={t} className="border border-line rounded-xl p-3.5">
            <p className="eyebrow mb-1.5">{t}</p>
            <p className="text-[11px] text-dim leading-relaxed">{b}</p>
          </div>
        ))}
        <div className="border border-line rounded-xl p-3.5">
          <p className="eyebrow mb-1.5">Audit entry</p>
          <p className="text-[11px] text-dim leading-relaxed">
            {user?.name || "Signed-in clinician"} ({viewRole || user?.role || "role unknown"}), session{" "}
            <span className="font-mono">{sessionId}</span>. Audit entries are not stored yet, so this
            line is what would be written.
          </p>
        </div>
        <button
          onClick={() => setSubmitted(true)}
          disabled={needsReason && !reason.trim()}
          className="pill pill-lime w-full disabled:opacity-40 disabled:cursor-not-allowed"
        >
          Sign and close
        </button>
      </aside>
    </div>
  );
}
