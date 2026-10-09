"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Fraunces } from "next/font/google";
import Mark from "@/components/Mark";
import PatientShell from "@/components/PatientShell";
import AuthPanel from "@/components/AuthPanel";
import { patientApi, patientHomePath } from "@/lib/api";

const display = Fraunces({
  subsets: ["latin"],
  weight: ["500", "600"],
  display: "swap",
  variable: "--font-role-display",
});

const DEMO = [
  ["patient", "patient"],
  ["meera", "meera"],
  ["arjun", "arjun"],
  ["leela", "leela"],
  ["kabir", "kabir"],
];

const displayFont = { fontFamily: "var(--font-role-display), Georgia, serif" };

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
      <div
        className={`${display.variable} patient-atmosphere flex-1 flex flex-col min-h-[100dvh]`}
      >
        <div className="flex-1 flex flex-col px-5 pt-10 pb-8">
          <header className="role-enter role-enter-1 pr-12">
            <Mark size={36} />
            <p className="mt-4 text-[12px] font-semibold uppercase tracking-[0.14em] text-dim">
              Karma AI
            </p>
          </header>

          <div className="role-enter role-enter-2 mt-2">
            <AuthPanel
              role="patient"
              next="/patient/home"
              title={
                <>
                  Patient
                  <br />
                  sign in
                </>
              }
              titleClassName="mt-4 mb-3 text-[34px] font-medium leading-[1.12] tracking-[-0.03em] text-fg"
              titleStyle={displayFont}
              subtitle="Create an account or continue with Google. Your intake stays with your clinic."
            />
          </div>

          <form
            onSubmit={demoSubmit}
            className="role-enter role-enter-3 mt-8 pt-7 border-t border-line max-w-[380px]"
            autoComplete="off"
          >
            <p className="text-[12px] font-medium text-faint mb-3 tracking-[0.02em]">
              Demo accounts
            </p>
            <div className="flex gap-2 mb-3">
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="username"
                name="karma_demo_patient_user"
                autoComplete="off"
                className="flex-1 rounded-xl border border-line bg-panel/80 px-3 py-2.5 text-sm outline-none focus:border-[color:var(--color-action)]"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="password"
                name="karma_demo_patient_pass"
                autoComplete="new-password"
                className="w-[120px] rounded-xl border border-line bg-panel/80 px-3 py-2.5 text-sm outline-none focus:border-[color:var(--color-action)]"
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
                  className="rounded-lg border border-line bg-panel/70 px-2.5 py-1 font-mono text-[11px] text-dim hover:text-fg hover:border-[color:var(--color-action)] transition-colors"
                >
                  {id} / {pass}
                </button>
              ))}
            </div>
            {error && (
              <p className="type-meta text-[color:var(--color-danger)] mb-3">{error}</p>
            )}
            <button type="submit" disabled={busy} className="pill pill-secondary w-full rounded-xl">
              {busy ? "Signing in" : "Sign in with demo account"}
            </button>
          </form>

          <Link
            href="/"
            className="inline-block mt-auto pt-8 text-[12px] font-medium text-dim hover:text-fg"
          >
            ← Back
          </Link>
        </div>
      </div>
    </PatientShell>
  );
}
