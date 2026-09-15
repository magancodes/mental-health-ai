import Link from "next/link";
import { identityParts } from "@/lib/doctorFormat";

export default function PatientRail({ patient, filters }) {
  const parts = identityParts(patient);
  const coverage = Number(patient?.coverage_pct ?? 0);

  return (
    <div>
      <div className="pb-4 border-b border-line mb-2">
        <p className="font-serif text-[25px] leading-none mb-2">{patient?.name || "Loading intake"}</p>
        <p className="font-mono text-[9px] tracking-[0.08em] text-faint mb-3">
          {parts.length ? parts.join(" / ") : "no identity recorded"}
        </p>

        {patient && (
          <>
            <div className="flex items-center gap-2.5 mb-2.5">
              <span className="font-mono text-[9px] text-faint w-[52px] shrink-0">coverage</span>
              <span className="flex-1 h-1.5 rounded bg-panel3 overflow-hidden">
                <span
                  className={`block h-full rounded ${patient.complete ? "bg-green" : "bg-lime"}`}
                  style={{ width: `${Math.max(0, Math.min(100, coverage))}%` }}
                />
              </span>
              <span className="font-mono text-[9px] text-dim shrink-0">{Math.round(coverage)}%</span>
            </div>
            <p className="text-xs text-dim leading-relaxed">
              {patient.intakeNote || "No intake notes recorded yet."}
            </p>
          </>
        )}
      </div>

      {filters}

      <p className="eyebrow px-2 mt-5 mb-2 text-[9px] tracking-[0.16em] text-faint">
        Calls{patient?.call_count ? ` · ${patient.call_count}` : ""}
      </p>
      {(patient?.calls || patient?.notes || patient?.history || []).length ? (
        (patient.calls || patient.notes || patient.history).map((h, i) => {
          const row = typeof h === "string" ? { title: h, note: "" } : h || {};
          const title =
            row.title ||
            (row.when
              ? new Date(row.when * 1000).toLocaleDateString(undefined, {
                  day: "numeric",
                  month: "short",
                  year: "numeric",
                })
              : "Call");
          const href = row.session_id ? `/doctor/patient/${row.session_id}` : null;
          const inner = (
            <>
              <div className="flex items-center gap-2.5 text-[12px] text-dim">
                <span className="w-1.5 h-1.5 rounded-full bg-faint shrink-0" />
                {title}
              </div>
              {row.note ? <p className="text-[11px] text-faint leading-relaxed mt-1 pl-4">{row.note}</p> : null}
            </>
          );
          return href ? (
            <Link key={row.session_id || `h-${i}`} href={href} className="block px-2.5 py-2 rounded-lg hover:bg-panel2">
              {inner}
            </Link>
          ) : (
            <div key={row.session_id || `h-${i}`} className="px-2.5 py-2 rounded-lg">
              {inner}
            </div>
          );
        })
      ) : (
        <p className="px-2.5 text-xs text-faint">No previous calls.</p>
      )}

      <Link
        href="/doctor/caseload"
        className="block mt-6 px-2.5 text-[12px] text-dim hover:text-fg"
      >
        Back to caseload
      </Link>
    </div>
  );
}
