"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Mark from "@/components/Mark";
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
  const [users, setUsers] = useState([]);
  const [usersFailed, setUsersFailed] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [trust, setTrust] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    doctorApi
      .users()
      .then((data) => {
        if (!live) return;
        const list = Array.isArray(data?.users) ? data.users : [];
        setUsers(list);
        setUsername((prev) => prev || list[0]?.id || "");
      })
      .catch(() => {
        if (live) setUsersFailed(true);
      });
    return () => {
      live = false;
    };
  }, []);

  async function submit(e) {
    e.preventDefault();
    if (busy) return;
    setError("");
    if (!username.trim() || !password) {
      setError("Pick an account and enter its password.");
      return;
    }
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
        <form onSubmit={submit} className="w-full max-w-[380px]">
          <Mark size={30} />
          <h1 className="font-serif text-[40.5px] leading-none mt-6 mb-2">Clinician sign in</h1>
          <p className="text-[12px] text-dim mb-7">{clinician.clinic}</p>

          <label htmlFor="karma-user" className="eyebrow block mb-2">
            Clinician account
          </label>
          {usersFailed ? (
            <input
              id="karma-user"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="dr.mehta"
              autoComplete="username"
              className="w-full rounded-xl border border-line bg-transparent px-4 py-3.5 mb-3.5 text-sm outline-none focus:border-line2"
            />
          ) : (
            <select
              id="karma-user"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-xl border border-line bg-panel2 px-4 py-3.5 mb-3.5 text-sm outline-none focus:border-line2 appearance-none"
            >
              {!users.length && <option value="">Loading accounts</option>}
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name} â€” {u.role}
                </option>
              ))}
            </select>
          )}

          <label htmlFor="karma-pass" className="eyebrow block mb-2">
            Password
          </label>
          <input
            id="karma-pass"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="â€¢â€¢â€¢â€¢â€¢â€¢â€¢â€¢â€¢â€¢"
            autoComplete="current-password"
            className="w-full rounded-xl border border-line bg-transparent px-4 py-3.5 mb-3.5 text-sm tracking-[0.2em] outline-none focus:border-line2 placeholder:text-faint"
          />

          <button
            type="button"
            onClick={() => setTrust((v) => !v)}
            aria-pressed={trust}
            className="flex items-center gap-2.5 mb-6 text-left"
          >
            <span
              className={`w-[17px] h-[17px] rounded-[5px] grid place-items-center shrink-0 ${
                trust ? "bg-lime" : "border border-line2"
              }`}
            >
              {trust && (
                <svg width="10" height="10" viewBox="0 0 12 12" aria-hidden="true">
                  <path
                    d="M2.5 6.3l2.3 2.3L9.5 4"
                    stroke="#0A0A0B"
                    strokeWidth="2.2"
                    fill="none"
                    strokeLinecap="round"
                  />
                </svg>
              )}
            </span>
            <span className="text-[12px] text-dim">Trust this device for 12 hours</span>
          </button>

          {error && (
            <div className="rounded-xl border border-alarm/40 bg-alarm/[0.06] px-4 py-3 mb-3.5">
              <p className="text-[11.5px] text-[#FF8875] leading-relaxed">{error}</p>
            </div>
          )}

          <button type="submit" disabled={busy} className="pill pill-lime w-full h-[52px] disabled:opacity-50">
            {busy ? "Signing in" : "Sign in"}
          </button>

          <div className="mt-5">
            <p className="eyebrow mb-2">Demo accounts</p>
            <div className="flex flex-wrap gap-1.5">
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
          </div>

          <p className="text-[10px] text-faint leading-relaxed mt-5">
            Every record you open is logged with your registration number. Karma AI never finalises a diagnosis, and no
            output leaves this console without your sign off.
          </p>

          <Link href="/" className="inline-block mt-6 text-[11px] text-dim hover:text-fg">
            Not a clinician? Go back
          </Link>
        </form>
      </div>

      <div
        className="hidden lg:grid w-[440px] place-items-center border-l border-line shrink-0"
        style={{ background: "linear-gradient(160deg,#0E3A31,#0A0A0B)" }}
      >
        <svg viewBox="0 0 300 300" className="w-[300px]" aria-hidden="true">
          <circle cx="150" cy="150" r="120" fill="none" stroke="rgba(46,215,162,.16)" />
          <circle cx="150" cy="150" r="86" fill="none" stroke="rgba(46,215,162,.16)" />
          <path d="M150 30a120 120 0 0 1 0 240z" fill="rgba(46,215,162,.10)" />
          <g fill="#2ED7A2">
            {[
              [110, 150], [110, 172],
              [132, 128], [132, 150], [132, 172],
              [154, 106], [154, 128], [154, 150], [154, 172],
              [176, 128], [176, 150], [176, 172],
              [198, 150], [198, 172],
            ].map(([cx, cy]) => (
              <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r="5" />
            ))}
          </g>
        </svg>
      </div>
    </div>
  );
}
