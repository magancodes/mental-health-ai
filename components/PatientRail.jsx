import Link from "next/link";
import { formatStamp, identityParts } from "@/lib/doctorFormat";

export default function PatientRail({ patient, sessionId }) {
  const parts = identityParts(patient);
  const coverage = Number(patient?.coverage_pct ?? 0);
  const calls = [...(patient?.calls || patient?.notes || [])].sort(
    (a, b) => (b.when || 0) - (a.when || 0)
  );

  return (
    <div className="flex flex-col h-full min-h-0">
      <div className="mb-6">
        <p className="text-[11px] font-medium uppercase tracking-[0.06em] text-[color:var(--color-sidebar-muted)] mb-2">
          Patient
        </p>
        <p className="text-[20px] font-semibold leading-tight text-[color:var(--color-sidebar-text)] mb-2">
          {patient?.name || "Loading intake"}
        </p>
        <p className="font-mono text-[12px] text-[color:var(--color-sidebar-muted)] leading-relaxed">
          {parts.length ? parts.join(" · ") : "No identity recorded"}
        </p>
      </div>

      {patient && (
        <div className="mb-6">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[12px] text-[color:var(--color-sidebar-muted)]">Coverage</span>
            <span className="font-mono text-[12px] text-[color:var(--color-sidebar-text)]">
              {Math.round(coverage)}%
            </span>
          </div>
          <span
            className="block h-1.5 rounded-full overflow-hidden"
            style={{ background: "rgba(237,244,244,0.12)" }}
            role="progressbar"
            aria-valuenow={Math.round(coverage)}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Intake coverage"
          >
            <span
              className="block h-full rounded-full"
              style={{
                width: `${Math.max(0, Math.min(100, coverage))}%`,
                background: patient.complete ? "#94E1B5" : "#137D74",
              }}
            />
          </span>
        </div>
      )}

      {calls.length > 0 && (
        <div className="mb-6 flex-1">
          <p className="text-[11px] font-medium uppercase tracking-[0.06em] text-[color:var(--color-sidebar-muted)] mb-2.5">
            Intakes
          </p>
          <div className="flex flex-col gap-1">
            {calls.map((c) => {
              const sid = c.session_id;
              const active = sid === sessionId;
              const when = formatStamp(c.when) || c.title || "Undated";
              const label =
                c.impression || (c.complete ? "Finished intake" : "In progress");
              return (
                <Link
                  key={sid}
                  href={`/doctor/patient/${sid}`}
                  className="block rounded-md px-3 py-2.5 transition-colors"
                  style={{
                    background: active ? "var(--color-sidebar-active)" : "transparent",
                    boxShadow: active ? "inset 2px 0 0 #137D74" : "none",
                  }}
                >
                  <p className="font-mono text-[11px] text-[color:var(--color-sidebar-muted)] mb-1">
                    {when}
                    {active ? " · viewing" : ""}
                  </p>
                  <p
                    className="text-[13px] leading-snug"
                    style={{
                      color: active
                        ? "var(--color-sidebar-text)"
                        : "var(--color-sidebar-muted)",
                    }}
                  >
                    {label}
                  </p>
                </Link>
              );
            })}
          </div>
        </div>
      )}

      <Link
        href="/doctor/caseload"
        className="mt-auto pt-4 text-[13px] text-[color:var(--color-sidebar-muted)] hover:text-[color:var(--color-sidebar-text)]"
      >
        ← Back to caseload
      </Link>
    </div>
  );
}
