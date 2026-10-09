export default function Input({
  id,
  label,
  hint,
  error,
  as = "input",
  className = "",
  ...props
}) {
  const Comp = as === "textarea" ? "textarea" : "input";
  const describedBy = [hint ? `${id}-hint` : null, error ? `${id}-error` : null].filter(Boolean).join(" ") || undefined;

  return (
    <label className={`block ${className}`} htmlFor={id}>
      {label ? <span className="block type-meta font-medium text-fg mb-2">{label}</span> : null}
      <Comp
        id={id}
        className={`field ${as === "textarea" ? "py-3 min-h-[96px] resize-y" : ""}`}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        {...props}
      />
      {hint && !error ? (
        <span id={`${id}-hint`} className="block type-meta mt-1.5">
          {hint}
        </span>
      ) : null}
      {error ? (
        <span id={`${id}-error`} role="alert" className="block type-meta mt-1.5 text-[color:var(--color-danger)]">
          {error}
        </span>
      ) : null}
    </label>
  );
}
