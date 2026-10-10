const tones = {
  green: "bg-[color:var(--color-success-bg)] text-[color:var(--color-success)]",
  lime: "bg-accent text-fg border border-line",
  red: "bg-[color:var(--color-danger-bg)] text-[color:var(--color-danger)]",
  amber: "bg-[color:var(--color-warning-bg)] text-[color:var(--color-warning)]",
  grey: "bg-panel2 text-dim border border-line",
  purple: "bg-purple/[0.18] text-purples",
};

export default function Tag({ tone = "grey", children, className = "", icon = null }) {
  return (
    <span className={`tag chip-status ${tones[tone] || tones.grey} ${className}`}>
      {icon ? <span aria-hidden="true">{icon}</span> : null}
      {children}
    </span>
  );
}

export function QRef({ children }) {
  return <span className="qref">{children}</span>;
}

export function RefRow({ refs = [] }) {
  if (!refs.length) return null;
  return (
    <div className="flex flex-wrap gap-1 mt-2">
      {refs.map((r) => (
        <QRef key={r}>{r}</QRef>
      ))}
    </div>
  );
}
