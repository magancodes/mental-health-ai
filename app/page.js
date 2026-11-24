import Link from "next/link";
import Mark from "@/components/Mark";
import PatientShell from "@/components/PatientShell";

export default function RoleSelect() {
  return (
    <PatientShell>
      <div className="flex-1 flex flex-col justify-between px-6 pt-12 pb-9">
        <div>
          <div className="flex items-center gap-3">
            <Mark size={32} />
            <p className="font-gilroy text-[32px] font-semibold leading-none tracking-tight text-fg">Karma</p>
          </div>
          <h1 className="font-gilroy text-[36px] font-semibold leading-[1.08] mt-8 text-fg max-w-[14ch]">
            A quieter way to begin
          </h1>
          <p className="font-gilroy text-[14px] text-dim leading-relaxed mt-4 max-w-[30ch]">
            Good Karma Mental Health, Kolkata. Your answers stay with your doctor.
          </p>
        </div>

        <div className="mt-12 space-y-3">
          <Link
            href="/patient/login"
            className="group block rounded-[26px] bg-clay text-panel px-6 py-6 shadow-soft transition-transform active:scale-[0.99]"
          >
            <p className="font-gilroy text-[10px] tracking-[0.16em] uppercase opacity-75 font-semibold">Patient</p>
            <p className="font-gilroy text-[24px] font-semibold leading-[1.1] mt-2">I am here for myself</p>
            <p className="font-gilroy text-[12.5px] mt-2 opacity-80 leading-relaxed max-w-[28ch]">
              Start modular intake with Demy, your guide owl.
            </p>
            <span className="mt-4 inline-flex font-gilroy text-[12px] font-semibold opacity-90 group-hover:translate-x-0.5 transition-transform">
              Continue →
            </span>
          </Link>

          <Link
            href="/doctor/login"
            className="group block rounded-[26px] bg-panel border border-line px-6 py-6 shadow-lift transition-transform active:scale-[0.99]"
          >
            <p className="font-gilroy text-[10px] tracking-[0.16em] uppercase text-faint font-semibold">Clinician</p>
            <p className="font-gilroy text-[24px] font-semibold leading-[1.1] mt-2 text-fg">I am a doctor</p>
            <p className="font-gilroy text-[12.5px] mt-2 text-dim leading-relaxed max-w-[28ch]">
              Open the caseload and review prepared evidence.
            </p>
            <span className="mt-4 inline-flex font-gilroy text-[12px] font-semibold text-clay group-hover:translate-x-0.5 transition-transform">
              Continue →
            </span>
          </Link>

          <p className="font-gilroy text-[11px] text-dim text-center leading-relaxed pt-3">
            Karma prepares evidence for your doctor.
            <br />
            It does not diagnose or prescribe.
          </p>
          <p className="font-gilroy text-[11px] text-center space-x-3">
            <Link href="/evaluation" className="text-clay underline-offset-2 hover:underline">
              Project evaluation →
            </Link>
            <Link href="/research-plans" className="text-clay underline-offset-2 hover:underline">
              Research plans →
            </Link>
          </p>
        </div>
      </div>
    </PatientShell>
  );
}
