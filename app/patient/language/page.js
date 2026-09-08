"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import { LANGUAGES, DEFAULT_LANGUAGE } from "@/lib/languages";
import { lang } from "@/lib/api";

export default function LanguagePage() {
  const router = useRouter();
  const [picked, setPicked] = useState(DEFAULT_LANGUAGE);

  // Remember the last choice across sessions.
  useEffect(() => {
    const saved = lang.get();
    if (LANGUAGES.some((l) => l.code === saved)) setPicked(saved);
  }, []);

  function choose(code) {
    setPicked(code);
    lang.set(code);
  }

  function next() {
    lang.set(picked);
    router.push("/patient/consent");
  }

  return (
    <PatientShell>
      <PatientBar left="Back" leftHref="/" />
      <div className="flex-1 flex flex-col justify-between px-5 pb-8">
        <div>
          <h1 className="font-serif text-[38.5px] leading-[1.05] mt-2">
            Which language
            <br />
            feels easiest?
          </h1>
          <p className="text-[12px] text-dim mt-2 mb-6">You can change this at any time.</p>

          <div className="grid grid-cols-2 gap-3">
            {LANGUAGES.map((l) => {
              const on = picked === l.code;
              return (
                <button
                  key={l.code}
                  onClick={() => choose(l.code)}
                  aria-pressed={on}
                  className={`h-24 rounded-card p-4 flex flex-col justify-end text-left transition-colors ${
                    on ? "bg-cream text-ink" : "bg-panel border border-line text-fg hover:bg-panel2"
                  }`}
                >
                  <span className="text-2xl font-serif">{l.native}</span>
                  <span
                    className={`font-mono text-[9px] mt-1 ${on ? "text-ink/55" : "text-faint"}`}
                  >
                    {l.code}
                  </span>
                </button>
              );
            })}
          </div>

          <p className="text-[11px] text-faint leading-relaxed mt-5">
            Karma listens and speaks in all six. You can also mix in English mid-sentence â€” it is
            transcribed the way you actually said it.
          </p>
        </div>

        <button onClick={next} className="pill pill-lime w-full mt-8">
          Continue
        </button>
      </div>
    </PatientShell>
  );
}
