"use client";

import { useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { getSupabase } from "@/lib/supabase";
import { token, storedUser } from "@/lib/api";

const INTENT_KEY = "karma_role_intent";

export default function AuthCallbackPage() {
  const router = useRouter();
  const params = useSearchParams();

  useEffect(() => {
    let live = true;
    (async () => {
      const next = params.get("next") || "/";
      const supabase = getSupabase();
      if (!supabase) {
        router.replace("/");
        return;
      }
      const { data, error } = await supabase.auth.getSession();
      if (!live) return;
      if (error || !data.session?.access_token) {
        router.replace(next.includes("doctor") ? "/doctor/login" : "/patient/login");
        return;
      }
      const role = localStorage.getItem(INTENT_KEY) || (next.includes("doctor") ? "clinician" : "patient");
      token.set(data.session.access_token);
      try {
        const res = await fetch("/api/auth/sync", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${data.session.access_token}`,
            "X-Karma-Token": data.session.access_token,
          },
          body: JSON.stringify({ role }),
        });
        const body = await res.json().catch(() => ({}));
        if (res.ok) storedUser.set(body.user);
      } catch {
        /* session token is still set */
      }
      localStorage.removeItem(INTENT_KEY);
      router.replace(next);
    })();
    return () => {
      live = false;
    };
  }, [params, router]);

  return (
    <div className="min-h-[100dvh] grid place-items-center px-6">
      <p className="eyebrow">Signing you in</p>
    </div>
  );
}
