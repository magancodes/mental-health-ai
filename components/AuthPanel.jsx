"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getSupabase, isSupabaseConfigured } from "@/lib/supabase";
import { token, adoptUser, patientHomePath } from "@/lib/api";

const INTENT_KEY = "karma_role_intent";

export default function AuthPanel({
  role,
  next,
  title,
  subtitle,
  titleClassName = "type-page mt-6 mb-2",
  titleStyle,
}) {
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
      body: JSON.stringify({ role }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || data.error || "Could not save your profile");
    }
    adoptUser(data.user);
    router.replace(role === "patient" ? patientHomePath(data.user) : next);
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
            data: { role, name: name.trim() || undefined },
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
      {title ? (
        <h1 className={titleClassName} style={titleStyle}>
          {title}
        </h1>
      ) : null}
      {subtitle ? <p className="type-support text-dim mb-7 leading-relaxed">{subtitle}</p> : null}

      <div className="flex gap-2 mb-6" role="tablist" aria-label="Account mode">
        <button
          type="button"
          role="tab"
          aria-selected={mode === "signin"}
          onClick={() => setMode("signin")}
          className={`flex-1 min-h-[44px] rounded-xl text-sm font-semibold transition-colors ${
            mode === "signin"
              ? "bg-action text-action-fg"
              : "bg-panel/90 border border-line text-dim hover:text-fg"
          }`}
        >
          Sign in
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === "signup"}
          onClick={() => setMode("signup")}
          className={`flex-1 min-h-[44px] rounded-xl text-sm font-semibold transition-colors ${
            mode === "signup"
              ? "bg-action text-action-fg"
              : "bg-panel/90 border border-line text-dim hover:text-fg"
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
          <label className="block type-meta font-medium text-fg mb-2">Name</label>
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

      <label className="block type-meta font-medium text-fg mb-2">Email</label>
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
        placeholder="Email"
        className="field mb-3.5"
      />

      <label className="block type-meta font-medium text-fg mb-2">Password</label>
      <input
        type="password"
        name={`karma_${role}_password`}
        autoComplete="new-password"
        readOnly={!fieldsOpen}
        onFocus={unlockFields}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        placeholder="Password"
        className="field mb-4"
      />

      {error && (
        <div role="alert" className="rounded-lg border border-[color:var(--color-danger)] bg-[color:var(--color-danger-bg)] px-4 py-3 mb-3.5">
          <p className="type-support text-[color:var(--color-danger)] leading-relaxed">{error}</p>
        </div>
      )}
      {notice && (
        <p role="status" className="type-support text-green leading-relaxed mb-3.5">{notice}</p>
      )}

      <button type="submit" disabled={busy} className="pill pill-primary w-full disabled:opacity-50">
        {busy ? "Working" : mode === "signup" ? "Create account" : "Sign in"}
      </button>

      <button
        type="button"
        onClick={onGoogle}
        disabled={busy}
        className="pill pill-secondary w-full mt-3 disabled:opacity-50"
      >
        Continue with Google
      </button>
    </form>
  );
}

export { INTENT_KEY };
