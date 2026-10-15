/** Cute guide owl for the patient intake. */
export default function Demy({
  mood = "idle",
  size = 72,
  className = "",
  speech = "",
}) {
  const wink = mood === "cheer";
  const talk = mood === "talk" || mood === "guide";

  return (
    <div className={`flex items-start gap-3 ${className}`}>
      <div className="relative shrink-0" style={{ width: size, height: size }}>
        <svg viewBox="0 0 80 80" width={size} height={size} aria-hidden="true">
          <ellipse cx="40" cy="48" rx="28" ry="26" fill="#E8C4A0" />
          <ellipse cx="40" cy="50" rx="18" ry="16" fill="#FFF8F0" />
          <circle cx="28" cy="22" r="10" fill="#C4785A" />
          <circle cx="52" cy="22" r="10" fill="#C4785A" />
          <circle cx="28" cy="24" r="7.5" fill="#E8C4A0" />
          <circle cx="52" cy="24" r="7.5" fill="#E8C4A0" />
          <circle cx="28" cy="26" r="5.5" fill="#FFF8F0" />
          <circle cx="52" cy="26" r="5.5" fill="#FFF8F0" />
          <circle cx="29" cy="27" r="2.4" fill="#2A211A" />
          {wink ? (
            <path d="M47 27h10" stroke="#2A211A" strokeWidth="2.2" strokeLinecap="round" />
          ) : (
            <circle cx="51" cy="27" r="2.4" fill="#2A211A" />
          )}
          <path d="M36 34l4 5 4-5" fill="#C4785A" />
          <ellipse cx="18" cy="48" rx="7" ry="11" fill="#D4A090" transform="rotate(-18 18 48)" />
          <ellipse cx="62" cy="48" rx="7" ry="11" fill="#D4A090" transform="rotate(18 62 48)" />
          {talk ? (
            <ellipse cx="40" cy="44" rx="3" ry="2" fill="#2A211A" opacity="0.2" />
          ) : null}
        </svg>
        <span className="sr-only">Demy the owl</span>
      </div>
      {speech ? (
        <div className="flex-1 min-w-0 rounded-[20px] rounded-tl-md bg-panel border border-[#E8C4A0]/50 px-3.5 py-3 shadow-lift">
          <p className="font-gilroy text-[10px] font-light tracking-[0.14em] uppercase text-clay mb-1">
            Demy
          </p>
          <p className="font-gilroy text-[13.5px] text-fg leading-relaxed">{speech}</p>
        </div>
      ) : null}
    </div>
  );
}
