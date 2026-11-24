"use client";

import Link from "next/link";
import Mark from "@/components/Mark";
import AuthPanel from "@/components/AuthPanel";
import { clinician } from "@/lib/data";

export default function LoginPage() {
  return (
    <div className="min-h-[100dvh] flex bg-ink">
      <div className="flex-1 grid place-items-center px-6 py-12">
        <div className="w-full max-w-[400px]">
          <Link href="/" className="inline-flex items-center gap-2 text-[12px] text-dim hover:text-fg mb-5 font-gilroy">
            <span aria-hidden="true">←</span> Back
          </Link>

          <div className="auth-card px-6 py-8">
            <div className="flex items-center gap-2.5 mb-1">
              <Mark size={24} />
              <span className="font-gilroy text-[22px] font-semibold text-fg leading-none">Karma</span>
            </div>
            <AuthPanel
              role="clinician"
              next="/doctor/caseload"
              title="Clinician sign in"
              subtitle={clinician.clinic}
            />
            <p className="mt-4 font-gilroy text-[11.5px] text-dim leading-relaxed">
              Staff access is granted by your clinic. Signing in here does not create a clinician role.
            </p>
          </div>
        </div>
      </div>

      <div className="hidden lg:flex w-[42%] max-w-[520px] items-end justify-center px-12 pb-16 border-l border-line bg-panel">
        <div className="max-w-[320px]">
          <p className="font-gilroy text-[36px] font-semibold leading-[1.08] text-fg">
            Calm review,
            <br />
            ready evidence.
          </p>
          <p className="font-gilroy text-[14px] text-dim mt-4 leading-relaxed">
            Open a patient record with structured notes waiting for your judgment.
          </p>
        </div>
      </div>
    </div>
  );
}
