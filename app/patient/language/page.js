"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { patientHomePath, storedUser, token } from "@/lib/api";

export default function LanguagePage() {
  const router = useRouter();

  useEffect(() => {
    if (!token.get()) {
      router.replace("/patient/login");
      return;
    }
    router.replace(patientHomePath(storedUser.get()));
  }, [router]);

  return null;
}
