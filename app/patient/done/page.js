"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import PatientShell from "@/components/PatientShell";
import DemyCompanion from "@/components/DemyCompanion";
import { demyDoneSpeech } from "@/lib/demyCompanion";
import { activeSession, storedUser } from "@/lib/api";

function clock(seconds) {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export default function DonePage() {
  const [stats, setStats] = useState({ answers: null, secs: null });
  const [name, setName] = useState(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const answers = Number(params.get("answers"));
    const secs = Number(params.get("secs"));
    setStats({
      answers: Number.isFinite(answers) && answers > 0 ? answers : null,
      secs: Number.isFinite(secs) && secs > 0 ? secs : null,
    });
    setName(storedUser.get()?.name || null);
    activeSession.clear();
  }, []);

  return (
    <PatientShell className="bg-mint">
      <div className="flex-1 flex flex-col justify-between px-5 pt-6 pb-8 bg-mint text-[#0A2019]">
        <div>
          <DemyCompanion speech={demyDoneSpeech(name)} mood="cheer" className="mb-5" />
          <div className="text-center">
            <p className="font-mono text-[9px] tracking-[0.18em] uppercase text-[#0A2019]/55">
              Intake complete
            </p>
            <h1 className="font-serif text-[32px] leading-[1.05] mt-3">
              Your clinician has what they need before you meet.
            </h1>
          </div>
        </div>

        <div className="grid place-items-center py-4">
          <svg viewBox="0 0 240 240" className="w-full max-w-[240px]" aria-hidden="true">
            <circle cx="120" cy="120" r="92" fill="rgba(10,32,25,.07)" />
            <path d="M120 28a92 92 0 1 1-65 157l30-30a50 50 0 1 0 35-85z" fill="#DCF35A" />
            <circle cx="120" cy="120" r="34" fill="#D6EFE1" />
            <circle cx="152" cy="66" r="20" fill="#0A2019" />
            <circle cx="152" cy="66" r="8" fill="#DCF35A" />
          </svg>
        </div>

        <div>
          <div className="grid grid-cols-2 gap-2.5 mb-4">
            <div className="bg-[#0A2019]/[0.07] rounded-[18px] p-3.5">
              <p className="font-mono text-[9px] tracking-[0.14em] uppercase text-[#0A2019]/55 mb-1.5">
                Answered
              </p>
              <p className="font-serif text-[31.5px] leading-none tabular-nums">
                {stats.answers ?? "—"}
              </p>
            </div>
            <div className="bg-[#0A2019]/[0.07] rounded-[18px] p-3.5">
              <p className="font-mono text-[9px] tracking-[0.14em] uppercase text-[#0A2019]/55 mb-1.5">
                Time
              </p>
              <p className="font-serif text-[31.5px] leading-none tabular-nums">
                {stats.secs != null ? clock(stats.secs) : "—"}
              </p>
            </div>
          </div>

          <p className="text-[11px] text-[#0A2019]/60 leading-relaxed mb-4">
            This isn’t a diagnosis — just notes for your clinician, so you don’t walk into the
            appointment alone.
          </p>

          <Link href="/patient/home" className="block">
            <button type="button" className="pill w-full bg-[#0A2019] text-mint hover:bg-[#0d2a22]">
              Back home with Demy
            </button>
          </Link>
        </div>
      </div>
    </PatientShell>
  );
}
