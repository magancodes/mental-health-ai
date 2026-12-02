/** Shared patient-facing module accents and helpers. */

export const MODULE_LOOK = {
  start: { tint: "#F7E0C8", ink: "#9A5A3A", icon: "✦" },
  mood_thoughts: { tint: "#F3D6D0", ink: "#9A4F4A", icon: "◎" },
  physical: { tint: "#D8E8DC", ink: "#3F6B52", icon: "○" },
  safety: { tint: "#F5D8CE", ink: "#A04A3A", icon: "♡" },
  daily: { tint: "#F0E4C4", ink: "#8A6A30", icon: "⌂" },
  past: { tint: "#E8DCF0", ink: "#6A5080", icon: "◇" },
  energy: { tint: "#F5E0B8", ink: "#9A6A28", icon: "☀" },
  behaviour: { tint: "#D9E4F0", ink: "#4A6A8A", icon: "☾" },
  menstrual: { tint: "#D4E6E2", ink: "#3A6B62", icon: "○" },
  health: { tint: "#D4E6E2", ink: "#3A6B62", icon: "+" },
};

export function navigableModules(modules) {
  return (modules || []).filter(
    (m) => m && (m.navigable || m.current || m.status === "done" || m.status === "progress" || m.status === "active")
  );
}

export function indexOfModule(modules, moduleId) {
  if (!moduleId) return 0;
  const idx = modules.findIndex((m) => m.id === moduleId);
  return idx >= 0 ? idx : 0;
}
