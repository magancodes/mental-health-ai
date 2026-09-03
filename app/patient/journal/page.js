import Link from "next/link";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import Tag from "@/components/Tag";

const entries = [
  { m: "SEP", d: "02", topic: "Sleep, energy and appetite", time: "18:04" },
  { m: "AUG", d: "30", topic: "How you have been feeling", time: "11:20" },
];

export default function JournalPage() {
  return (
    <PatientShell>
      <PatientBar left="Journal" leftHref="/patient/journal" muted={false} />
      <div className="px-5">
        <h1 className="font-serif text-[40px] leading-none mt-1 mb-5">Journal</h1>
      </div>

      <div className="flex-1 overflow-y-auto px-5 pb-6">
        {entries.map((e) => (
          <div key={e.d} className="flex gap-3.5 mb-3.5">
            <div className="shrink-0 w-11 text-center relative">
              <p className="font-mono text-[10px] text-faint tracking-[0.1em]">{e.m}</p>
              <p className="font-serif text-2xl leading-tight">{e.d}</p>
              <span className="absolute left-1/2 top-14 bottom-[-14px] w-px bg-line -translate-x-1/2" />
            </div>
            <div className="flex-1 grid grid-cols-[1.4fr_1fr] gap-2.5">
              <div className="rounded-card bg-panel p-3.5">
                <p className="eyebrow mb-2">What we covered</p>
                <p className="text-base leading-tight">{e.topic}</p>
              </div>
              <div className="rounded-card bg-panel p-3.5">
                <p className="eyebrow mb-2.5">Time</p>
                <p className="font-serif text-2xl leading-none mb-2">{e.time}</p>
                <Tag tone="lime">Finished</Tag>
              </div>
            </div>
          </div>
        ))}

        <div className="flex gap-3.5">
          <div className="shrink-0 w-11 text-center">
            <p className="font-mono text-[10px] text-faint tracking-[0.1em]">AUG</p>
            <p className="font-serif text-2xl leading-tight">28</p>
          </div>
          <div className="flex-1 rounded-card bg-purple text-white p-4 relative overflow-hidden">
            <svg width="90" height="90" viewBox="0 0 90 90" className="absolute -right-3 -bottom-4 opacity-85" aria-hidden="true">
              <circle cx="45" cy="45" r="30" fill="#DCF35A" />
              <path d="M45 15a30 30 0 0 1 0 60z" fill="#F2A3D6" />
            </svg>
            <p className="font-mono text-[9.5px] tracking-[0.14em] uppercase opacity-70 mb-2">Next appointment</p>
            <p className="font-serif text-[26px] leading-tight max-w-[12ch]">Thursday, 4:30 pm with Dr. Ghosh</p>
          </div>
        </div>
      </div>

      <div className="px-5 pb-6 shrink-0">
        <Link href="/patient/session">
          <button className="pill pill-lime w-full">Continue my intake</button>
        </Link>
      </div>
    </PatientShell>
  );
}
