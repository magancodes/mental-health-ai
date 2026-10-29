"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import DemyCompanion from "@/components/DemyCompanion";
import { demyClinicianSpeech } from "@/lib/demyCompanion";
import { activeSession, assignedClinician, forceNewIntake, patientApi } from "@/lib/api";

export default function ClinicianPickerPage() {
  const router = useRouter();
  const [doctors, setDoctors] = useState([]);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [startingFresh, setStartingFresh] = useState(false);
  const boxRef = useRef(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const isNew = params.get("new") === "1" || forceNewIntake.get();
    setStartingFresh(isNew);
    if (isNew) forceNewIntake.set(true);

    // Doctor name stays empty by default — patient must choose each session.
    patientApi
      .clinicians()
      .then((data) => setDoctors(Array.isArray(data?.clinicians) ? data.clinicians : []))
      .catch((err) => setError(err?.message || "Could not load doctors"));
  }, []);

  useEffect(() => {
    function onDoc(e) {
      if (!boxRef.current?.contains(e.target)) setOpen(false);
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return doctors;
    return doctors.filter(
      (d) =>
        (d.name || "").toLowerCase().includes(q) ||
        (d.clinic || "").toLowerCase().includes(q)
    );
  }, [doctors, query]);

  function select(doc) {
    setPicked(doc);
    setQuery(doc.name);
    setOpen(false);
    setError("");
  }

  async function next() {
    if (!picked || busy) return;
    setBusy(true);
    setError("");
    assignedClinician.set(picked);
    try {
      await patientApi.linkClinician(picked);
    } catch {
      /* session start still carries the choice from local storage */
    }

    if (startingFresh || forceNewIntake.get()) {
      forceNewIntake.set(true);
      activeSession.clear();
      router.push("/patient/module");
      return;
    }

    try {
      const status = await patientApi.intakeStatus();
      if (status?.has_complete_intake && !status?.has_open_intake) {
        router.push("/patient/home");
        return;
      }
    } catch {
      /* fall through to session */
    }
    router.push("/patient/module");
  }

  return (
    <PatientShell className="h-[100dvh] max-h-[100dvh] overflow-hidden">
      <PatientBar left="Home" leftHref="/patient/home" />
      <div className="flex-1 min-h-0 flex flex-col justify-between px-5 pb-8">
        <div>
          <DemyCompanion
            speech={demyClinicianSpeech({ startingFresh })}
            mood="guide"
            className="mb-5"
          />
          <h1 className="font-serif text-[32px] leading-[1.05] mt-1 mb-5">
            Who are you
            <br />
            seeing?
          </h1>

          <div ref={boxRef} className="relative">
            <label className="eyebrow mb-2 block" htmlFor="doctor-search">
              Your clinician
            </label>
            <input
              id="doctor-search"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPicked(null);
                setOpen(true);
              }}
              onFocus={() => setOpen(true)}
              placeholder="Search doctors"
              autoComplete="off"
              className="w-full h-14 rounded-card bg-panel border border-line px-4 text-[15px] text-fg placeholder:text-faint"
            />
            {open && (
              <ul
                role="listbox"
                className="absolute z-20 left-0 right-0 mt-2 max-h-64 overflow-y-auto rounded-card border border-line bg-panel2 shadow-lg"
              >
                {matches.length === 0 && (
                  <li className="px-4 py-3 text-[12px] text-dim">No doctor matches that name.</li>
                )}
                {matches.map((d) => {
                  const on = picked?.id === d.id;
                  return (
                    <li key={d.id}>
                      <button
                        type="button"
                        role="option"
                        aria-selected={on}
                        onClick={() => select(d)}
                        className={`w-full text-left px-4 py-3 border-b border-line last:border-0 ${
                          on ? "bg-lime/35" : "hover:bg-black/[0.03]"
                        }`}
                      >
                        <p className="text-[14px] font-medium">{d.name}</p>
                        <p className="font-mono text-[9px] text-faint mt-0.5">{d.clinic}</p>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {picked && (
            <div className="mt-4 rounded-card bg-clay text-panel p-4 shadow-lift">
              <p className="font-mono text-[9px] tracking-[0.14em] uppercase opacity-60">Linked to</p>
              <p className="font-serif text-[24px] leading-tight mt-1">{picked.name}</p>
              <p className="text-[11px] mt-1 opacity-70">{picked.clinic}</p>
            </div>
          )}

          {error && <p className="text-[12px] text-alarm mt-4">{error}</p>}
        </div>

        <button
          onClick={next}
          disabled={!picked || busy}
          className="pill pill-lime w-full mt-8 disabled:opacity-40"
        >
          {startingFresh
            ? picked
              ? `Continue with ${picked.name.split(/\s+/)[0]}`
              : "Choose a clinician to begin"
            : picked
              ? "Continue together"
              : "Choose a clinician to continue"}
        </button>
      </div>
    </PatientShell>
  );
}
