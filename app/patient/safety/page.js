"use client";

import { useEffect } from "react";
import Link from "next/link";
import PatientShell from "@/components/PatientShell";
import Demy from "@/components/Demy";
import { activeSession } from "@/lib/api";

const SAFETY_ACK = "karma_safety_ack";

export default function SafetyPage() {
  useEffect(() => {
    const id = activeSession.get();
    if (!id) return;
    try {
      sessionStorage.setItem(SAFETY_ACK, id);
    } catch {
      /* ignore */
    }
  }, []);

  return (
    <PatientShell>
      <div
        className="flex-1 flex flex-col min-h-0"
        style={{
          background:
            "radial-gradient(120% 80% at 50% 0%, #F8E6D4 0%, #F3EBE0 45%, #EFE4D6 100%)",
        }}
      >
        <div className="flex-1 overflow-y-auto px-5 pt-8 pb-4">
          <p className="font-gilroy text-[10px] uppercase tracking-[0.16em] text-clay font-semibold mb-4">
            A quiet pause
          </p>

          <div className="rounded-[28px] border border-clay/25 bg-[#FFF9F2] px-4 py-4 shadow-lift mb-6">
            <Demy
              mood="guide"
              size={68}
              speech="I’m right here with you. You don’t have to finish anything on this screen."
            />
          </div>

          <h1 className="font-serif text-[30px] leading-[1.08] text-fg mb-3">
            Let’s stop the questions here.
          </h1>
          <p className="font-gilroy text-[14px] leading-relaxed text-dim mb-7 max-w-[34ch]">
            What you shared has been flagged for your clinician. If you want to speak with someone
            now, Tele MANAS is available free, day or night.
          </p>

          <a
            href="tel:14416"
            className="block rounded-[24px] border border-clay/30 bg-panel px-5 py-5 mb-3 shadow-lift hover:border-clay/50 transition-colors"
          >
            <p className="font-gilroy text-[10px] uppercase tracking-[0.14em] text-dim mb-2">
              Right now · India
            </p>
            <p className="font-serif text-[28px] leading-none text-fg mb-1.5">Tele MANAS</p>
            <p className="font-gilroy text-[22px] font-semibold text-clay tabular-nums tracking-wide mb-2">
              14416
            </p>
            <p className="font-gilroy text-[12px] text-dim leading-relaxed">
              Free · 24 hours · many languages
            </p>
            <p className="font-gilroy text-[13px] font-semibold text-clay mt-3">
              Tap to call →
            </p>
          </a>
        </div>

        <div className="shrink-0 px-5 pb-8 pt-2 border-t border-line/50 bg-[#F3EBE0]/90 backdrop-blur-sm">
          <a href="tel:14416" className="block mb-3">
            <button type="button" className="pill pill-lime w-full h-12 shadow-soft">
              Call 14416
            </button>
          </a>
          <Link
            href="/patient/home"
            className="block text-center font-gilroy text-[12px] text-dim hover:text-fg"
          >
            Return home
          </Link>
        </div>
      </div>
    </PatientShell>
  );
}
