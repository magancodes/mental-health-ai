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

  // Kill the document scrollbar so only the console's inner pane scrolls.
  useEffect(() => {
    if (state !== "ready") return undefined;
    const html = document.documentElement;
    const { body } = document;
    const prevHtml = html.style.overflow;
    const prevBody = body.style.overflow;
    html.style.overflow = "hidden";
    body.style.overflow = "hidden";
    return () => {
      html.style.overflow = prevHtml;
      body.style.overflow = prevBody;
    };
  }, [state]);

  if (state === "ready") {
    return (
      <div
        data-theme="clinician"
        className="bg-ink text-fg fixed inset-0 overflow-hidden flex flex-col"
      >
        {children}
      </div>
    );
  }

  return (
    <div data-theme="clinician" className="min-h-[100dvh] grid place-items-center px-6 bg-ink text-fg">
      <p className="type-meta">
        {state === "checking" ? "Checking your session" : "Signing you in first"}
      </p>
    </div>
  );
}
