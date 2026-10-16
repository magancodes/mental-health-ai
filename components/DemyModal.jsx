"use client";

import { useEffect } from "react";
import Demy from "./Demy";

/**
 * Full-screen explanation from Demy when a gate or module adds questions.
 */
export default function DemyModal({ discovery, onDismiss }) {
  useEffect(() => {
    if (!discovery) return undefined;
    function onKey(e) {
      if (e.key === "Escape") onDismiss?.();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [discovery, onDismiss]);

  if (!discovery) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-center">
      <div className="w-full max-w-[430px] relative">
        <button
          type="button"
          className="absolute inset-0 bg-black/45"
          aria-label="Close"
          onClick={onDismiss}
        />
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="demy-modal-title"
          className="absolute left-4 right-4 top-1/2 -translate-y-1/2 rounded-[28px] border border-clay/35 bg-[#FFF6EE] px-5 pt-5 pb-5 shadow-soft demy-frog-pop"
        >
          <div className="flex justify-center demy-frog-hop -mt-1 mb-1">
            <Demy mood="cheer" size={88} />
          </div>
          <p className="text-center font-gilroy text-[10px] font-light uppercase tracking-[0.16em] text-clay">
            Demy
          </p>
          <p
            id="demy-modal-title"
            className="font-serif text-[24px] text-center leading-snug text-fg mt-1"
          >
            {discovery.title}
          </p>
          <p className="font-gilroy text-[13.5px] text-dim text-center leading-relaxed mt-2.5">
            {discovery.body}
          </p>
          {discovery.detail ? (
            <p className="mt-3 text-center font-gilroy text-[13px] font-semibold text-clay">
              {discovery.detail}
            </p>
          ) : null}
          <button type="button" className="pill pill-lime w-full mt-4 h-12" onClick={onDismiss}>
            Got it
          </button>
        </div>
      </div>
    </div>
  );
}
