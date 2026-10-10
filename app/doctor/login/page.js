"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Mark from "@/components/Mark";
import AuthPanel from "@/components/AuthPanel";
import DarkModeToggle from "@/components/DarkModeToggle";
import { doctorApi } from "@/lib/api";
import { clinician } from "@/lib/data";

const DEMO = [
  ["dr.mehta", "mehta"],
  ["dr.khan", "khan"],
  ["nurse.ria", "ria"],
  ["admin", "admin"],
];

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
    <div data-theme="clinician" className="min-h-[100dvh] flex bg-ink text-fg relative">
      <div className="absolute top-4 right-4 z-20">
        <DarkModeToggle variant="clinician" />
      </div>
      <div className="flex-1 grid place-items-center px-6 py-12">
        <div className="w-full max-w-[400px]">
          <Mark size={28} color="var(--color-action)" />
          <AuthPanel
            role="clinician"
            next="/doctor/caseload"
            title="Clinician sign in"
            subtitle={clinician.clinic}
          />

          <form onSubmit={demoSubmit} className="mt-10 pt-8 border-t border-line" autoComplete="off">
            <p className="type-meta font-medium mb-3">Demo accounts</p>
            <div className="flex gap-2 mb-3">
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="username"
                name="karma_demo_clinician_user"
                autoComplete="off"
                className="field flex-1"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="password"
                name="karma_demo_clinician_pass"
                autoComplete="new-password"
                className="field w-[120px]"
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
                  className="qref hover:text-fg"
                >
                  {id} / {pass}
                </button>
              ))}
            </div>
            {error && (
              <p role="alert" className="type-meta text-[color:var(--color-danger)] mb-3">
                {error}
              </p>
            )}
            <button type="submit" disabled={busy} className="pill pill-secondary w-full">
              {busy ? "Signing in" : "Sign in with demo account"}
            </button>
          </form>

          <Link href="/" className="inline-block mt-6 type-meta hover:text-fg">
            Not a clinician? Go back
          </Link>
        </div>
      </div>

      <div
        className="hidden lg:flex w-[420px] flex-col justify-between p-10 shrink-0 text-[color:var(--color-sidebar-text)]"
        style={{ background: "var(--color-sidebar)" }}
      >
        <div>
          <p className="text-[13px] text-[color:var(--color-sidebar-muted)] mb-3">Karma AI</p>
          <p className="text-[28px] font-semibold leading-tight tracking-[-0.02em] max-w-[16ch]">
            Clinical decision support, prepared for your judgment.
          </p>
        </div>
        <p className="text-[13px] leading-relaxed text-[color:var(--color-sidebar-muted)] max-w-[32ch]">
          Review provisional findings, interview evidence, and sign off — without treating AI
          output as a diagnosis.
        </p>
      </div>
    </div>
  );
}
