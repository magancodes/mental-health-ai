"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import Tag from "@/components/Tag";
import { assignedClinician, patientApi, token } from "@/lib/api";

function partsFrom(ts) {
  const d = new Date((ts || 0) * 1000);
  if (Number.isNaN(d.getTime())) return { m: "", d: "—", time: "" };
  return {
    m: d.toLocaleString(undefined, { month: "short" }).toUpperCase(),
    d: String(d.getDate()).padStart(2, "0"),
    time: d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", hour12: false }),
  };
}

export default function JournalPage() {
  const [entries, setEntries] = useState([]);
  const [clinician, setClinician] = useState(null);
  const [status, setStatus] = useState("loading");

  useEffect(() => {
    const saved = assignedClinician.get();
    if (saved?.name) setClinician(saved);
    if (!token.get()) {
      setStatus("ready");
      return;
    }
    patientApi
      .journal()
      .then((data) => {
        setEntries(Array.isArray(data?.entries) ? data.entries : []);
        if (data?.clinician) {
          setClinician(data.clinician);
          assignedClinician.set(data.clinician);
        }
        setStatus("ready");
      })
      .catch(() => setStatus("ready"));
  }, []);

  return (
    <PatientShell>
      <PatientBar left="Journal" leftHref="/patient/journal" muted={false} />
      <div className="px-5">
        <h1 className="font-serif text-[37px] leading-none mt-1 mb-5">Journal</h1>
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
              <div className="flex-1 grid grid-cols-[1.4fr_1fr] gap-2.5">
                <div className="rounded-card bg-panel p-3.5">
                  <p className="eyebrow mb-2">What we covered</p>
                  <p className="text-base leading-tight">{e.topic}</p>
                  {e.note ? <p className="text-[11px] text-dim leading-relaxed mt-2">{e.note}</p> : null}
                </div>
                <div className="rounded-card bg-panel p-3.5">
                  <p className="eyebrow mb-2.5">Time</p>
                  <p className="font-serif text-2xl leading-none mb-2">{when.time}</p>
                  <Tag tone={e.complete ? "lime" : "amber"}>{e.complete ? "Finished" : "In progress"}</Tag>
                </div>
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

      <div className="px-5 pb-6 shrink-0">
        <Link href={clinician?.id ? "/patient/session" : "/patient/clinician"}>
          <button className="pill pill-lime w-full">Continue my intake</button>
        </Link>
      </div>
    </PatientShell>
  );
}
