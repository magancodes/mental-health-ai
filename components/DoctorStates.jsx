import Tag from "./Tag";

/** Panel-shaped placeholder while a fetch is in flight. */
export function PanelSkeleton({ lines = 3, className = "" }) {
  return (
    <div className={`panelc ${className}`} aria-busy="true">
      <span className="block h-2.5 w-24 rounded bg-panel3 mb-3.5" />
      {Array.from({ length: lines }).map((_, i) => (
        <span
          key={i}
          className="block h-2.5 rounded bg-panel2 mb-2 last:mb-0"
          style={{ width: `${92 - i * 13}%` }}
        />
      ))}
    </div>
  );
}

/**
 * An honest empty panel. Never render a blank box â€” say what is missing and why
 * the record does not have it.
 */
export function EmptyNote({ label = "Nothing here yet", children, className = "" }) {
  return (
    <div className={`panelc border-dashed ${className}`}>
      <p className="eyebrow mb-1.5">{label}</p>
      <p className="text-[11px] text-dim leading-relaxed">{children}</p>
    </div>
  );
}

/** Shown when build_clinical_record fell back to the raw answers. */
export function DegradedNotice({ reason, className = "" }) {
  return (
    <div
      className={`panelc border-caution/40 bg-caution/[0.06] flex flex-wrap items-start gap-3 ${className}`}
    >
      <Tag tone="amber">Formulation unavailable</Tag>
      <div className="flex-1 min-w-[220px]">
        <p className="text-[11.5px] leading-relaxed">
          Karma could not build a formulation for this intake, so the raw answers are all that is
          available. Read the Transcript tab and treat every other tab as empty rather than negative.
        </p>
        {reason ? <p className="text-[10px] text-faint mt-1.5 font-mono">{reason}</p> : null}
      </div>
    </div>
  );
}

/** Fetch failure with a retry, in the console's own visual language. */
export function ErrorPanel({ message, onRetry, className = "" }) {
  return (
    <div
      className={`panelc border-alarm/40 bg-alarm/[0.05] flex flex-wrap items-center gap-3.5 ${className}`}
    >
      <div className="flex-1 min-w-[220px]">
        <p className="text-[12px] font-semibold mb-1">Could not load this from Karma</p>
        <p className="text-[11px] text-dim leading-relaxed">{message || "The request failed."}</p>
      </div>
      {onRetry ? (
        <button onClick={onRetry} className="pill pill-ghost pill-sm">
          Try again
        </button>
      ) : null}
    </div>
  );
}

/** Actions with no backend yet must say so rather than pretend they saved. */
export function NotPersistedNotice({ children, className = "" }) {
  return (
    <div className={`rounded-xl border border-caution/35 bg-caution/[0.06] px-4 py-3 ${className}`}>
      <p className="text-[11.5px] text-caution leading-relaxed">
        Not yet persisted â€” Supabase next. {children}
      </p>
    </div>
  );
}
