"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

/** Journal moved to patient home — keep this path working for old links. */
export default function JournalRedirectPage() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/patient/home");
  }, [router]);
  return null;
}
