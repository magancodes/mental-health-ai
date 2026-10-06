"use client";

import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import { activeSession } from "@/lib/api";

const SAFETY_ACK = "karma_safety_ack";

export default function SafetyPage() {
  const router = useRouter();

  function continueChat() {
    const id = activeSession.get();
    if (id) {
      try {
        sessionStorage.setItem(SAFETY_ACK, id);
      } catch {
        /* ignore */
      }
    }
    router.push("/patient/session");
  }

  return (
    <PatientShell className="bg-alarmink">
      <div className="flex-1 flex flex-col justify-between px-5 pt-12 pb-8 bg-alarmink">
        <div>
          <svg width="44" height="44" viewBox="0 0 44 44" aria-hidden="true">
            <circle cx="22" cy="22" r="22" fill="#FF5A45" />
            <path d="M22 12v13M22 29.5v.5" stroke="#1A0F0D" strokeWidth="3.4" strokeLinecap="round" />
          </svg>
          <h1 className="font-serif text-[37px] leading-[1.06] mt-6 mb-3">
            Let us stop the
            <br />
            questions here.
          </h1>
          <p className="text-[14px] leading-relaxed text-fg/80">
            What you just told me matters more than finishing this session. It is flagged at the top
            of your clinician&rsquo;s list, and someone from the clinic will call you.
          </p>
        </div>

        <div className="mt-8">
          <div className="rounded-card bg-white/[0.06] p-4 mb-3">
            <p className="eyebrow mb-1.5">Right now, in India</p>
            <p className="font-serif text-[29.5px] leading-tight">Tele MANAS 14416</p>
            <p className="text-[11px] text-dim mt-1">Free, 24 hours, available in many languages.</p>
          </div>

          <a href="tel:14416" className="block mb-2.5">
            <button className="pill w-full bg-white text-ink hover:bg-white/90">Call 14416 now</button>
          </a>
          <button type="button" onClick={continueChat} className="pill pill-ghost w-full">
            I am sure I want to continue
          </button>

          <p className="text-[11px] text-center text-fg/50 leading-relaxed mt-4">
            Your chat and progress stay saved. You can pick up the evaluation where you left off.
          </p>
        </div>
      </div>
    </PatientShell>
  );
}
