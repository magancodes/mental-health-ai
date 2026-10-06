import Link from "next/link";
import { identityParts } from "@/lib/doctorFormat";

export default function PatientRail({ patient }) {
  const parts = identityParts(patient);
  const coverage = Number(patient?.coverage_pct ?? 0);

  return (
    <div>
      <p className="font-serif text-[25px] leading-none mb-2">{patient?.name || "Loading intake"}</p>
      <p className="font-mono text-[9px] tracking-[0.08em] text-faint mb-4">
        {parts.length ? parts.join(" / ") : "no identity recorded"}
      </p>

      {patient && (
        <div className="flex items-center gap-2.5 mb-6">
          <span className="font-mono text-[9px] text-faint w-[52px] shrink-0">coverage</span>
          <span className="flex-1 h-1.5 rounded bg-panel3 overflow-hidden">
            <span
              className={`block h-full rounded ${patient.complete ? "bg-green" : "bg-lime"}`}
              style={{ width: `${Math.max(0, Math.min(100, coverage))}%` }}
            />
          </span>
          <span className="font-mono text-[9px] text-dim shrink-0">{Math.round(coverage)}%</span>
        </div>
      )}

      <Link href="/doctor/caseload" className="block text-[12px] text-dim hover:text-fg">
        Back to patients
      </Link>
    </div>
  );
}
