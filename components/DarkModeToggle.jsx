"use client";

import { useThemeOptional } from "./ThemeProvider";

function SunIcon({ className = "" }) {
  return (
    <svg
      className={className}
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2.2M12 19.8V22M4.2 4.2l1.6 1.6M18.2 18.2l1.6 1.6M2 12h2.2M19.8 12H22M4.2 19.8l1.6-1.6M18.2 5.8l1.6-1.6" />
    </svg>
  );
}

function MoonIcon({ className = "" }) {
  return (
    <svg
      className={className}
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M20.5 14.3A8.2 8.2 0 0 1 9.7 3.5 8.5 8.5 0 1 0 20.5 14.3z" />
    </svg>
  );
}

/**
 * @param {"patient"|"clinician"} variant
 * @param {"icon"|"chip"} size
 */
export default function DarkModeToggle({
  variant = "patient",
  size = "icon",
  className = "",
}) {
  const theme = useThemeOptional();
  if (!theme) return null;

  const { mode, toggle, ready } = theme;
  const isDark = mode === "dark";
  const label = isDark ? "Switch to light mode" : "Switch to dark mode";

  const base =
    variant === "clinician"
      ? "border border-line bg-raised text-dim hover:text-fg hover:bg-accent"
      : "border border-line bg-panel/80 text-dim hover:text-fg hover:bg-panel shadow-sm backdrop-blur-sm";

  const dims =
    size === "chip"
      ? "h-9 px-3 gap-2 rounded-full text-[12px] font-medium"
      : variant === "clinician"
        ? "h-8 w-8 rounded-md"
        : "h-10 w-10 rounded-full";

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      title={label}
      aria-pressed={isDark}
      disabled={!ready}
      className={`inline-flex items-center justify-center transition-colors disabled:opacity-50 ${base} ${dims} ${className}`}
    >
      {isDark ? <SunIcon /> : <MoonIcon />}
      {size === "chip" ? <span>{isDark ? "Light" : "Dark"}</span> : null}
    </button>
  );
}
