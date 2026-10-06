"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import Mark from "@/components/Mark";
import Tag from "@/components/Tag";
import ClinicianLogout from "@/components/ClinicianLogout";
import DoctorGate from "@/components/DoctorGate";
import { EmptyNote, ErrorPanel, PanelSkeleton } from "@/components/DoctorStates";
import { doctorApi, storedUser } from "@/lib/api";
import { initialsFrom, sortCaseload } from "@/lib/doctorFormat";

function Caseload() {
  const [rows, setRows] = useState([]);
  const [user, setUser] = useState(null);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");

  const load = useCallback(async (quiet = false) => {
    if (!quiet) setStatus("loading");
    setError("");
    try {
      const data = await doctorApi.caseload();
      const patients = Array.isArray(data?.patients) && data.patients.length
        ? data.patients
        : data?.sessions;
      setRows(Array.isArray(patients) ? patients : []);
      setUser(data?.user || storedUser.get());
      setStatus("ready");
    } catch (err) {
      setError(err?.message || "Could not reach Karma");
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    setUser(storedUser.get());
    load();
  }, [load]);

  const sorted = useMemo(() => sortCaseload(rows), [rows]);

  return (
    <div className="min-h-[100dvh] flex flex-col">
      <header className="h-14 border-b border-line flex items-center justify-between px-4 lg:px-5 shrink-0">
        <div className="flex items-center gap-3">
          <Mark size={20} />
          <span className="font-mono text-[10px] tracking-[0.14em] uppercase font-bold">Karma AI</span>
        </div>
        <div className="flex items-center gap-2.5">
          <span className="text-xs text-dim hidden sm:inline">{user?.name || "Clinician"}</span>
          <span className="w-7 h-7 rounded-full bg-greendeep text-green grid place-items-center font-mono text-[10px] font-bold">
            {initialsFrom(user?.name)}
          </span>
          <ClinicianLogout />
        </div>
      </header>

      <main className="flex-1 min-w-0 p-4 lg:p-8 overflow-y-auto">
        <div className="max-w-[640px]">
          <div className="flex items-end justify-between gap-3 mb-6">
            <div>
              <h1 className="font-serif text-[32px] leading-none">Patients</h1>
              <p className="text-[12px] text-dim mt-2">
                {status === "ready" ? `${sorted.length} on your list` : "Loading."}
              </p>
            </div>
            <button onClick={() => load(true)} className="pill pill-ghost pill-sm" aria-label="Refresh caseload">
              Refresh
            </button>
          </div>

          {status === "error" && <ErrorPanel message={error} onRetry={() => load()} className="mb-5" />}

          {status === "loading" && (
            <div className="flex flex-col gap-2.5">
              {[0, 1, 2].map((i) => (
                <PanelSkeleton key={i} lines={2} />
              ))}
            </div>
          )}

          {status === "ready" && !sorted.length && (
            <EmptyNote label="No patients yet">
              A patient appears here after they start an intake with you.{" "}
              <Link href="/patient/consent" className="text-lime hover:underline">
                Start a patient call
              </Link>
              .
            </EmptyNote>
          )}

          {sorted.length > 0 && (
            <div className="flex flex-col">
              {sorted.map((p) => (
                <Link
                  key={p.id}
                  href={`/doctor/patient/${p.id}`}
                  className={`block py-4 border-t border-line ${p.safety === "red" ? "bg-alarm/[0.04]" : ""}`}
                >
                  <div className="flex items-baseline justify-between gap-3 mb-1">
                    <p className="text-[15px] font-semibold">{p.name}</p>
                    {p.safety === "red" ? (
                      <Tag tone="red">{p.safetyLabel || "Safety"}</Tag>
                    ) : null}
                  </div>
                  <p className="text-[13px] text-dim leading-relaxed">
                    {p.safety_triggered || p.safetyLabel === "Safety triggered"
                      ? "Safety triggered — review suicide-risk assessment first"
                      : p.impression || p.direction || "Intake in progress"}
                  </p>
                </Link>
              ))}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

export default function CaseloadPage() {
  return (
    <DoctorGate>
      <Caseload />
    </DoctorGate>
  );
}
