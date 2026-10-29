"use client";

import { useEffect, useState } from "react";
import Demy from "./Demy";

/**
 * Demy frogs up above the chat typing box with a bounce + dialogue.
 */
export default function DemyGuide({ discovery = null, onDismiss }) {
  const [open, setOpen] = useState(false);
  const [animKey, setAnimKey] = useState(0);

  useEffect(() => {
    if (!discovery) {
      setOpen(false);
      return;
    }
    setAnimKey((k) => k + 1);
    setOpen(true);
  }, [discovery]);

  if (!open || !discovery) return null;

  function close() {
    setOpen(false);
    onDismiss?.();
  }

  return (
    <div
      key={animKey}
      className="absolute left-3 right-3 bottom-[calc(100%+10px)] z-30 demy-frog-pop pointer-events-auto"
    >
      <div className="flex flex-col items-center">
        <div className="demy-frog-hop relative z-[1] -mb-2">
          <Demy mood="cheer" size={72} />
        </div>
        <div className="w-full rounded-[22px] border border-clay/35 bg-[#FFF6EE] px-4 pt-5 pb-4 shadow-soft text-center demy-bubble-pop">
          <p className="font-gilroy text-[10px] font-light uppercase tracking-[0.16em] text-clay mb-1.5">
            Demy
          </p>
          <p className="font-serif text-[18px] leading-snug text-fg mb-1.5">{discovery.title}</p>
          <p className="font-gilroy text-[12.5px] text-dim leading-relaxed mb-3">{discovery.body}</p>
          {discovery.detail ? (
            <p className="font-gilroy text-[12px] font-semibold text-clay mb-4">{discovery.detail}</p>
          ) : null}
          <button
            type="button"
            className={`pill pill-lime w-full h-11 text-[12px] ${discovery.detail ? "" : "mt-1"}`}
            onClick={close}
          >
            Got it
          </button>
        </div>
      </div>
    </div>
  );
}
