import Link from "next/link";
import Mark from "@/components/Mark";
import PatientShell from "@/components/PatientShell";

export default function RoleSelect() {
  return (
    <PatientShell>
      <div className="flex-1 flex flex-col justify-between px-5 pt-10 pb-8">
        <div>
          <Mark size={34} />
          <p className="eyebrow mt-5">Karma AI</p>
          <h1 className="font-serif text-[42.5px] leading-[1.02] mt-2.5">
            Who is
            <br />
            signing in?
          </h1>
          <p className="text-[12px] text-dim leading-relaxed mt-3.5 max-w-[26ch]">
            Good Karma Mental Health, Kolkata. Your answers stay with your doctor.
          </p>
        </div>

        <div className="mt-10">
          <Link href="/patient/login" className="block">
            <div className="relative overflow-hidden rounded-card bg-lime text-ink p-5 mb-3">
              <svg width="120" height="120" viewBox="0 0 120 120" className="absolute -right-4 -bottom-6" aria-hidden="true">
                <circle cx="60" cy="60" r="42" fill="#0A0A0B" opacity=".07" />
                <path d="M18 60a42 42 0 0 1 42-42v42z" fill="#6B3DF5" />
                <circle cx="82" cy="38" r="15" fill="#F2A3D6" />
              </svg>
              <p className="font-mono text-[9px] tracking-[0.16em] uppercase opacity-60">Patient</p>
              <p className="font-serif text-[27.5px] leading-[1.05] mt-2 max-w-[9ch]">I am here for myself</p>
            </div>
          </Link>

          <Link href="/doctor/login" className="block">
            <div className="relative overflow-hidden rounded-card bg-panel border border-line p-5">
              <svg width="110" height="110" viewBox="0 0 110 110" className="absolute -right-3 -bottom-5" aria-hidden="true">
                <rect x="20" y="20" width="70" height="70" rx="10" fill="#6B3DF5" opacity=".9" />
                <rect x="42" y="42" width="26" height="26" rx="4" fill="#2ED7A2" />
              </svg>
              <p className="font-mono text-[9px] tracking-[0.16em] uppercase text-faint">Clinician</p>
              <p className="font-serif text-[27.5px] leading-[1.05] mt-2 max-w-[9ch] text-fg">I am a doctor</p>
            </div>
          </Link>

          <p className="text-[11px] text-dim text-center leading-relaxed mt-5">
            Karma AI prepares evidence for your doctor.
            <br />
            It does not diagnose or prescribe.
          </p>
          <p className="text-[11px] text-center mt-3">
            <Link href="/evaluation" className="text-lime underline-offset-2 hover:underline">
              Project evaluation →
            </Link>
          </p>
        </div>
      </div>
    </PatientShell>
  );
}
