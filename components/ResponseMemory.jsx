"use client";

import { MODULE_LOOK } from "@/lib/patientModules";

/**
 * A calm, journal-like view of what the patient already shared in a module.
 * Quotes lead; the prompt sits soft underneath — like flipping back through a notebook.
 */
export default function ResponseMemory({
  items = [],
  moduleId = "start",
  emptyHint = "Nothing gathered here yet — your words will appear as you go.",
}) {
  const look = MODULE_LOOK[moduleId] || MODULE_LOOK.start;

  if (!items.length) {
    return (
      <div className="px-4 py-5 border-t border-line/60">
        <p className="font-gilroy text-[13px] text-dim leading-relaxed text-center">{emptyHint}</p>
      </div>
    );
  }

  return (
    <div className="px-4 py-4 border-t border-line/60 max-h-[340px] overflow-y-auto">
      <div className="flex items-baseline justify-between gap-2 mb-4">
        <p className="font-gilroy text-[10px] uppercase tracking-[0.14em] text-faint font-semibold">
          Your words
        </p>
        <p className="font-gilroy text-[11px] text-dim">
          {items.length} {items.length === 1 ? "entry" : "entries"}
        </p>
      </div>

      <div className="relative">
        <span
          className="absolute left-[15px] top-3 bottom-3 w-px"
          style={{ background: `linear-gradient(180deg, ${look.ink}33, ${look.ink}08)` }}
          aria-hidden="true"
        />

        <ul className="flex flex-col gap-3">
          {items.map((item, i) => {
            const answer = String(item.answer || "").trim() || "—";
            const prompt = String(item.question || item.label || "").trim();
            return (
              <li
                key={item.question_id || i}
                className="relative pl-10 memory-fade"
                style={{ animationDelay: `${Math.min(i, 8) * 45}ms` }}
              >
                <span
                  className="absolute left-0 top-3 w-[30px] h-[30px] rounded-full grid place-items-center font-serif text-[13px] bg-panel border shadow-lift"
                  style={{ borderColor: `${look.ink}40`, color: look.ink }}
                  aria-hidden="true"
                >
                  {i + 1}
                </span>
                <figure
                  className="rounded-[20px] border border-line px-4 py-3.5"
                  style={{
                    borderLeftWidth: 3,
                    borderLeftColor: look.ink,
                    background: `linear-gradient(135deg, #FFF9F2 0%, ${look.tint}55 100%)`,
                  }}
                >
                  <blockquote className="font-serif text-[17px] leading-snug text-fg">
                    “{answer}”
                  </blockquote>
                  {prompt ? (
                    <figcaption className="mt-2.5 pt-2 border-t border-line/70">
                      <p className="font-gilroy text-[11px] text-faint leading-snug">
                        when asked · {prompt}
                      </p>
                    </figcaption>
                  ) : null}
                </figure>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}
