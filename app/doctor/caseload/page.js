"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import Mark from "@/components/Mark";
import Tag from "@/components/Tag";
import ClinicianLogout from "@/components/ClinicianLogout";
import DoctorGate from "@/components/DoctorGate";
import { EmptyNote, ErrorPanel, PanelSkeleton } from "@/components/DoctorStates";
import { doctorApi, storedUser } from "@/lib/api";
import { formatStamp, initialsFrom, sortCaseload } from "@/lib/doctorFormat";

function Caseload() {
  const [rows, setRows] = useState([]);
  const [user, setUser] = useState(null);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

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

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return sorted;
    return sorted.filter((p) => {
      const hay = [
        p.name,
        p.impression,
        p.direction,
        p.safetyLabel,
        p.latest_note,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [sorted, query]);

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
          <div className="flex items-end justify-between gap-3 mb-4">
            <div>
              <h1 className="font-serif text-[32px] leading-none">Patients</h1>
              <p className="text-[12px] text-dim mt-2">
                {status === "ready"
                  ? `${filtered.length} of ${sorted.length} on your list`
                  : "Loading."}
              </p>
            </div>
            <button onClick={() => load(true)} className="pill pill-ghost pill-sm" aria-label="Refresh caseload">
              Refresh
            </button>
          </div>

          {status === "ready" && sorted.length > 0 && (
            <label className="block mb-5">
              <span className="sr-only">Search patients</span>
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search by name or provisional direction"
                className="w-full h-11 rounded-card bg-panel border border-line px-4 text-[13px] text-fg placeholder:text-faint outline-none focus:border-line2"
              />
            </label>
          )}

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
              <Link href="/patient/home" className="text-lime hover:underline">
                Start a patient call
              </Link>
              .
            </EmptyNote>
          )}

          {status === "ready" && sorted.length > 0 && !filtered.length && (
            <EmptyNote label="No matches">
              Nothing matches “{query.trim()}”. Try another name or clear the search.
            </EmptyNote>
          )}

          {filtered.length > 0 && (
            <div className="flex flex-col">
              {filtered.map((p) => {
                const latestWhen = p.created_at || p.calls?.[0]?.when;
                const stamp = formatStamp(latestWhen);
                const direction =
                  p.safety_triggered || p.safetyLabel === "Safety triggered"
                    ? "Safety triggered — review suicide-risk assessment first"
                    : p.impression || p.direction || "Intake in progress";
                return (
                  <Link
                    key={p.id}
                    href={`/doctor/patient/${p.session_id || p.id}`}
                    className={`block py-4 border-t border-line ${p.safety === "red" ? "bg-alarm/[0.04]" : ""}`}
                  >
                    <div className="flex items-baseline justify-between gap-3 mb-1">
                      <div className="min-w-0 flex items-baseline gap-2.5 flex-wrap">
                        <p className="text-[15px] font-semibold">{p.name}</p>
                        {stamp ? (
                          <p className="font-mono text-[10px] tracking-[0.06em] text-faint shrink-0">
                            Latest {stamp}
                          </p>
                        ) : null}
                      </div>
                      {p.safety === "red" ? (
                        <Tag tone="red">{p.safetyLabel || "Safety"}</Tag>
                      ) : null}
                    </div>
                    <p className="text-[13px] text-dim leading-relaxed">{direction}</p>
                  </Link>
                );
              })}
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
