"use client";

import Link from "next/link";
import Mark from "@/components/Mark";
import PatientShell from "@/components/PatientShell";
import AuthPanel from "@/components/AuthPanel";

export default function PatientLoginPage() {
  return (
    <PatientShell>
      <div className="flex-1 flex flex-col justify-between px-5 pt-10 pb-8">
        <div>
          <Mark size={30} />
          <AuthPanel
            role="patient"
            next="/patient/consent"
            title="Patient sign in"
            subtitle="Create an account or continue with Google. Your intake stays with your clinic."
          />
        </div>
        <Link href="/" className="inline-block mt-6 text-[11px] text-dim hover:text-fg">
          Back
        </Link>
      </div>
    </PatientShell>
  );
}
