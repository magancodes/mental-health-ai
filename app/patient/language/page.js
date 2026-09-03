"use client";

import { useState } from "react";
import Link from "next/link";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import { languages } from "@/lib/data";

export default function LanguagePage() {
  const [picked, setPicked] = useState("English");

  return (
    <PatientShell>
      <PatientBar left="Back" leftHref="/" />
      <div className="flex-1 flex flex-col justify-between px-5 pb-8">
        <div>
          <h1 className="font-serif text-[42px] leading-[1.05] mt-2">
            Which language
            <br />
            feels easiest?
          </h1>
          <p className="text-[13px] text-dim mt-2 mb-6">You can change this at any time.</p>

          <div className="grid grid-cols-2 gap-3">
            {languages.map((l) => {
              const on = picked === l.label;
              return (
                <button
                  key={l.label}
                  disabled={!l.ready}
                  onClick={() => setPicked(l.label)}
                  className={`h-24 rounded-card p-4 flex flex-col justify-end text-left transition-colors ${
                    on ? "bg-cream text-ink" : "bg-panel border border-line text-fg"
                  } ${!l.ready ? "opacity-45" : ""}`}
                >
                  <span className="text-2xl font-serif">{l.label}</span>
                  {!l.ready && <span className="font-mono text-[10px] text-faint mt-1">Soon</span>}
                </button>
              );
            })}
          </div>
        </div>

        <Link href="/patient/consent" className="block mt-8">
          <button className="pill pill-lime w-full">Continue</button>
        </Link>
      </div>
    </PatientShell>
  );
}
