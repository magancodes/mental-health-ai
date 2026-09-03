import Link from "next/link";
import PatientShell from "@/components/PatientShell";

export default function DonePage() {
  return (
    <PatientShell className="bg-mint">
      <div className="flex-1 flex flex-col justify-between px-5 pt-6 pb-8 bg-mint text-[#0A2019]">
        <div className="text-center">
          <p className="font-mono text-[10px] tracking-[0.18em] uppercase text-[#0A2019]/55">Session 2 complete</p>
          <h1 className="font-serif text-[40px] leading-[1.05] mt-4">
            Dr. Ghosh has everything he needs for Thursday.
          </h1>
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
              <p className="font-mono text-[9.5px] tracking-[0.14em] uppercase text-[#0A2019]/55 mb-1.5">Answered</p>
              <p className="font-serif text-[34px] leading-none">47</p>
            </div>
            <div className="bg-[#0A2019]/[0.07] rounded-[18px] p-3.5">
              <p className="font-mono text-[9.5px] tracking-[0.14em] uppercase text-[#0A2019]/55 mb-1.5">Time</p>
              <p className="font-serif text-[34px] leading-none">18:04</p>
            </div>
          </div>
          <Link href="/patient/journal" className="block">
            <button className="pill w-full bg-[#0A2019] text-mint hover:bg-[#0d2a22]">See my journal</button>
          </Link>
        </div>
      </div>
    </PatientShell>
  );
}
