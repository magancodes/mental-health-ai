"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import Mark from "@/components/Mark";
import Tag from "@/components/Tag";
import ClinicianLogout from "@/components/ClinicianLogout";
import DarkModeToggle from "@/components/DarkModeToggle";
import DoctorGate from "@/components/DoctorGate";
import { EmptyNote, ErrorPanel, PanelSkeleton } from "@/components/DoctorStates";
import { Button } from "@/components/ui";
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
      const patients =
        Array.isArray(data?.patients) && data.patients.length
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
      const hay = [p.name, p.impression, p.direction, p.safetyLabel, p.latest_note]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [sorted, query]);

  return (
    <div data-theme="clinician" className="flex-1 min-h-0 flex flex-col bg-ink text-fg overflow-hidden">
      <header className="h-14 border-b border-line flex items-center justify-between px-4 lg:px-8 shrink-0 bg-panel">
        <div className="flex items-center gap-2.5">
          <Mark size={18} color="var(--color-action)" />
          <span className="text-[13px] font-semibold">Karma AI</span>
        </div>
        <div className="flex items-center gap-2">
          <DarkModeToggle variant="clinician" />
          <span className="text-sm text-dim hidden sm:inline">{user?.name || "Clinician"}</span>
          <span className="w-8 h-8 rounded-full bg-accent text-action grid place-items-center font-mono text-[11px] font-semibold">
            {initialsFrom(user?.name)}
          </span>
          <ClinicianLogout />
        </div>
      </header>

      <main className="flex-1 min-h-0 min-w-0 p-4 lg:px-8 lg:py-8 overflow-y-auto overscroll-contain">
        <div className="max-w-console mx-auto w-full">
          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-6">
            <div>
              <h1 className="type-page">Caseload</h1>
              <p className="type-meta mt-2">
                {status === "ready"
                  ? `${filtered.length} of ${sorted.length} patients`
                  : status === "loading"
                    ? "Loading your list…"
                    : "Could not load caseload"}
              </p>
            </div>
            <div className="flex flex-col sm:flex-row gap-2 sm:items-center w-full sm:w-auto">
              {status === "ready" && sorted.length > 0 ? (
                <label className="block sm:w-[320px]">
                  <span className="sr-only">Search patients</span>
                  <input
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Search name or provisional direction"
                    className="field"
                  />
                </label>
              ) : null}
              <Button
                variant="secondary"
                size="sm"
                onClick={() => load(true)}
                aria-label="Refresh caseload"
                className="shrink-0"
              >
                Refresh
              </Button>
            </div>
          </div>

          {status === "error" && <ErrorPanel message={error} onRetry={() => load()} className="mb-5" />}

          {status === "loading" && (
            <div className="clinician-surface p-4 flex flex-col gap-3">
              {[0, 1, 2, 3].map((i) => (
                <PanelSkeleton key={i} lines={1} className="border-0 shadow-none" />
              ))}
            </div>
          )}

          {status === "ready" && !sorted.length && (
            <EmptyNote label="No patients yet">
              A patient appears here after they start an intake with you.{" "}
              <Link href="/patient/home" className="text-action hover:underline">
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
            <div className="clinician-surface overflow-hidden">
              <div className="overflow-x-auto">
                <div
                  className="min-w-[720px]"
                  role="table"
                  aria-label="Patient caseload"
                >
                  <div
                    role="row"
                    className="worklist-cols border-b border-line bg-raised/60 px-4 py-3"
                  >
                    {["Patient", "Latest intake", "Provisional direction", "Status"].map((h) => (
                      <div
                        key={h}
                        role="columnheader"
                        className="text-[12px] font-semibold text-dim whitespace-nowrap"
                      >
                        {h}
                      </div>
                    ))}
                  </div>
                  {filtered.map((p) => {
                    const latestWhen = p.created_at || p.calls?.[0]?.when;
                    const stamp = formatStamp(latestWhen);
                    const safetyHot =
                      p.safety_triggered ||
                      p.safetyLabel === "Safety triggered" ||
                      p.safety === "red";
                    const direction = safetyHot
                      ? "Safety triggered — review suicide-risk assessment first"
                      : p.impression || p.direction || "Intake in progress";
                    return (
                      <Link
                        key={p.id}
                        href={`/doctor/patient/${p.session_id || p.id}`}
                        role="row"
                        className={`worklist-row worklist-cols items-center px-4 py-3.5 border-t border-line transition-colors ${
                          safetyHot
                            ? "worklist-row-critical bg-[color:var(--color-danger-bg)]/40"
                            : ""
                        }`}
                      >
                        <span role="cell" className="text-[15px] font-semibold text-fg truncate pr-2">
                          {p.name}
                        </span>
                        <span role="cell" className="font-mono text-[12px] text-dim">
                          {stamp || "—"}
                        </span>
                        <span
                          role="cell"
                          className="text-[14px] text-dim leading-snug pr-3 line-clamp-2"
                        >
                          {direction}
                        </span>
                        <span role="cell" className="justify-self-start">
                          {safetyHot ? (
                            <Tag tone="red">{p.safetyLabel || "Safety"}</Tag>
                          ) : p.complete ? (
                            <Tag tone="green">Ready for review</Tag>
                          ) : (
                            <Tag tone="grey">In progress</Tag>
                          )}
                        </span>
                      </Link>
                    );
                  })}
                </div>
              </div>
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
