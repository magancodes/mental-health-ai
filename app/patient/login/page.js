"use client";

import Link from "next/link";
import Mark from "@/components/Mark";
import PatientShell from "@/components/PatientShell";
import AuthPanel from "@/components/AuthPanel";

export default function PatientLoginPage() {
  return (
    <PatientShell>
      <div className="flex-1 flex flex-col px-5 pt-8 pb-8">
        <Link href="/" className="inline-flex items-center gap-2 text-[12px] text-dim hover:text-fg mb-4 w-fit animate-rise">
          <span aria-hidden="true">←</span> Back
        </Link>

        <div className="auth-card px-5 py-7 sm:px-6 animate-rise-slow">
          <div className="flex items-center gap-2.5 mb-1">
            <Mark size={24} />
            <span className="font-serif text-[22px] text-fg leading-none">Karma</span>
          </div>

          <AuthPanel
            role="patient"
            next="/patient/home"
            title="Welcome back"
            subtitle="Take a breath. Sign in when you are ready. Your intake stays with your clinic."
          />
        </div>
      </div>
    </PatientShell>
  );
}
