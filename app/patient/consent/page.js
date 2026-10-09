"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import { patientConsent, storedUser, token } from "@/lib/api";

const promises = [
  {
    bg: "bg-action text-action-fg",
    title: "Only your doctor reads this",
    body: "Your clinician sees your answers before your appointment. Nobody else does.",
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
        <rect x="4" y="8" width="12" height="9" rx="2" fill="currentColor" opacity=".25" />
        <path d="M7 8V6a3 3 0 0 1 6 0v2" stroke="currentColor" strokeWidth="1.8" />
      </svg>
    ),
  },
  {
    bg: "bg-accent text-fg border border-line",
    title: "A short conversation",
    body: "A few minutes, in pieces. Stop whenever you want. We pick up where you left off and never ask the same thing twice.",
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
        <circle cx="10" cy="10" r="7" fill="none" stroke="currentColor" strokeWidth="1.8" />
        <path d="M10 6v4l3 2" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
    ),
  },
  {
    bg: "bg-[color:var(--color-danger-bg)] text-[color:var(--color-danger)] border border-[color:var(--color-danger)]",
    title: "If something is urgent, say so",
    body: "Tell Karma at any point and we will stop the questions and get a person to you.",
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
        <path d="M10 3v9M10 15.5v.5" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
      </svg>
    ),
  },
];

export default function ConsentPage() {
  const router = useRouter();
  const [agreed, setAgreed] = useState(false);

  useEffect(() => {
    if (!token.get()) {
      router.replace("/patient/login");
      return;
    }
    const user = storedUser.get();
    if (user?.id && patientConsent.has(user.id)) {
      router.replace("/patient/home");
    }
  }, [router]);

  function continueAfterConsent() {
    const user = storedUser.get();
    if (user?.id) patientConsent.grant(user.id);
    router.push("/patient/home");
  }

  return (
    <PatientShell>
      <PatientBar left="Back" leftHref="/patient/login" />
      <div className="flex-1 flex flex-col justify-between px-5 pb-8">
        <div>
          <h1 className="type-page mt-1 mb-6">
            Before we start,
            <br />
            three things.
          </h1>

          {promises.map((p) => (
            <div key={p.title} className="flex gap-3.5 mb-5">
              <div className={`shrink-0 w-11 h-11 rounded-lg ${p.bg} grid place-items-center`}>{p.icon}</div>
              <div>
                <p className="font-semibold text-[17px] mb-1">{p.title}</p>
                <p className="type-support text-dim leading-relaxed">{p.body}</p>
              </div>
            </div>
          ))}

          <button
            type="button"
            onClick={() => setAgreed((v) => !v)}
            aria-pressed={agreed}
            className={`w-full text-left rounded-xl border p-4 flex gap-3 items-start transition-colors ${
              agreed ? "border-action bg-accent" : "border-line2 hover:bg-panel"
            }`}
          >
            <span
              className={`w-5 h-5 rounded-sm grid place-items-center shrink-0 mt-px ${
                agreed ? "bg-action text-action-fg" : "border border-line2"
              }`}
            >
              {agreed && (
                <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
                  <path d="M2.5 6.3l2.3 2.3L9.5 4" stroke="currentColor" strokeWidth="2" fill="none" strokeLinecap="round" />
                </svg>
              )}
            </span>
            <p className="type-support text-dim leading-relaxed">
              I understand Karma AI helps my clinician prepare and does not give me a diagnosis.
            </p>
          </button>
        </div>

        <button
          onClick={continueAfterConsent}
          disabled={!agreed}
          className="pill pill-primary w-full mt-8 disabled:opacity-40"
        >
          Continue to home
        </button>
      </div>
    </PatientShell>
  );
}
