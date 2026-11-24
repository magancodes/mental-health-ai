"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getSupabase, isSupabaseConfigured } from "@/lib/supabase";
import { token, adoptUser, patientHomePath } from "@/lib/api";

const INTENT_KEY = "karma_role_intent";

export default function AuthPanel({ role, next, title, subtitle }) {
  const router = useRouter();
  const [mode, setMode] = useState("signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  // Chrome ignores autocomplete=off on login forms; unlock on focus instead.
  const [fieldsOpen, setFieldsOpen] = useState(false);

  useEffect(() => {
    setName("");
    setEmail("");
    setPassword("");
    // Autofill often lands after first paint — clear again shortly after.
    const id = window.setTimeout(() => {
      setEmail("");
      setPassword("");
    }, 50);
    return () => window.clearTimeout(id);
  }, [mode]);

  const configured = isSupabaseConfigured();

  async function finish(session) {
    if (!session?.access_token) {
      setNotice("Check your email to confirm the account, then sign in.");
      return;
    }
    token.set(session.access_token);
    const res = await fetch("/api/auth/sync", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${session.access_token}`,
        "X-Karma-Token": session.access_token,
      },
      body: JSON.stringify({}),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || data.error || "Could not save your profile");
    }
    const serverRole = data.user?.role || "patient";
    if (role !== "patient" && serverRole === "patient") {
      throw new Error("This account is not staff. Ask your clinic to grant access.");
    }
    if (role === "patient" && serverRole !== "patient") {
      // Staff accounts opening the patient door still land on patient home only
      // when they choose that path; keep server role authoritative.
    }
    adoptUser(data.user);
    router.replace(serverRole === "patient" ? patientHomePath(data.user) : next);
  }

  async function onSubmit(e) {
    e.preventDefault();
    if (busy) return;
    setError("");
    setNotice("");
    if (!configured) {
      setError("Supabase is not configured in this build.");
      return;
    }
    if (!email.trim() || !password) {
      setError("Email and password are required.");
      return;
    }
    if (mode === "signup" && password.length < 6) {
      setError("Password needs at least 6 characters.");
      return;
    }
    const supabase = getSupabase();
    setBusy(true);
    try {
      if (mode === "signup") {
        const { data, error: err } = await supabase.auth.signUp({
          email: email.trim(),
          password,
          options: {
            // Never send a privileged role in metadata — server assigns patient.
            data: { name: name.trim() || undefined },
            emailRedirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent(next)}`,
          },
        });
        if (err) throw err;
        await finish(data.session);
      } else {
        const { data, error: err } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });
        if (err) throw err;
        await finish(data.session);
      }
    } catch (err) {
      setError(err?.message || "Sign in failed.");
    } finally {
      setBusy(false);
    }
  }

  async function onGoogle() {
    if (!configured) {
      setError("Supabase is not configured in this build.");
      return;
    }
    setError("");
    localStorage.setItem(INTENT_KEY, role);
    const supabase = getSupabase();
    const { error: err } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: {
        redirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent(next)}`,
      },
    });
    if (err) setError(err.message);
  }

  function unlockFields() {
    if (!fieldsOpen) setFieldsOpen(true);
  }

  return (
    <form onSubmit={onSubmit} className="w-full max-w-[380px]" autoComplete="off">
      <h1 className="font-serif text-[38px] leading-[1.05] mt-5 mb-2 text-fg">{title}</h1>
      <p className="text-[13.5px] text-dim mb-6 leading-relaxed">{subtitle}</p>

      <div className="flex gap-1 p-1 rounded-pill bg-panel2/80 border border-line mb-6">
        <button
          type="button"
          onClick={() => setMode("signin")}
          className={`flex-1 h-10 rounded-pill text-[12px] font-medium transition-colors ${
            mode === "signin" ? "bg-clay text-panel shadow-lift" : "text-dim hover:text-fg"
          }`}
        >
          Sign in
        </button>
        <button
          type="button"
          onClick={() => setMode("signup")}
          className={`flex-1 h-10 rounded-pill text-[12px] font-medium transition-colors ${
            mode === "signup" ? "bg-clay text-panel shadow-lift" : "text-dim hover:text-fg"
          }`}
        >
          Create account
        </button>
      </div>

      {/* Hidden decoys absorb browser password-manager autofill. */}
      <input
        type="text"
        name="karma_decoy_user"
        tabIndex={-1}
        autoComplete="username"
        aria-hidden="true"
        className="absolute opacity-0 pointer-events-none h-0 w-0"
      />
      <input
        type="password"
        name="karma_decoy_pass"
        tabIndex={-1}
        autoComplete="current-password"
        aria-hidden="true"
        className="absolute opacity-0 pointer-events-none h-0 w-0"
      />

      {mode === "signup" && (
        <>
          <label className="eyebrow block mb-2">Name</label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Your name"
            name="karma_display_name"
            autoComplete="off"
            className="field mb-3.5"
          />
        </>
      )}

      <label className="eyebrow block mb-2">Email</label>
      <input
        type="text"
        inputMode="email"
        name={`karma_${role}_email`}
        autoComplete="off"
        autoCorrect="off"
        autoCapitalize="none"
        spellCheck={false}
        readOnly={!fieldsOpen}
        onFocus={unlockFields}
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        placeholder="you@clinic.com"
        className="field mb-3.5"
      />

      <label className="eyebrow block mb-2">Password</label>
      <input
        type="password"
        name={`karma_${role}_password`}
        autoComplete="new-password"
        readOnly={!fieldsOpen}
        onFocus={unlockFields}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        placeholder="At least 6 characters"
        className="field mb-5"
      />

      {error && (
        <div className="rounded-2xl border border-alarm/25 bg-alarm/[0.08] px-4 py-3 mb-3.5">
          <p className="text-[11.5px] text-alarm leading-relaxed">{error}</p>
        </div>
      )}
      {notice && (
        <p className="text-[12px] text-green leading-relaxed mb-3.5">{notice}</p>
      )}

      <button type="submit" disabled={busy} className="pill pill-lime w-full h-[52px] disabled:opacity-50">
        {busy ? "Working" : mode === "signup" ? "Create account" : "Continue"}
      </button>

      <p className="auth-divider">or</p>

      <button
        type="button"
        onClick={onGoogle}
        disabled={busy}
        className="pill pill-ghost w-full h-[52px] disabled:opacity-50"
      >
        Continue with Google
      </button>
    </form>
  );
}

export { INTENT_KEY };
