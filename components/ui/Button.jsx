const variants = {
  primary: "pill pill-primary",
  secondary: "pill pill-secondary",
  ghost: "pill pill-ghost",
  danger: "pill pill-danger",
  dark: "pill pill-dark",
};

export default function Button({
  variant = "primary",
  size = "md",
  loading = false,
  disabled = false,
  type = "button",
  className = "",
  children,
  ...props
}) {
  const busy = Boolean(loading);
  return (
    <button
      type={type}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      className={`${variants[variant] || variants.primary} ${size === "sm" ? "pill-sm" : ""} ${className}`}
      {...props}
    >
      {busy ? (
        <>
          <span className="sr-only">Loading</span>
          <span aria-hidden="true">{children}</span>
        </>
      ) : (
        children
      )}
    </button>
  );
}
