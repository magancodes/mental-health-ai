"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { token } from "@/lib/api";

/**
 * One place for the console's auth check. The token lives in localStorage, so
 * this can only run after mount — every doctor page renders through here.
 */
export default function DoctorGate({ children }) {
  const router = useRouter();
  const [state, setState] = useState("checking");

  useEffect(() => {
    if (token.get()) {
      setState("ready");
      return;
    }
    setState("out");
    router.replace("/doctor/login");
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
