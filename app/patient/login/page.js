"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Mark from "@/components/Mark";
import PatientShell from "@/components/PatientShell";
import AuthPanel from "@/components/AuthPanel";
import { patientApi, patientHomePath } from "@/lib/api";

const ACCOUNTS = [
  ["patient", "Demo Patient"],
  ["meera", "Meera Sen"],
  ["arjun", "Arjun Nair"],
  ["leela", "Leela Iyer"],
  ["kabir", "Kabir Das"],
];

export default function PatientLoginPage() {
  const router = useRouter();
  const [busyId, setBusyId] = useState("");
  const [error, setError] = useState("");

  async function signIn(id) {
    if (busyId) return;
    setError("");
    setBusyId(id);
    try {
      const user = await patientApi.login(id, "");
      router.push(patientHomePath(user));
    } catch (err) {
      setError(err?.message || "Sign in failed.");
      setBusyId("");
    }
  }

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

        <div
          className="mt-5 auth-card px-5 py-5 max-w-[380px] animate-rise-slow"
          style={{ animationDelay: "120ms" }}
        >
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
                <span className="font-serif text-[16px] text-fg leading-none">{name}</span>
                <span className="font-gilroy text-[11px] text-dim">{busyId === id ? "Signing in" : id}</span>
              </button>
            ))}
          </div>
          {error && <p className="text-[11.5px] text-alarm mt-3">{error}</p>}
        </div>
      </div>
    </PatientShell>
  );
}
