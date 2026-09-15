"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { doctorApi } from "@/lib/api";

/**
 * Clinician sign-out. Always lands on /doctor/login (replace, not back) so
 * iOS Safari / standalone cannot swipe back into a cached caseload session.
 */
export default function ClinicianLogout() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function logout() {
    if (busy) return;
    setBusy(true);
    try {
      await doctorApi.logout();
    } catch {
      /* doctorApi.logout clears the token even if the network call fails */
    }
    router.replace("/doctor/login");
  }

  return (
    <button type="button" onClick={logout} disabled={busy} className="pill pill-ghost pill-sm">
      {busy ? "Signing out" : "Log out"}
    </button>
  );
}
