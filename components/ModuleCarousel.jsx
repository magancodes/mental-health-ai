"use client";

import { useEffect, useMemo, useState } from "react";
import ResponseMemory from "@/components/ResponseMemory";
import { MODULE_LOOK, indexOfModule, navigableModules } from "@/lib/patientModules";

function ModuleIcon({ id }) {
  const look = MODULE_LOOK[id] || MODULE_LOOK.start;
  return (
    <span
      className="inline-grid place-items-center w-9 h-9 rounded-xl shrink-0 font-gilroy text-[14px]"
      style={{ background: look.tint, color: look.ink }}
      aria-hidden="true"
    >
      {look.icon}
    </span>
  );
}

function whyFor(mod) {
  return String(mod?.why_added || mod?.demy || mod?.blurb || "").trim();
}

/**
 * Browse modules the patient has entered.
 * Home: why-only + optional click into responses.
 * Review: can still expand answers inline when showResponses is true.
 */
export default function ModuleCarousel({
  modules = [],
  initialModuleId = null,
  showResponses = false,
  showWhy = true,
  emptyLabel = "No modules to review yet.",
  className = "",
  onIndexChange = null,
  onModuleClick = null,
}) {
  const browse = useMemo(() => navigableModules(modules), [modules]);
  const [index, setIndex] = useState(() => indexOfModule(browse, initialModuleId));

  useEffect(() => {
    setIndex(indexOfModule(browse, initialModuleId));
  }, [browse, initialModuleId]);

  useEffect(() => {
    if (typeof onIndexChange === "function" && browse[index]) {
      onIndexChange(browse[Math.max(0, Math.min(index, browse.length - 1))], index);
    }
  }, [index, browse, onIndexChange]);

  if (!browse.length) {
    return (
      <div className={`rounded-[22px] border border-line bg-panel p-4 ${className}`}>
        <p className="font-gilroy text-[13px] text-dim">{emptyLabel}</p>
      </div>
    );
  }

  const safeIndex = Math.max(0, Math.min(index, browse.length - 1));
  const mod = browse[safeIndex];
  const look = MODULE_LOOK[mod.id] || MODULE_LOOK.start;
  const items = Array.isArray(mod.items) ? mod.items : [];
  const why = whyFor(mod);
  const canPrev = safeIndex > 0;
  const canNext = safeIndex < browse.length - 1;
  const clickable = typeof onModuleClick === "function";

  function go(delta) {
    setIndex((i) => Math.max(0, Math.min(browse.length - 1, i + delta)));
  }

  const body = (
    <>
      <div className="flex items-start gap-3">
        <ModuleIcon id={mod.id} />
        <div className="min-w-0 flex-1">
          <p className="font-gilroy text-[13px] font-semibold text-fg">
            {mod.done}/{mod.total} answered
            {mod.current ? " · in progress" : mod.status === "done" ? " · complete" : ""}
          </p>
          {mod.total ? (
            <div className="h-1.5 rounded-full bg-black/5 overflow-hidden mt-2">
              <div
                className="h-full rounded-full transition-[width]"
                style={{
                  width: `${Math.round(
                    (Number(mod.done || 0) / Math.max(Number(mod.total), 1)) * 100
                  )}%`,
                  background: look.ink,
                }}
              />
            </div>
          ) : null}
        </div>
      </div>

      {showWhy && why ? (
        <div className="mt-3 rounded-[16px] border border-line/70 bg-panel/80 px-3.5 py-3">
          <p className="font-gilroy text-[10px] uppercase tracking-[0.14em] text-dim mb-1.5">
            Why this module
          </p>
          <p className="font-gilroy text-[13px] leading-relaxed text-fg">{why}</p>
        </div>
      ) : null}

      {clickable ? (
        <p className="font-gilroy text-[12px] font-semibold text-clay mt-3">
          {items.length ? "Tap to see your answers →" : "Tap to open →"}
        </p>
      ) : null}
    </>
  );

  return (
    <div className={`rounded-[22px] border border-line overflow-hidden bg-panel ${className}`}>
      <div className="px-4 pt-4 pb-3" style={{ background: look.tint }}>
        <div className="flex items-center justify-between gap-2 mb-3">
          <button
            type="button"
            aria-label="Previous module"
            disabled={!canPrev}
            onClick={() => go(-1)}
            className="w-10 h-10 rounded-full border border-line bg-panel grid place-items-center font-gilroy text-[18px] text-fg disabled:opacity-30 disabled:pointer-events-none"
          >
            ←
          </button>
          <div className="min-w-0 flex-1 text-center">
            <p className="font-gilroy text-[10px] uppercase tracking-[0.14em] text-dim">
              Module {safeIndex + 1} of {browse.length}
              {mod.current ? " · now" : mod.status === "done" ? " · done" : ""}
            </p>
            <p className="font-serif text-[20px] leading-tight text-fg mt-0.5 truncate">
              {mod.title}
            </p>
          </div>
          <button
            type="button"
            aria-label="Next module"
            disabled={!canNext}
            onClick={() => go(1)}
            className="w-10 h-10 rounded-full border border-line bg-panel grid place-items-center font-gilroy text-[18px] text-fg disabled:opacity-30 disabled:pointer-events-none"
          >
            →
          </button>
        </div>

        {clickable ? (
          <button
            type="button"
            onClick={() => onModuleClick(mod)}
            className="w-full text-left rounded-[16px] -mx-1 px-1 py-1 hover:bg-black/[0.03] transition-colors"
          >
            {body}
          </button>
        ) : (
          body
        )}
      </div>

      {showResponses ? (
        <ResponseMemory
          items={items}
          moduleId={mod.id}
          emptyHint={
            mod.current
              ? "Still writing this chapter — answers will land here as you go."
              : "No saved words in this module."
          }
        />
      ) : null}
    </div>
  );
}
