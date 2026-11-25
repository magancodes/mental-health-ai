"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Mark from "@/components/Mark";
import AuthPanel from "@/components/AuthPanel";
import { doctorApi } from "@/lib/api";
import { clinician } from "@/lib/data";

const ACCOUNTS = [
  ["dr.mehta", "Dr. Ananya Mehta"],
  ["dr.khan", "Dr. Omar Khan"],
  ["nurse.ria", "Ria Joseph"],
  ["admin", "Clinic Admin"],
];

export default function LoginPage() {
  const router = useRouter();
  const [busyId, setBusyId] = useState("");
  const [error, setError] = useState("");

  async function signIn(id) {
    if (busyId) return;
    setError("");
    setBusyId(id);
    try {
      await doctorApi.login(id, "");
      router.push("/doctor/caseload");
    } catch (err) {
      setError(err?.message || "Sign in failed.");
      setBusyId("");
    }
  }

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

          <div className="mt-4 auth-card px-6 py-5">
            <p className="eyebrow mb-1">Demo accounts</p>
            <p className="font-gilroy text-[11.5px] text-dim mb-3 leading-relaxed">
              Choose an account that is already set up.
            </p>
            <div className="flex flex-col gap-2">
              {ACCOUNTS.map(([id, name]) => (
                <button
                  key={id}
                  type="button"
                  disabled={Boolean(busyId)}
                  onClick={() => signIn(id)}
                  className="flex items-center justify-between gap-3 rounded-xl border border-line bg-paper px-3.5 py-2.5 text-left hover:border-clay/40 disabled:opacity-60"
                >
                  <span className="font-gilroy text-[15px] font-semibold text-fg leading-none">{name}</span>
                  <span className="font-gilroy text-[11px] text-dim">{busyId === id ? "Signing in" : id}</span>
                </button>
              ))}
            </div>
            {error && <p className="text-[11.5px] text-alarm mt-3">{error}</p>}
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
