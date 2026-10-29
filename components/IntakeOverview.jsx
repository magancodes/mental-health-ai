"use client";

import { useEffect, useMemo, useState } from "react";
import { MODULE_LOOK, navigableModules } from "@/lib/patientModules";

function whyFor(mod) {
  return String(mod?.why_added || mod?.demy || mod?.blurb || "").trim();
}

function statusLabel(mod) {
  if (mod.current) return "Here now";
  if (mod.status === "done") return "Answered";
  if (mod.status === "progress" || (mod.done > 0 && !mod.current)) return "Started";
  return "Up next";
}

/**
 * Connected intake overview: module path + inline responses + continue.
 */
export default function IntakeOverview({
  modules = [],
  complete = false,
  coveragePct = 0,
  onContinue = null,
  initialModuleId = null,
  className = "",
}) {
  const path = useMemo(() => navigableModules(modules), [modules]);
  const activeId =
    initialModuleId ||
    path.find((m) => m.current)?.id ||
    path.find((m) => m.status === "done")?.id ||
    path[0]?.id ||
    null;

  const [openId, setOpenId] = useState(activeId);

  useEffect(() => {
    setOpenId(activeId);
  }, [activeId]);

  const doneCount = path.filter((m) => m.status === "done").length;
  const pct = Math.max(0, Math.min(100, Math.round(Number(coveragePct) || 0)));
  const current = path.find((m) => m.current);

  if (!path.length) {
    return (
      <div className={`rounded-[22px] border border-line bg-panel p-5 ${className}`}>
        <p className="font-gilroy text-[13px] text-dim">Modules will appear here as your intake unfolds.</p>
      </div>
    );
  }

  return (
    <div className={className}>
      <header className="rounded-[22px] border border-line bg-panel px-4 py-4 mb-5 shadow-lift">
        <div className="flex items-end justify-between gap-3 mb-3">
          <div>
            <p className="font-gilroy text-[10px] uppercase tracking-[0.14em] text-dim">
              {complete ? "Completed intake" : "Intake overview"}
            </p>
            <p className="font-serif text-[22px] leading-tight mt-1 text-fg">
              {doneCount} of {path.length} modules
            </p>
          </div>
          <p className="font-gilroy text-[20px] font-semibold text-clay tabular-nums">{pct}%</p>
        </div>
        <div className="h-1.5 rounded-full bg-panel2 overflow-hidden mb-4">
          <div
            className="h-full rounded-full bg-clay transition-[width]"
            style={{ width: `${pct}%` }}
          />
        </div>
        {!complete && typeof onContinue === "function" ? (
          <button type="button" className="pill pill-lime w-full h-11" onClick={onContinue}>
            {current?.title ? `Continue with Demy · ${current.title}` : "Continue with Demy"}
          </button>
        ) : null}
      </header>

      <p className="font-gilroy text-[11px] uppercase tracking-[0.14em] text-dim font-semibold mb-3 px-0.5">
        Your path
      </p>

      <ol className="relative flex flex-col">
        {path.map((mod, i) => {
          const look = MODULE_LOOK[mod.id] || MODULE_LOOK.start;
          const why = whyFor(mod);
          const items = Array.isArray(mod.items) ? mod.items : [];
          const isOpen = openId === mod.id;
          const isLast = i === path.length - 1;
          const answered = mod.status === "done" || items.some((it) => String(it.answer || "").trim() && it.answer !== "—");
          const canOpen = answered || mod.current || items.length > 0;

          return (
            <li key={mod.id} className="relative pl-10 pb-5 last:pb-0">
              {!isLast ? (
                <span
                  className="absolute left-[15px] top-8 bottom-0 w-px"
                  style={{ background: `${look.ink}28` }}
                  aria-hidden="true"
                />
              ) : null}
              <span
                className="absolute left-0 top-1 w-[30px] h-[30px] rounded-full grid place-items-center border bg-panel shadow-lift z-[1]"
                style={{
                  borderColor: mod.current ? look.ink : `${look.ink}55`,
                  color: look.ink,
                  background: mod.current ? look.tint : "#FFFCFA",
                }}
                aria-hidden="true"
              >
                <span className="font-gilroy text-[12px]">{look.icon}</span>
              </span>

              <button
                type="button"
                disabled={!canOpen}
                onClick={() => setOpenId((id) => (id === mod.id ? null : mod.id))}
                className={`w-full text-left rounded-[20px] border px-4 py-3.5 transition-colors ${
                  mod.current
                    ? "border-clay/35 bg-[#FFF6EE]"
                    : isOpen
                      ? "border-line bg-panel"
                      : "border-line/80 bg-panel/70 hover:border-line"
                } ${!canOpen ? "opacity-55 cursor-default" : ""}`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-gilroy text-[10px] uppercase tracking-[0.12em] text-dim">
                      {statusLabel(mod)}
                      {mod.total ? ` · ${mod.done}/${mod.total}` : ""}
                    </p>
                    <p className="font-serif text-[20px] leading-tight text-fg mt-0.5">{mod.title}</p>
                  </div>
                  {canOpen ? (
                    <span
                      className="shrink-0 mt-1 font-gilroy text-[16px] text-dim transition-transform"
                      style={{ transform: isOpen ? "rotate(90deg)" : "none" }}
                      aria-hidden="true"
                    >
                      ›
                    </span>
                  ) : null}
                </div>
                {why ? (
                  <p className="font-gilroy text-[13px] leading-relaxed text-dim mt-2">{why}</p>
                ) : null}
              </button>

              {isOpen && canOpen ? (
                <div className="mt-2 ml-0 rounded-[18px] border border-line/70 bg-[#FFF9F2] overflow-hidden">
                  {items.length === 0 ? (
                    <p className="font-gilroy text-[13px] text-dim px-4 py-4">
                      {mod.current
                        ? "You’re in this module now — answers will collect here as you go."
                        : "No answers recorded in this module yet."}
                    </p>
                  ) : (
                    <ul className="divide-y divide-line/60">
                      {items.map((item, qi) => {
                        const answer = String(item.answer || "").trim();
                        const has = answer && answer !== "—";
                        return (
                          <li key={item.question_id || qi} className="px-4 py-3.5">
                            <p className="font-gilroy text-[12px] text-dim leading-snug mb-1.5">
                              {item.question || item.label || "Question"}
                            </p>
                            <p
                              className={`font-serif text-[16px] leading-snug ${
                                has ? "text-fg" : "text-dim italic"
                              }`}
                            >
                              {has ? answer : "Not answered yet"}
                            </p>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                  {mod.current && typeof onContinue === "function" && !complete ? (
                    <div className="px-4 py-3 border-t border-line/60 bg-panel/50">
                      <button
                        type="button"
                        className="font-gilroy text-[13px] font-semibold text-clay"
                        onClick={onContinue}
                      >
                        Pick up here with me →
                      </button>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
