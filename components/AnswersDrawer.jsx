"use client";

import { useRouter } from "next/navigation";
import DemyCompanion from "@/components/DemyCompanion";
import { activeSession } from "@/lib/api";

/** Quick path into the connected intake overview while answering. */
export default function AnswersDrawer({
  open,
  onClose,
  sessionId = null,
  title = "Your intake",
  doneCount = 0,
  moduleCount = 0,
  activeTitle = "",
}) {
  const router = useRouter();
  if (!open) return null;

  function openOverview() {
    const sid = sessionId || activeSession.get();
    onClose?.();
    if (!sid) return;
    router.push(`/patient/intake/${encodeURIComponent(sid)}`);
  }

  const speech = moduleCount
    ? `You’ve answered ${doneCount} of ${moduleCount} modules${
        activeTitle ? ` · we’re on “${activeTitle}”` : ""
      }. I can show you the full path whenever you want — you’re not alone in this.`
    : "Your path will collect here as we go. I’m with you either way.";

  return (
    <div className="fixed inset-0 z-50 flex justify-center">
      <div className="w-full max-w-[430px] relative">
        <button
          type="button"
          className="absolute inset-0 bg-black/40"
          onClick={onClose}
          aria-label="Close"
        />
        <div className="absolute left-0 right-0 bottom-0 rounded-t-[28px] bg-panel border-t border-line px-5 pt-3 pb-8">
          <div className="w-10 h-1 rounded-full bg-line2 mx-auto mb-4" />
          <DemyCompanion speech={speech} mood="guide" size={56} soft className="mb-4" />
          <h2 className="font-serif text-[24px] leading-none mb-5">{title}</h2>
          <button type="button" className="pill pill-lime w-full h-11 mb-2" onClick={openOverview}>
            Walk the overview with me
          </button>
          <button type="button" className="pill pill-ghost w-full h-11" onClick={onClose}>
            Stay on this question
          </button>
        </div>
      </div>
    </div>
  );
}
