"use client";

import Link from "next/link";
import ConsoleShell from "@/components/ConsoleShell";
import PatientRail from "@/components/PatientRail";
import DoctorGate from "@/components/DoctorGate";
import { ErrorPanel, PanelSkeleton } from "@/components/DoctorStates";
import { RecordProvider, useRecord } from "@/components/RecordContext";

function Missing() {
  return (
    <div data-theme="clinician" className="min-h-[100dvh] grid place-items-center px-6 bg-ink text-fg">
      <div className="clinician-surface max-w-[420px] p-6">
        <p className="text-[13px] font-semibold mb-2">Session not found</p>
        <p className="text-[14px] text-dim leading-relaxed mb-4">
          That session is not on this clinician&apos;s list. Empty calls are dropped, and only
          useful intakes stay on the patient profile.
        </p>
        <Link href="/doctor/caseload" className="pill pill-secondary pill-sm">
          Back to caseload
        </Link>
      </div>
    </div>
  );
}

function Console({ sessionId, children }) {
  const { status, patient, error, reload } = useRecord();

  if (status === "missing") return <Missing />;

  return (
    <ConsoleShell
      sessionId={sessionId}
      patient={patient}
      rail={<PatientRail patient={patient} sessionId={sessionId} />}
      dock={null}
    >
      {status === "loading" && (
        <div className="max-w-[1100px] flex flex-col gap-3.5">
          <PanelSkeleton lines={4} />
          <PanelSkeleton lines={3} />
          <PanelSkeleton lines={2} />
        </div>
      )}
      {status === "error" && (
        <div className="max-w-[1100px]">
          <ErrorPanel message={error} onRetry={reload} />
        </div>
      )}
      {status === "ready" && children}
    </ConsoleShell>
  );
}

export default function PatientLayout({ children, params }) {
  return (
    <DoctorGate>
      <RecordProvider sessionId={params.id}>
        <Console sessionId={params.id}>{children}</Console>
      </RecordProvider>
    </DoctorGate>
  );
}
