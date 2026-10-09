const tones = {
  info: "border-line bg-panel",
  success: "border-[color:var(--color-success)] bg-[color:var(--color-success-bg)]",
  warning: "border-[color:var(--color-warning)] bg-[color:var(--color-warning-bg)]",
  danger: "border-[color:var(--color-danger)] bg-[color:var(--color-danger-bg)]",
};

export default function Banner({ tone = "info", title, children, className = "", role = "status" }) {
  return (
    <div
      role={role}
      className={`rounded-lg border px-4 py-3 ${tones[tone] || tones.info} ${className}`}
    >
      {title ? <p className="text-[15px] font-semibold mb-1">{title}</p> : null}
      <div className="type-support text-dim">{children}</div>
    </div>
  );
}
