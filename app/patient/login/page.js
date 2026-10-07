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
      <div className="flex-1 flex flex-col justify-between px-5 pt-10 pb-8">
        <div>
          <Mark size={30} />
          <AuthPanel
            role="patient"
            next="/patient/home"
            title="Patient sign in"
            subtitle="Create an account or continue with Google. Your intake stays with your clinic."
          />

          <form onSubmit={demoSubmit} className="mt-10 pt-8 border-t border-line max-w-[380px]" autoComplete="off">
            <p className="eyebrow mb-3">Demo accounts</p>
            <div className="flex gap-2 mb-3">
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="username"
                name="karma_demo_patient_user"
                autoComplete="off"
                className="flex-1 rounded-xl border border-line bg-transparent px-3 py-2.5 text-sm outline-none"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="password"
                name="karma_demo_patient_pass"
                autoComplete="new-password"
                className="w-[120px] rounded-xl border border-line bg-transparent px-3 py-2.5 text-sm outline-none"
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
            {error && <p className="text-[11.5px] text-[#FF8875] mb-3">{error}</p>}
            <button type="submit" disabled={busy} className="pill pill-ghost w-full h-11 text-[10px]">
              {busy ? "Signing in" : "Sign in with demo account"}
            </button>
          </form>
        </div>
        <Link href="/" className="inline-block mt-6 text-[11px] text-dim hover:text-fg">
          Back
        </Link>
      </div>
    </PatientShell>
  );
}
