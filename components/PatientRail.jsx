import Link from "next/link";
import { formatStamp, identityParts } from "@/lib/doctorFormat";

export default function PatientRail({ patient, sessionId }) {
  const parts = identityParts(patient);
  const coverage = Number(patient?.coverage_pct ?? 0);
  const calls = [...(patient?.calls || patient?.notes || [])].sort(
    (a, b) => (b.when || 0) - (a.when || 0)
  );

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

      {calls.length > 0 && (
        <div className="mb-6">
          <p className="eyebrow mb-2.5">Intakes</p>
          <div className="flex flex-col gap-1.5">
            {calls.map((c) => {
              const sid = c.session_id;
              const active = sid === sessionId;
              const when = formatStamp(c.when) || c.title || "Undated";
              const label =
                c.impression ||
                (c.complete ? "Finished intake" : "In progress");
              return (
                <Link
                  key={sid}
                  href={`/doctor/patient/${sid}`}
                  className={`block rounded-card px-3 py-2.5 border transition-colors ${
                    active
                      ? "border-lime/40 bg-lime/[0.08]"
                      : "border-line bg-panel2 hover:bg-black/[0.03]"
                  }`}
                >
                  <p className="font-mono text-[9px] tracking-[0.08em] text-faint mb-1">
                    {when}
                    {active ? " · viewing" : ""}
                  </p>
                  <p className={`text-[12px] leading-snug ${active ? "text-fg" : "text-dim"}`}>
                    {label}
                  </p>
                </Link>
              );
            })}
          </div>
        </div>
      )}

      <Link href="/doctor/caseload" className="block text-[12px] text-dim hover:text-fg">
        Back to patients
      </Link>
    </div>
  );
}
