"use client";

import Demy from "@/components/Demy";

/**
 * Persistent page companion — Demy walks with the patient on every screen.
 */
export default function DemyCompanion({
  speech = "",
  mood = "guide",
  size = 64,
  className = "",
  soft = false,
}) {
  if (!speech) return null;

  return (
    <div
      className={`rounded-[24px] border p-4 shadow-lift ${
        soft
          ? "border-[#E8C4A0]/45 bg-[#FFF9F2]"
          : "border-[#E8C4A0]/60 bg-[#FFF6EE]"
      } ${className}`}
    >
      <Demy mood={mood} size={size} speech={speech} />
    </div>
  );
}
