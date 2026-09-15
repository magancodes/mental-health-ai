"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { token } from "@/lib/api";

/**
 * One place for the console's auth check. The token lives in localStorage, so
 * this can only run after mount — every doctor page renders through here.
 *
 * iOS Safari and standalone PWAs can restore this page from bfcache after
 * logout (pageshow.persisted). Re-check the token then; never history.back().
 */
export default function DoctorGate({ children }) {
  const router = useRouter();
  const [state, setState] = useState("checking");

  useEffect(() => {
    function admit() {
      if (token.get()) {
        setState("ready");
        return;
      }
      setState("out");
      router.replace("/doctor/login");
    }

    admit();

    function onPageShow(event) {
      if (event.persisted || !token.get()) admit();
    }

    function onResume() {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
      if (!token.get()) admit();
    }

    window.addEventListener("pageshow", onPageShow);
    window.addEventListener("focus", onResume);
    document.addEventListener("visibilitychange", onResume);
    return () => {
      window.removeEventListener("pageshow", onPageShow);
      window.removeEventListener("focus", onResume);
      document.removeEventListener("visibilitychange", onResume);
    };
  }, [router]);

  if (state === "ready") return children;

  return (
    <div className="min-h-[100dvh] grid place-items-center px-6">
      <p className="eyebrow">
        {state === "checking" ? "Checking your session" : "Signing you in first"}
      </p>
    </div>
  );
}
