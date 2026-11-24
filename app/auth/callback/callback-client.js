"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { getSupabase } from "@/lib/supabase";
import { token, adoptUser, patientHomePath, storedUser } from "@/lib/api";

const INTENT_KEY = "karma_role_intent";

async function waitForSession(supabase) {
  const code = new URLSearchParams(window.location.search).get("code");
  if (code) {
    const { data } = await supabase.auth.exchangeCodeForSession(code);
    if (data?.session) return data.session;
  }

  const existing = await supabase.auth.getSession();
  if (existing.data?.session) return existing.data.session;

  return new Promise((resolve) => {
    const { data: sub } = supabase.auth.onAuthStateChange((_event, session) => {
      if (!session) return;
      sub.subscription.unsubscribe();
      resolve(session);
    });
    setTimeout(() => {
      sub.subscription.unsubscribe();
      resolve(null);
    }, 5000);
  });
}

export default function AuthCallbackPage() {
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    (async () => {
      const next = params.get("next") || "/";
      const login = next.includes("doctor") ? "/doctor/login" : "/patient/login";
      const supabase = getSupabase();
      if (!supabase) {
        router.replace("/");
        return;
      }

      const session = await waitForSession(supabase);
      if (!live) return;
      if (!session?.access_token) {
        setError("Google signed in, but this tab did not keep the session. Try email sign-in, or open the link again from the Vercel site.");
        setTimeout(() => router.replace(login), 2500);
        return;
      }

      const door =
        localStorage.getItem(INTENT_KEY) || (next.includes("doctor") ? "clinician" : "patient");
      token.set(session.access_token);
      let serverRole = "patient";
      try {
        const res = await fetch("/api/auth/sync", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${session.access_token}`,
            "X-Karma-Token": session.access_token,
          },
          body: JSON.stringify({}),
        });
        const body = await res.json().catch(() => ({}));
        if (res.ok && body.user) {
          adoptUser(body.user);
          serverRole = body.user.role || "patient";
        } else {
          adoptUser({ id: session.user?.id, name: session.user?.email, role: "patient" });
        }
      } catch {
        adoptUser({ id: session.user?.id, name: session.user?.email, role: "patient" });
      }
      localStorage.removeItem(INTENT_KEY);
      if (door !== "patient" && serverRole === "patient") {
        setError("This account is not staff. Ask your clinic to grant access.");
        setTimeout(() => router.replace(login), 2500);
        return;
      }
      if (serverRole === "patient" || (typeof next === "string" && next.includes("/patient"))) {
        router.replace(patientHomePath(storedUser.get()));
      } else {
        router.replace(next);
      }
    })();
    return () => {
      live = false;
    };
  }, [params, router]);

  return (
    <div className="min-h-[100dvh] grid place-items-center px-6">
      <p className="eyebrow">{error || "Signing you in"}</p>
    </div>
  );
}
