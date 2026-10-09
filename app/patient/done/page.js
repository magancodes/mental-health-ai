"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import PatientShell from "@/components/PatientShell";
import { activeSession } from "@/lib/api";

function clock(seconds) {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export default function DonePage() {
  const [stats, setStats] = useState({ answers: null, secs: null });

  // Read from the URL in an effect rather than useSearchParams, so the page
  // still prerenders without a Suspense boundary.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const answers = Number(params.get("answers"));
    const secs = Number(params.get("secs"));
    setStats({
      answers: Number.isFinite(answers) && answers > 0 ? answers : null,
      secs: Number.isFinite(secs) && secs > 0 ? secs : null,
    });
    // The intake is handed over; a new call should start a new session.
    activeSession.clear();
  }, []);

  return (
    <PatientShell>
      <div className="flex-1 flex flex-col justify-between px-5 pt-6 pb-8 bg-accent">
        <div className="text-center">
          <p className="type-meta">Intake complete</p>
          <h1 className="type-page mt-4">
            Your clinician has what they need before you meet.
          </h1>
        </div>

        <div className="grid place-items-center py-4">
          <svg viewBox="0 0 240 240" className="w-full max-w-[240px]" aria-hidden="true">
            <circle cx="120" cy="120" r="92" fill="rgba(21,94,88,.08)" />
            <path d="M120 28a92 92 0 1 1-65 157l30-30a50 50 0 1 0 35-85z" fill="#D7F36D" />
            <circle cx="120" cy="120" r="34" fill="#FFFFFF" />
            <circle cx="152" cy="66" r="20" fill="#155E58" />
            <circle cx="152" cy="66" r="8" fill="#D7F36D" />
          </svg>
        </div>

        <div>
          <div className="grid grid-cols-2 gap-2.5 mb-4">
            <div className="bg-panel border border-line rounded-xl p-4">
              <p className="type-meta mb-1.5">Answered</p>
              <p className="type-section tabular-nums">
                {stats.answers ?? "—"}
              </p>
            </div>
            <div className="bg-panel border border-line rounded-xl p-4">
              <p className="type-meta mb-1.5">Time</p>
              <p className="type-section tabular-nums">
                {stats.secs != null ? clock(stats.secs) : "—"}
              </p>
            </div>
          </div>

          <p className="type-support text-dim leading-relaxed mb-4">
            Karma does not diagnose. Everything you said goes to your clinician as
            notes for them to review, along with anything it could not resolve.
          </p>

          <Link href="/patient/home" className="block">
            <button type="button" className="pill pill-primary w-full">
              Back to home
            </button>
          </Link>
        </div>
      </div>
    </PatientShell>
  );
}
