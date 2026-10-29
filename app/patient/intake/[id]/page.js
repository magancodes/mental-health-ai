"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import DemyCompanion from "@/components/DemyCompanion";
import IntakeOverview from "@/components/IntakeOverview";
import { demyOverviewSpeech } from "@/lib/demyCompanion";
import { activeSession, assignedClinician, patientApi, token } from "@/lib/api";

function partsFrom(ts) {
  const d = new Date((ts || 0) * 1000);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export default function IntakeReviewPage() {
  const router = useRouter();
  const params = useParams();
  const sessionId = String(params?.id || "").trim();
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const [progress, setProgress] = useState(null);
  const [entry, setEntry] = useState(null);

  useEffect(() => {
    if (!token.get()) {
      router.replace("/patient/login");
      return;
    }
    if (!sessionId) {
      setError("Missing intake id.");
      setStatus("ready");
      return;
    }

    let cancelled = false;
    (async () => {
      setStatus("loading");
      setError("");
      try {
        const [p, journal] = await Promise.all([
          patientApi.progress(sessionId),
          patientApi.journal().catch(() => null),
        ]);
        if (cancelled) return;
        if (!p?.session_id) {
          setError("Could not find that intake.");
          setStatus("ready");
          return;
        }
        setProgress(p);
        activeSession.set(sessionId);
        const match = (journal?.entries || []).find((e) => e.id === sessionId);
        setEntry(match || null);
        setStatus("ready");
      } catch (err) {
        if (!cancelled) {
          setError(err?.message || "Could not load this intake.");
          setStatus("ready");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [router, sessionId]);

  function continueIntake() {
    activeSession.set(sessionId);
    if (entry?.assigned_to) {
      assignedClinician.set({
        id: entry.assigned_to,
        name: entry.assigned_name || "",
      });
    }
    if (assignedClinician.get()?.id || entry?.assigned_to) {
      router.push("/patient/module");
      return;
    }
    router.push("/patient/clinician");
  }

  const modules = progress?.modules || [];
  const current = modules.find((m) => m.current);
  const currentId = current?.id;
  const doneCount = modules.filter((m) => m.status === "done").length;

  return (
    <PatientShell>
      <PatientBar left="Home" leftHref="/patient/home" muted={false} />

      <div className="flex-1 overflow-y-auto px-5 pb-10">
        <DemyCompanion
          speech={
            status === "loading"
              ? "One moment — I’m opening your path…"
              : error
                ? "Something got in the way. We can head home and try again together."
                : demyOverviewSpeech({
                    complete: Boolean(progress?.complete),
                    activeTitle: current?.title,
                    doneCount,
                    moduleCount: modules.length,
                  })
          }
          mood={progress?.complete ? "cheer" : "guide"}
          className="mb-5"
        />

        <p className="font-gilroy text-[10px] uppercase tracking-[0.14em] text-dim mb-1">
          {progress?.complete ? "Sent to clinician" : "In progress"}
        </p>
        <h1 className="font-serif text-[28px] leading-tight mb-1">
          {entry?.topic || (progress?.complete ? "Completed intake" : "Your intake")}
        </h1>
        <p className="font-gilroy text-[13px] text-dim mb-6">
          {entry?.created_at ? partsFrom(entry.created_at) : null}
          {entry?.assigned_name ? ` · ${entry.assigned_name}` : ""}
        </p>

        {status === "loading" ? null : error ? (
          <p className="font-gilroy text-[13px] text-alarm">{error}</p>
        ) : (
          <>
            <IntakeOverview
              modules={modules}
              complete={Boolean(progress?.complete)}
              coveragePct={progress?.coverage_pct}
              initialModuleId={currentId}
              onContinue={progress?.complete ? null : continueIntake}
            />

            {entry?.note ? (
              <div className="mt-6 rounded-[22px] border border-green/25 bg-[#EAF3EC] p-4">
                <p className="font-gilroy text-[10px] uppercase tracking-[0.14em] text-green font-semibold mb-2">
                  Summary shared
                </p>
                <p className="font-gilroy text-[13px] text-dim leading-relaxed whitespace-pre-wrap">
                  {entry.note}
                </p>
              </div>
            ) : null}
          </>
        )}
      </div>
    </PatientShell>
  );
}
