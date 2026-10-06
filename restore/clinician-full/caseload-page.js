"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import Mark from "@/components/Mark";
import Tag from "@/components/Tag";
import ClinicianLogout from "@/components/ClinicianLogout";
import DoctorGate from "@/components/DoctorGate";
import { EmptyNote, ErrorPanel, PanelSkeleton } from "@/components/DoctorStates";
import { doctorApi, storedUser } from "@/lib/api";
import { ageSexLabel, initialsFrom, plural, sortCaseload } from "@/lib/doctorFormat";

const VIEWS = [
  { key: "all", label: "My patients", dot: "bg-lime" },
  { key: "safety", label: "Safety flagged", dot: "bg-alarm" },
  { key: "incomplete", label: "Intake incomplete", dot: "bg-faint" },
  { key: "formulated", label: "Formulation ready", dot: "bg-purples" },
];

function matches(key, row) {
  if (key === "safety") return row.safety === "red" || (row.safety_flags || []).length > 0;
  if (key === "incomplete") return !row.complete;
  if (key === "formulated") return !!row.has_formulation;
  return true;
}

function Caseload() {
  const [rows, setRows] = useState([]);
  const [user, setUser] = useState(null);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const [view, setView] = useState("all");
  const [today, setToday] = useState("");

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
    setToday(
      new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })
    );
    load();
  }, [load]);

  const sorted = useMemo(() => sortCaseload(rows), [rows]);
  const urgent = useMemo(() => sorted.filter((r) => r.immediate_attention), [sorted]);
  const shown = useMemo(
    () => sorted.filter((r) => matches(view, r)),
    [sorted, view]
  );
  const views = useMemo(
    () =>
      VIEWS.map((v) =>
        v.key === "all"
          ? { ...v, label: user?.role === "clinician" ? "My patients" : "All intakes" }
          : v
      ),
    [user]
  );
  const counts = useMemo(() => {
    const out = {};
    VIEWS.forEach((v) => {
      out[v.key] = sorted.filter((r) => matches(v.key, r)).length;
    });
    return out;
  }, [sorted]);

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

      <div className="flex-1 flex min-h-0">
        <aside className="hidden lg:block w-[250px] border-r border-line p-4 shrink-0">
          <p className="eyebrow px-2 mb-2 text-[9px] tracking-[0.16em] text-faint">Views</p>
          {views.map((v) => {
            const active = view === v.key;
            return (
              <button
                key={v.key}
                onClick={() => setView(v.key)}
                className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[12.5px] text-left ${
                  active ? "bg-panel2 font-medium" : "text-dim hover:text-fg"
                }`}
              >
                <span className={`w-1.5 h-1.5 rounded-full ${active ? v.dot : "bg-faint"}`} />
                {v.label}
                <span className="ml-auto font-mono text-[10px] text-faint">
                  {status === "ready" ? counts[v.key] : "--"}
                </span>
              </button>
            );
          })}
          <p className="px-2.5 mt-5 text-[10px] text-faint leading-relaxed">
            Counts come from the live caseload. Rule-out and pathway filters need the formulation of
            every record, so they are not offered here.
          </p>
        </aside>

        <main className="flex-1 min-w-0 p-4 lg:p-6 overflow-y-auto">
          <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
            <div>
              <h1 className="font-serif text-[29.5px] lg:text-[35px] leading-none">{today || "Caseload"}</h1>
              <p className="text-[12px] text-dim mt-1.5">
                {status === "ready"
                  ? `${plural(sorted.length, "patient", "patients")} on your list.${
                      urgent.length
                        ? ` ${urgent.length === 1 ? "One of them" : `${urgent.length} of them`} cannot wait.`
                        : ""
                    }`
                  : "Loading the caseload from Karma."}
              </p>
            </div>
            <div className="flex flex-wrap gap-2 items-center">
              <Tag tone="grey">Sorted by safety</Tag>
              <Tag tone="grey" className="hidden sm:inline-flex">Then by appointment time</Tag>
              <button
                onClick={() => load(true)}
                className="pill pill-ghost pill-sm"
                aria-label="Refresh caseload"
              >
                Refresh
              </button>
            </div>
          </div>

          {urgent.length > 0 && (
            <div className="panelc border-alarm/45 bg-gradient-to-b from-alarm/10 to-alarm/[0.02] flex flex-wrap items-center gap-4 mb-5">
              <span className="w-8 h-8 rounded-full bg-alarm grid place-items-center shrink-0">
                <svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true">
                  <path d="M10 4v8M10 15.4v.6" stroke="#1A0F0D" strokeWidth="2.6" strokeLinecap="round" />
                </svg>
              </span>
              <div className="flex-1 min-w-[220px]">
                <p className="text-sm font-semibold">
                  {plural(urgent.length, "record", "records")} opened a safety gate during intake
                </p>
                <p className="text-[11px] text-dim mt-0.5 leading-relaxed">
                  {urgent
                    .slice(0, 3)
                    .map((r) => `${r.name} — ${r.safetyLabel || "flagged"}`)
                    .join(". ")}
                  {urgent.length > 3 ? ` And ${urgent.length - 3} more.` : ""}
                </p>
              </div>
              <Link href={`/doctor/patient/${urgent[0].id}`}>
                <button className="pill pill-danger pill-sm h-10">Open the first</button>
              </Link>
            </div>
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
            <EmptyNote label="No patients on your list">
              {user?.role === "clinician"
                ? "You only see patients who picked you as their clinician. Empty calls with nothing useful are dropped."
                : "Nothing has been recorded on this console yet. A patient appears here as soon as the first useful answer lands."}{" "}
              <Link href="/patient/consent" className="text-lime hover:underline">
                Start a patient call
              </Link>
              .
            </EmptyNote>
          )}

          {status === "ready" && sorted.length > 0 && !shown.length && (
            <EmptyNote label="Nothing in this view">
              No intake matches this filter right now. The other views still have records.
            </EmptyNote>
          )}

          {shown.length > 0 && (
            <>
              <div className="hidden lg:block">
                <table className="w-full border-collapse text-[11.5px]">
                  <thead>
                    <tr>
                      {["Patient", "Safety", "Karma's leading direction", "Scales", "Intake", ""].map((h, i) => (
                        <th
                          key={h + i}
                          className="text-left font-mono text-[9px] tracking-[0.12em] uppercase text-faint font-medium px-2.5 pb-2.5"
                        >
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {shown.map((p) => (
                      <tr
                        key={p.id}
                        className={`border-t border-line align-top ${p.safety === "red" ? "bg-alarm/[0.05]" : ""}`}
                      >
                        <td className="px-2.5 py-3 w-[190px]">
                          <b className="text-[12.5px] font-semibold">{p.name}</b>
                          <br />
                          <span className="font-mono text-[9px] text-faint">
                            {ageSexLabel(p)} / {plural(p.call_count || 1, "call", "calls")}
                          </span>
                          {p.latest_note ? (
                            <>
                              <br />
                              <span className="text-[10px] text-dim leading-snug">{p.latest_note}</span>
                            </>
                          ) : null}
                        </td>
                        <td className="px-2.5 py-3 w-[110px]">
                          <Tag tone={p.safety === "red" ? "red" : "grey"}>{p.safetyLabel || "Clear"}</Tag>
                        </td>
                        <td className="px-2.5 py-3 leading-relaxed">{p.direction}</td>
                        <td className="px-2.5 py-3 w-[145px]">
                          {p.scales?.length ? (
                            <div className="flex flex-wrap gap-1">
                              {p.scales.map((s) => (
                                <Tag key={s.label} tone={s.tone}>
                                  {s.label}
                                </Tag>
                              ))}
                            </div>
                          ) : (
                            <span className="text-[10px] text-faint">Open to score</span>
                          )}
                        </td>
                        <td className="px-2.5 py-3 w-[110px]">
                          {p.intake ? <Tag tone={p.intake.tone}>{p.intake.label}</Tag> : null}
                        </td>
                        <td className="px-2.5 py-3 w-[90px]">
                          <Link href={`/doctor/patient/${p.id}`} className="text-lime text-[11.5px] hover:underline">
                            Review
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="lg:hidden flex flex-col gap-2.5">
                {shown.map((p) => (
                  <Link key={p.id} href={`/doctor/patient/${p.id}`}>
                    <div className={`panelc ${p.safety === "red" ? "border-alarm/40 bg-alarm/[0.05]" : ""}`}>
                      <div className="flex items-start justify-between gap-3 mb-2">
                        <div>
                          <p className="text-[14px] font-semibold">{p.name}</p>
                          <p className="font-mono text-[9px] text-faint mt-0.5">
                            {ageSexLabel(p)} / {plural(p.call_count || 1, "call", "calls")}
                          </p>
                          {p.latest_note ? (
                            <p className="text-[11px] text-dim leading-relaxed mt-1">{p.latest_note}</p>
                          ) : null}
                        </div>
                        <Tag tone={p.safety === "red" ? "red" : "grey"}>{p.safetyLabel || "Clear"}</Tag>
                      </div>
                      <p className="text-[11.5px] text-dim leading-relaxed mb-3">{p.direction}</p>
                      <div className="flex flex-wrap gap-1.5">
                        {(p.scales || []).map((s) => (
                          <Tag key={s.label} tone={s.tone}>
                            {s.label}
                          </Tag>
                        ))}
                        {p.intake ? <Tag tone={p.intake.tone}>{p.intake.label}</Tag> : null}
                      </div>
                    </div>
                  </Link>
                ))}
              </div>
            </>
          )}
        </main>
      </div>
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
