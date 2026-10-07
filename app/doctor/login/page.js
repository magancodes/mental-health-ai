"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Mark from "@/components/Mark";
import AuthPanel from "@/components/AuthPanel";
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
    <div className="min-h-[100dvh] flex">
      <div className="flex-1 grid place-items-center px-6 py-12">
        <div className="w-full max-w-[380px]">
          <Mark size={30} />
          <AuthPanel
            role="clinician"
            next="/doctor/caseload"
            title="Clinician sign in"
            subtitle={clinician.clinic}
          />

          <form onSubmit={demoSubmit} className="mt-10 pt-8 border-t border-line" autoComplete="off">
            <p className="eyebrow mb-3">Demo accounts</p>
            <div className="flex gap-2 mb-3">
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="username"
                name="karma_demo_clinician_user"
                autoComplete="off"
                className="flex-1 rounded-xl border border-line bg-transparent px-3 py-2.5 text-sm outline-none"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="password"
                name="karma_demo_clinician_pass"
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

          <Link href="/" className="inline-block mt-6 text-[11px] text-dim hover:text-fg">
            Not a clinician? Go back
          </Link>
        </div>
      </div>

      <div
        className="hidden lg:grid w-[440px] place-items-center border-l border-line shrink-0"
        style={{ background: "linear-gradient(160deg,#0E3A31,#0A0A0B)" }}
      >
        <svg viewBox="0 0 300 300" className="w-[300px]" aria-hidden="true">
          <circle cx="150" cy="150" r="120" fill="none" stroke="rgba(46,215,162,.16)" />
          <circle cx="150" cy="150" r="86" fill="none" stroke="rgba(46,215,162,.16)" />
          <path d="M150 30a120 120 0 0 1 0 240z" fill="rgba(46,215,162,.10)" />
        </svg>
      </div>
    </div>
  );
}
