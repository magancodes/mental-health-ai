"use client";

import { useEffect } from "react";
import { useParams, useRouter } from "next/navigation";

/** Legacy deep link → connected intake overview. */
export default function ModuleResponsesRedirect() {
  const router = useRouter();
  const params = useParams();
  const sessionId = String(params?.id || "").trim();

  useEffect(() => {
    if (!sessionId) {
      router.replace("/patient/home");
      return;
    }
    router.replace(`/patient/intake/${encodeURIComponent(sessionId)}`);
  }, [router, sessionId]);

  return null;
}
