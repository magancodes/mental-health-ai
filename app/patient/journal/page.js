"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import Tag from "@/components/Tag";
import {
  activeSession,
  assignedClinician,
  forceNewIntake,
  patientApi,
  storedUser,
  token,
} from "@/lib/api";

function partsFrom(ts) {
  const d = new Date((ts || 0) * 1000);
  if (Number.isNaN(d.getTime())) return { m: "", d: "—", time: "" };
  return {
    m: d.toLocaleString(undefined, { month: "short" }).toUpperCase(),
    d: String(d.getDate()).padStart(2, "0"),
    time: d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", hour12: false }),
  };
}

function firstNameOf(user) {
  const name = String(user?.name || "").trim();
  if (!name) return null;
  return name.split(/\s+/)[0];
}

export default function JournalPage() {
  const [entries, setEntries] = useState([]);
  const [clinician, setClinician] = useState(null);
  const [status, setStatus] = useState("loading");
  const [hasOpenIntake, setHasOpenIntake] = useState(false);
  const [greeting, setGreeting] = useState(null);
  const [discardTarget, setDiscardTarget] = useState(null);
  const [discardBusy, setDiscardBusy] = useState(false);
  const [discardError, setDiscardError] = useState("");

  useEffect(() => {
    setGreeting(firstNameOf(storedUser.get()));
    // Drop a stale "new session" flag if the user bounced back here.
    forceNewIntake.set(false);
    const saved = assignedClinician.get();
    if (saved?.name) setClinician(saved);
    if (!token.get()) {
      setStatus("ready");
      return;
    }
    Promise.all([
      patientApi.journal(),
      token.get() ? patientApi.intakeStatus().catch(() => null) : Promise.resolve(null),
    ])
      .then(([data, intake]) => {
        setEntries(Array.isArray(data?.entries) ? data.entries : []);
        if (data?.clinician) {
          setClinician(data.clinician);
          assignedClinician.set(data.clinician);
        }
        setHasOpenIntake(Boolean(intake?.has_open_intake));
        setStatus("ready");
      })
      .catch(() => setStatus("ready"));
  }, []);

  function beginNewSession() {
    forceNewIntake.set(true);
  }

  async function confirmDiscard() {
    if (!discardTarget?.id || discardBusy) return;
    setDiscardBusy(true);
    setDiscardError("");
    try {
      const result = await patientApi.discardSession(discardTarget.id);
      if (activeSession.get() === discardTarget.id) activeSession.clear();
      setEntries((prev) => prev.filter((e) => e.id !== discardTarget.id));
      setHasOpenIntake(Boolean(result?.has_open_intake));
      setDiscardTarget(null);
    } catch (err) {
      setDiscardError(err?.message || "Could not discard that session.");
    } finally {
      setDiscardBusy(false);
    }
  }

  const finished = !hasOpenIntake && entries.some((e) => e.complete);

  return (
    <PatientShell>
      <PatientBar left="Journal" leftHref="/patient/journal" muted={false} />
      <div className="px-5">
        <p className="eyebrow mb-1.5">Journal</p>
        <h1 className="font-serif text-[37px] leading-none mt-0 mb-5">
          {greeting ? `Hi, ${greeting}` : "Journal"}
        </h1>
      </div>

      <div className="flex-1 overflow-y-auto px-5 pb-6">
        {status === "loading" && <p className="text-[12px] text-dim">Loading your intakes…</p>}

        {status === "ready" && entries.length === 0 && (
          <p className="text-[13px] text-dim leading-relaxed mb-6">
            Finished intakes with your clinician show up here. Nothing has been recorded for you yet.
          </p>
        )}

        {entries.map((e) => {
          const when = partsFrom(e.created_at);
          return (
            <div key={e.id} className="flex gap-3.5 mb-3.5">
              <div className="shrink-0 w-11 text-center relative">
                <p className="font-mono text-[9px] text-faint tracking-[0.1em]">{when.m}</p>
                <p className="font-serif text-2xl leading-tight">{when.d}</p>
                <span className="absolute left-1/2 top-14 bottom-[-14px] w-px bg-line -translate-x-1/2" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="grid grid-cols-[1.4fr_1fr] gap-2.5">
                  <div className="rounded-card bg-panel p-3.5">
                    <p className="eyebrow mb-2">What we covered</p>
                    <p className="font-serif text-[17px] leading-snug">{e.topic}</p>
                    {e.note ? (
                      <p className="text-[12px] text-dim leading-relaxed mt-2.5 whitespace-pre-wrap">
                        {e.note}
                      </p>
                    ) : null}
                  </div>
                  <div className="rounded-card bg-panel p-3.5">
                    <p className="eyebrow mb-2.5">Time</p>
                    <p className="font-serif text-2xl leading-none mb-2">{when.time}</p>
                    <Tag tone={e.complete ? "lime" : "amber"}>{e.complete ? "Finished" : "In progress"}</Tag>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setDiscardError("");
                    setDiscardTarget(e);
                  }}
                  className="mt-2 font-mono text-[9px] tracking-[0.12em] uppercase text-faint hover:text-[#FF8875]"
                >
                  Discard session
                </button>
              </div>
            </div>
          );
        })}

        <div className="flex gap-3.5">
          <div className="shrink-0 w-11 text-center">
            <p className="font-mono text-[9px] text-faint tracking-[0.1em]">NOW</p>
            <p className="font-serif text-2xl leading-tight">·</p>
          </div>
          <div className="flex-1 rounded-card bg-purple text-white p-4 relative overflow-hidden">
            <svg width="90" height="90" viewBox="0 0 90 90" className="absolute -right-3 -bottom-4 opacity-85" aria-hidden="true">
              <circle cx="45" cy="45" r="30" fill="#DCF35A" />
              <path d="M45 15a30 30 0 0 1 0 60z" fill="#F2A3D6" />
            </svg>
            <p className="font-mono text-[9px] tracking-[0.14em] uppercase opacity-70 mb-2">Your clinician</p>
            <p className="font-serif text-[24px] leading-tight max-w-[14ch]">
              {clinician?.name ? `Linked with ${clinician.name}` : "Pick your clinician before the next intake"}
            </p>
          </div>
        </div>
      </div>

      <div className="px-5 pb-6 shrink-0 space-y-2.5">
        {hasOpenIntake ? (
          <Link href={clinician?.id ? "/patient/session" : "/patient/clinician"}>
            <button className="pill pill-lime w-full">Continue my intake</button>
          </Link>
        ) : finished ? (
          <>
            <p className="text-center text-[12px] text-dim leading-relaxed px-2 mb-1">
              Your intake is finished. Your clinician has what they need before your visit.
            </p>
            <Link href="/patient/clinician?new=1" onClick={beginNewSession}>
              <button className="pill pill-lime w-full">Start a new session</button>
            </Link>
          </>
        ) : (
          <Link
            href={clinician?.id ? "/patient/session" : "/patient/clinician"}
            onClick={() => {
              if (!clinician?.id) beginNewSession();
            }}
          >
            <button className="pill pill-lime w-full">Start my intake</button>
          </Link>
        )}
      </div>

      {discardTarget && (
        <div className="fixed inset-0 z-50 flex justify-center">
          <div className="w-full max-w-[430px] relative">
            <button
              type="button"
              className="absolute inset-0 bg-black/55"
              onClick={() => !discardBusy && setDiscardTarget(null)}
              aria-label="Close"
            />
            <div className="absolute left-0 right-0 bottom-0 rounded-t-[28px] bg-panel border-t border-line px-5 pt-4 pb-8">
              <div className="w-10 h-1 rounded-full bg-line2 mx-auto mb-4" />
              <p className="font-serif text-[26px] leading-tight mb-2">Discard this session?</p>
              <p className="text-[13px] text-dim leading-relaxed mb-5">
                Removes it from your journal and from your clinician&apos;s view. This cannot be undone.
              </p>
              {discardError ? <p className="text-[12px] text-[#FF8875] mb-3">{discardError}</p> : null}
              <button
                type="button"
                disabled={discardBusy}
                onClick={confirmDiscard}
                className="pill pill-danger w-full mb-2.5 disabled:opacity-50"
              >
                {discardBusy ? "Discarding…" : "Discard session"}
              </button>
              <button
                type="button"
                disabled={discardBusy}
                onClick={() => setDiscardTarget(null)}
                className="pill pill-ghost w-full"
              >
                Keep it
              </button>
            </div>
          </div>
        </div>
      )}
    </PatientShell>
  );
}
