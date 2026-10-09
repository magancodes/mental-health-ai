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
 * An honest empty panel. Never render a blank box — say what is missing and why
 * the record does not have it.
 */
export function EmptyNote({ label = "Nothing here yet", children, className = "" }) {
  return (
    <div className={`clinician-surface border-dashed p-5 ${className}`}>
      <p className="text-sm font-semibold mb-1.5">{label}</p>
      <p className="text-[14px] text-dim leading-relaxed">{children}</p>
    </div>
  );
}

/** Shown when build_clinical_record fell back to the raw answers. */
export function DegradedNotice({ reason, className = "" }) {
  return (
    <div
      className={`panelc border-[color:var(--color-warning)] bg-[color:var(--color-warning-bg)] flex flex-wrap items-start gap-3 ${className}`}
    >
      <Tag tone="amber">Formulation unavailable</Tag>
      <div className="flex-1 min-w-[220px]">
        <p className="type-support leading-relaxed">
          Karma could not build a formulation for this intake, so the raw answers are all that is
          available. Read the Transcript tab and treat every other tab as empty rather than negative.
        </p>
        {reason ? <p className="type-meta mt-1.5 font-mono">{reason}</p> : null}
      </div>
    </div>
  );
}

/** Fetch failure with a retry, in the console's own visual language. */
export function ErrorPanel({ message, onRetry, className = "" }) {
  return (
    <div
      role="alert"
      className={`panelc border-[color:var(--color-danger)] bg-[color:var(--color-danger-bg)] flex flex-wrap items-center gap-3.5 ${className}`}
    >
      <div className="flex-1 min-w-[220px]">
        <p className="text-sm font-semibold mb-1">Could not load this from Karma</p>
        <p className="type-support text-dim leading-relaxed">{message || "The request failed."}</p>
      </div>
      {onRetry ? (
        <button onClick={onRetry} className="pill pill-secondary pill-sm">
          Try again
        </button>
      ) : null}
    </div>
  );
}

/** Actions with no backend yet must say so rather than pretend they saved. */
export function NotPersistedNotice({ children, className = "" }) {
  return (
    <div className={`rounded-lg border border-[color:var(--color-warning)] bg-[color:var(--color-warning-bg)] px-4 py-3 ${className}`}>
      <p className="type-support text-[color:var(--color-warning)] leading-relaxed">
        Not yet persisted — Supabase next. {children}
      </p>
    </div>
  );
}
