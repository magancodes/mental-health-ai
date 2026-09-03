import Link from "next/link";
import { record } from "@/lib/data";

export default function PatientRail({ patient, filters }) {
  return (
    <div>
      <div className="pb-4 border-b border-line mb-2">
        <p className="font-serif text-[27px] leading-none mb-2">{patient.name}</p>
        <p className="font-mono text-[10px] tracking-[0.08em] text-faint mb-3">
          {patient.age} {patient.sex} / MRN {patient.mrn} / {patient.language}
        </p>
        <p className="text-xs text-dim leading-relaxed">{patient.intakeNote}</p>
      </div>

      {filters}

      <p className="eyebrow px-2 mt-5 mb-2 text-[9.5px] tracking-[0.16em] text-faint">History</p>
      {patient.history.length ? (
        patient.history.map((h) => (
          <div key={h} className="flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[13px] text-dim">
            <span className="w-1.5 h-1.5 rounded-full bg-faint shrink-0" />
            {h}
          </div>
        ))
      ) : (
        <p className="px-2.5 text-xs text-faint">No previous intakes.</p>
      )}

      <Link
        href="/doctor/caseload"
        className="block mt-6 px-2.5 text-[13px] text-dim hover:text-fg"
      >
        Back to caseload
      </Link>
    </div>
  );
}
