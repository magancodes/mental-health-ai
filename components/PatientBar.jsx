"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Mark from "./Mark";
import DarkModeToggle from "./DarkModeToggle";
import { PatientThemeClaim } from "./PatientShell";
import { activeSession, doctorApi, patientApi, token } from "@/lib/api";

export default function PatientBar({
  left = "Home",
  leftHref = "/patient/home",
  muted = true,
  right = true,
  sessionId = null,
  /** Only during an active intake — home/consent/clinician menus stay logout-only. */
  showProgress = false,
}) {
  const router = useRouter();
  const [sheet, setSheet] = useState(null);
  const [progress, setProgress] = useState(null);
  const [progressStatus, setProgressStatus] = useState("idle");
  const [progressError, setProgressError] = useState("");

  function close() {
    setSheet(null);
  }

  async function logout() {
    await doctorApi.logout();
    close();
    router.push("/");
  }

  async function seeProgress() {
    setSheet("progress");
    setProgressStatus("loading");
    setProgressError("");
    if (!token.get()) {
      setProgress(null);
      setProgressStatus("anon");
      return;
    }
    try {
      const sid = sessionId || activeSession.get();
      const data = await patientApi.progress(sid);
      setProgress(data);
      setProgressStatus("ready");
    } catch (err) {
      setProgress(null);
      setProgressError(err?.message || "Could not load progress");
      setProgressStatus("ready");
    }
  }

  const covered = progress?.covered || [];
  const leftItems = progress?.left || [];

  return (
    <header className="flex items-center justify-between px-5 pt-3 pb-3 shrink-0 gap-2">
      <PatientThemeClaim />
      <Link
        href={leftHref}
        className={`text-sm font-medium shrink-0 ${muted ? "text-dim" : "text-fg"}`}
      >
        {left}
      </Link>
      <Mark size={24} />
      <div className="flex items-center gap-1 shrink-0">
        <DarkModeToggle variant="patient" className="!h-9 !w-9" />
        {right ? (
          <button
            type="button"
            aria-label="Menu"
            aria-expanded={sheet === "menu"}
            onClick={() => setSheet(sheet ? null : "menu")}
            className="flex flex-col gap-[3px] p-2 -mr-2 min-h-[44px] min-w-[44px] items-center justify-center"
          >
            <span className="block w-[17px] h-[1.6px] bg-fg rounded" />
            <span className="block w-[17px] h-[1.6px] bg-fg rounded" />
          </button>
        ) : (
          <span className="w-8" />
        )}
      </div>

      {sheet && (
        <div className="fixed inset-0 z-50 flex justify-center">
          <div className="w-full max-w-[430px] relative">
            <button type="button" className="absolute inset-0" style={{ background: "var(--color-overlay)" }} onClick={close} aria-label="Close menu" />
            <div className="absolute left-0 right-0 bottom-0 rounded-t-xl bg-panel border-t border-line px-5 pt-4 pb-8">
              <div className="w-10 h-1 rounded-full bg-line2 mx-auto mb-4" />
              {sheet === "menu" && (
                <>
                  <p className="type-section mb-4">Menu</p>
                  {showProgress ? (
                    <button type="button" onClick={seeProgress} className="w-full text-left rounded-lg bg-panel2 border border-line px-4 py-3.5 mb-2">
                      <p className="text-[17px] font-medium">See progress</p>
                      <p className="type-meta mt-0.5">What this intake has covered, and what is left</p>
                    </button>
                  ) : null}
                  <button type="button" onClick={logout} className="w-full text-left rounded-lg bg-panel2 border border-line px-4 py-3.5">
                    <p className="text-[17px] font-medium">Logout</p>
                    <p className="type-meta mt-0.5">Clears this device and returns to the door</p>
                  </button>
                </>
              )}
              {showProgress && sheet === "progress" && (
                <>
                  <div className="flex items-center justify-between mb-3">
                    <p className="type-section">Progress</p>
                    <button type="button" onClick={() => setSheet("menu")} className="type-meta">
                      Menu
                    </button>
                  </div>
                  {progressStatus === "loading" && <p className="type-meta">Checking this intake…</p>}
                  {progressStatus === "anon" && (
                    <p className="type-support text-dim leading-relaxed">
                      Sign in and start an intake to see what is covered.
                    </p>
                  )}
                  {progressStatus === "ready" && progressError && (
                    <p className="type-support text-dim leading-relaxed">{progressError}</p>
                  )}
                  {progressStatus === "ready" && !progress && !progressError && (
                    <p className="type-support text-dim leading-relaxed">
                      Nothing is recorded yet. Start an intake and this fills in as you talk.
                    </p>
                  )}
                  {progressStatus === "ready" && progress && !progress.session_id && !(progress.answered_count > 0) && (
                    <p className="type-support text-dim leading-relaxed">
                      Nothing is recorded yet. Start an intake and this fills in as you talk.
                    </p>
                  )}
                  {progressStatus === "ready" && progress && (progress.session_id || progress.answered_count > 0) && (
                    <div className="max-h-[55vh] overflow-y-auto">
                      <p className="type-meta mb-2">
                        {Math.round(progress.coverage_pct || 0)}% required · {progress.remaining_count || 0} gates/items left
                      </p>
                      {progress.note ? <p className="type-support text-dim leading-relaxed mb-4">{progress.note}</p> : null}
                      <p className="text-sm font-semibold mb-2">Covered</p>
                      {covered.length ? (
                        covered.map((row) => (
                          <div key={row.id} className="flex gap-2.5 py-1.5">
                            <span className="w-1.5 h-1.5 rounded-full bg-action shrink-0 mt-1.5" />
                            <p className="type-support leading-snug">
                              {row.label}
                              {row.value ? <span className="text-dim"> — {row.value}</span> : null}
                            </p>
                          </div>
                        ))
                      ) : (
                        <p className="type-meta mb-3">Nothing captured yet.</p>
                      )}
                      <p className="text-sm font-semibold mt-4 mb-2">Still left</p>
                      {leftItems.length ? (
                        leftItems.map((row) => (
                          <div key={row.id} className="flex gap-2.5 py-1.5">
                            <span className="w-1.5 h-1.5 rounded-full bg-faint shrink-0 mt-1.5" />
                            <p className="type-support text-dim leading-snug">{row.label}</p>
                          </div>
                        ))
                      ) : (
                        <p className="type-support text-dim">The required questions are covered.</p>
                      )}
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
