"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function LanguagePage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/patient/consent");
  }, [router]);

  return null;
}
