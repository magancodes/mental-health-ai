"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Mark from "@/components/Mark";
import PatientShell from "@/components/PatientShell";
import AuthPanel from "@/components/AuthPanel";
import { patientApi, patientHomePath } from "@/lib/api";

const DEMO = [
  ["patient", "patient"],
  ["meera", "meera"],
  ["arjun", "arjun"],
  ["leela", "leela"],
  ["kabir", "kabir"],
];

export default function PatientLoginPage() {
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
      const user = await patientApi.login(username.trim(), password);
      router.push(patientHomePath(user));
    } catch (err) {
      setError(err?.message || "Sign in failed.");
      setBusy(false);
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

        <form
          onSubmit={demoSubmit}
          className="mt-5 auth-card px-5 py-5 max-w-[380px] animate-rise-slow"
          style={{ animationDelay: "120ms" }}
          autoComplete="off"
        >
          <p className="eyebrow mb-3">Try a demo account</p>
          <div className="flex gap-2 mb-3">
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="username"
              name="karma_demo_patient_user"
              autoComplete="off"
              className="field flex-1 !py-2.5 !rounded-xl"
            />
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="password"
              name="karma_demo_patient_pass"
              autoComplete="new-password"
              className="field w-[120px] !py-2.5 !rounded-xl"
            />
          </div>
          <div className="flex flex-wrap gap-1.5 mb-3">
            {DEMO.map(([id, pass]) => (
              <button
                key={id}
                type="button"
                onClick={() => {
                  setUsername(id);
                  setPassword(pass);
                  setError("");
                }}
                className="qref hover:text-fg hover:border-clay/40"
              >
                {id}
              </button>
            ))}
          </div>
          {error && <p className="text-[11.5px] text-alarm mb-3">{error}</p>}
          <button type="submit" disabled={busy} className="pill pill-ghost w-full h-11 text-[10px]">
            {busy ? "Signing in" : "Sign in with demo"}
          </button>
        </form>
      </div>
    </PatientShell>
  );
}
