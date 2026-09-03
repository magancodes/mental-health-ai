import Link from "next/link";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";

const promises = [
  {
    bg: "bg-purple",
    title: "Only your doctor reads this",
    body: "Dr. Ranjan Ghosh sees your answers before your appointment. Nobody else does.",
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
        <rect x="4" y="8" width="12" height="9" rx="2" fill="#fff" />
        <path d="M7 8V6a3 3 0 0 1 6 0v2" stroke="#fff" strokeWidth="1.8" />
      </svg>
    ),
  },
  {
    bg: "bg-lime",
    title: "Around 15 minutes, in pieces",
    body: "Stop whenever you want. We pick up where you left off and never ask the same thing twice.",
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
    body: "Tell Karma at any point and we will stop the questions and get a person to you.",
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
        <path d="M10 3v9M10 15.5v.5" stroke="#0A0A0B" strokeWidth="2.2" strokeLinecap="round" />
      </svg>
    ),
  },
];

export default function ConsentPage() {
  return (
    <PatientShell>
      <PatientBar left="Back" leftHref="/patient/language" />
      <div className="flex-1 flex flex-col justify-between px-5 pb-8">
        <div>
          <h1 className="font-serif text-[40px] leading-[1.05] mt-1 mb-6">
            Before we start,
            <br />
            three things.
          </h1>

          {promises.map((p) => (
            <div key={p.title} className="flex gap-3.5 mb-5">
              <div className={`shrink-0 w-11 h-11 rounded-2xl ${p.bg} grid place-items-center`}>{p.icon}</div>
              <div>
                <p className="font-semibold text-[15px] mb-1">{p.title}</p>
                <p className="text-[13px] text-dim leading-relaxed">{p.body}</p>
              </div>
            </div>
          ))}

          <div className="rounded-card border border-line p-3.5 flex gap-3 items-start">
            <span className="w-5 h-5 rounded-md bg-lime grid place-items-center shrink-0 mt-px">
              <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
                <path d="M2.5 6.3l2.3 2.3L9.5 4" stroke="#0A0A0B" strokeWidth="2" fill="none" strokeLinecap="round" />
              </svg>
            </span>
            <p className="text-[13px] text-dim leading-relaxed">
              I understand Karma AI helps my doctor prepare and does not give me a diagnosis.
            </p>
          </div>
        </div>

        <Link href="/patient/session" className="block mt-8">
          <button className="pill pill-lime w-full">Start my session</button>
        </Link>
      </div>
    </PatientShell>
  );
}
