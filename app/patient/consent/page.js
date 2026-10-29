"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import DemyCompanion from "@/components/DemyCompanion";
import { demyConsentSpeech } from "@/lib/demyCompanion";
import { patientConsent, storedUser, token } from "@/lib/api";

const promises = [
  {
    bg: "bg-purple",
    title: "Only your doctor reads this",
    body: "Your clinician sees your answers before your appointment. Nobody else does.",
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
        <rect x="4" y="8" width="12" height="9" rx="2" fill="#fff" />
        <path d="M7 8V6a3 3 0 0 1 6 0v2" stroke="#fff" strokeWidth="1.8" />
      </svg>
    ),
  },
  {
    bg: "bg-lime",
    title: "A short conversation",
    body: "A few minutes, in pieces. Stop whenever you want. We pick up where you left off and never ask the same thing twice.",
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
        <circle cx="10" cy="10" r="7" fill="none" stroke="#0A0A0B" strokeWidth="1.8" />
        <path d="M10 6v4l3 2" stroke="#0A0A0B" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
    ),
  },
  {
    bg: "bg-pink",
    title: "If something is urgent, say so",
    body: "Tell me at any point and we will stop the questions and get a person to you.",
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
        <path d="M10 3v9M10 15.5v.5" stroke="#0A0A0B" strokeWidth="2.2" strokeLinecap="round" />
      </svg>
    ),
  },
];

export default function ConsentPage() {
  const router = useRouter();
  const [agreed, setAgreed] = useState(false);
  const [user, setUser] = useState(null);

  useEffect(() => {
    if (!token.get()) {
      router.replace("/patient/login");
      return;
    }
    const u = storedUser.get();
    setUser(u);
    if (u?.id && patientConsent.has(u.id)) {
      router.replace("/patient/home");
    }
  }, [router]);

  const speech = useMemo(() => demyConsentSpeech(user), [user]);

  function continueAfterConsent() {
    const u = storedUser.get();
    if (u?.id) patientConsent.grant(u.id);
    router.push("/patient/home");
  }

  return (
    <PatientShell>
      <PatientBar left="Back" leftHref="/patient/login" />
      <div className="flex-1 flex flex-col justify-between px-5 pb-8">
        <div>
          <DemyCompanion speech={speech} mood="guide" className="mb-5" />

          <h1 className="font-serif text-[32px] leading-[1.05] mt-1 mb-5">
            Before we start,
            <br />
            three things.
          </h1>

          {promises.map((p) => (
            <div key={p.title} className="flex gap-3.5 mb-5">
              <div className={`shrink-0 w-11 h-11 rounded-2xl ${p.bg} grid place-items-center`}>{p.icon}</div>
              <div>
                <p className="font-semibold text-[14px] mb-1">{p.title}</p>
                <p className="text-[12px] text-dim leading-relaxed">{p.body}</p>
              </div>
            </div>
          ))}

          <button
            type="button"
            onClick={() => setAgreed((v) => !v)}
            aria-pressed={agreed}
            className={`w-full text-left rounded-card border p-3.5 flex gap-3 items-start transition-colors ${
              agreed ? "border-clay/40 bg-lime/30" : "border-line hover:bg-black/[0.03]"
            }`}
          >
            <span
              className={`w-5 h-5 rounded-md grid place-items-center shrink-0 mt-px ${
                agreed ? "bg-lime" : "border border-line2"
              }`}
            >
              {agreed && (
                <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
                  <path d="M2.5 6.3l2.3 2.3L9.5 4" stroke="#0A0A0B" strokeWidth="2" fill="none" strokeLinecap="round" />
                </svg>
              )}
            </span>
            <p className="text-[12px] text-dim leading-relaxed">
              I understand this helps my clinician prepare and does not give me a diagnosis — and Demy stays with me.
            </p>
          </button>
        </div>

        <button
          onClick={continueAfterConsent}
          disabled={!agreed}
          className="pill pill-lime w-full mt-8 disabled:opacity-40"
        >
          {agreed ? "I’m ready — walk with me" : "Agree above to continue"}
        </button>
      </div>
    </PatientShell>
  );
}
