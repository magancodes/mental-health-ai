"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Mark from "@/components/Mark";
import AuthPanel from "@/components/AuthPanel";
import { doctorApi } from "@/lib/api";
import { clinician } from "@/lib/data";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function demoSubmit(e) {
    e.preventDefault();
    if (busy) return;
    setError("");
    setBusy(true);
    try {
      await doctorApi.login(username.trim(), password);
      router.push("/doctor/caseload");
    } catch (err) {
      setError(err?.message || "Sign in failed.");
      setBusy(false);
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

          <form onSubmit={demoSubmit} className="mt-4 auth-card px-6 py-5" autoComplete="off">
            <p className="eyebrow mb-3">Local demo login</p>
            <p className="font-gilroy text-[11.5px] text-dim mb-3 leading-relaxed">
              Available only when the server enables demo auth. Type credentials from your local env — nothing is prefilled.
            </p>
            <div className="flex gap-2 mb-3">
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="username"
                name="karma_demo_clinician_user"
                autoComplete="off"
                className="field flex-1 !py-2.5 !rounded-xl"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="password"
                name="karma_demo_clinician_pass"
                autoComplete="new-password"
                className="field w-[120px] !py-2.5 !rounded-xl"
              />
            </div>
            {error && <p className="text-[11.5px] text-alarm mb-3">{error}</p>}
            <button type="submit" disabled={busy} className="pill pill-ghost w-full h-11 text-[10px]">
              {busy ? "Signing in" : "Sign in with demo"}
            </button>
          </form>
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
