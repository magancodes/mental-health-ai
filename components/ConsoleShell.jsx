"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import ClinicianLogout from "./ClinicianLogout";
import DarkModeToggle from "./DarkModeToggle";
import Mark from "./Mark";
import Tag from "./Tag";
import { storedUser } from "@/lib/api";
import { initialsFrom } from "@/lib/doctorFormat";

const FULL_TABS = [
  { href: "", label: "Summary" },
  { href: "/timeline", label: "Timeline" },
  { href: "/evidence", label: "Evidence" },
  { href: "/scales", label: "Scales" },
  { href: "/transcript", label: "Transcript" },
  { href: "/sign-off", label: "Sign off" },
];

const tabs = [
  { href: "", label: "Overview" },
  { href: "/transcript", label: "Interview" },
];
void FULL_TABS;

export default function ConsoleShell({
  patient,
  sessionId,
  rail,
  dock,
  dockTitle = "Ask this record",
  children,
}) {
  const pathname = usePathname();
  const [railOpen, setRailOpen] = useState(false);
  const [dockOpen, setDockOpen] = useState(false);
  const [user, setUser] = useState(null);
  const base = `/doctor/patient/${patient?.id || sessionId || ""}`;

  useEffect(() => {
    setUser(storedUser.get());
  }, []);

  const safetyHot =
    patient?.safety_triggered ||
    patient?.safetyLabel === "Safety triggered" ||
    patient?.safety === "red";

  return (
    <div data-theme="clinician" className="flex-1 min-h-0 flex flex-col bg-ink text-fg overflow-hidden">
      <header className="h-14 border-b border-line flex items-center justify-between px-4 lg:px-5 shrink-0 bg-panel">
        <div className="flex items-center gap-3 min-w-0">
          <button
            onClick={() => setRailOpen(true)}
            aria-label="Open patient panel"
            className="lg:hidden flex flex-col gap-[3px] p-2 -ml-2 min-h-[40px] min-w-[40px] items-center justify-center"
          >
            <span className="block w-4 h-[1.6px] bg-fg rounded" />
            <span className="block w-4 h-[1.6px] bg-fg rounded" />
          </button>
          <Link href="/doctor/caseload" className="flex items-center gap-2 shrink-0">
            <Mark size={18} color="var(--color-action)" />
            <span className="text-[13px] font-semibold hidden sm:inline">Karma AI</span>
          </Link>
          <span className="text-border hidden sm:inline text-faint" aria-hidden>
            /
          </span>
          <Link href="/doctor/caseload" className="text-sm text-dim hover:text-fg truncate">
            Caseload
          </Link>
          <span className="text-faint shrink-0" aria-hidden>
            /
          </span>
          <span className="text-sm font-medium truncate">{patient?.name || "Loading"}</span>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {safetyHot ? <Tag tone="red">{patient?.safetyLabel || "Safety triggered"}</Tag> : null}
          <DarkModeToggle variant="clinician" />
          <span className="text-sm text-dim hidden md:inline">{user?.name || "Clinician"}</span>
          <span className="w-8 h-8 rounded-full bg-accent text-action grid place-items-center font-mono text-[11px] font-semibold">
            {initialsFrom(user?.name)}
          </span>
          <ClinicianLogout />
        </div>
      </header>

      <div className="flex-1 flex min-h-0 w-full">
        <aside className="hidden lg:flex w-[260px] flex-col border-r clinician-sidebar p-4 overflow-y-auto shrink-0">
          {rail}
        </aside>

        {railOpen && (
          <div className="lg:hidden fixed inset-0 z-50 flex">
            <div className="w-[280px] max-w-[85vw] clinician-sidebar border-r p-4 overflow-y-auto">
              <button onClick={() => setRailOpen(false)} className="mb-4 type-meta">
                Close
              </button>
              <div onClick={() => setRailOpen(false)}>{rail}</div>
            </div>
            <div
              className="flex-1"
              style={{ background: "var(--color-overlay)" }}
              onClick={() => setRailOpen(false)}
            />
          </div>
        )}

        <main className="flex-1 min-h-0 min-w-0 flex flex-col bg-ink overflow-hidden">
          {tabs.length > 1 && (
            <nav
              className="flex gap-1 px-3 lg:px-8 border-b border-line overflow-x-auto shrink-0 bg-panel"
              aria-label="Record sections"
            >
              {tabs.map((t) => {
                const href = base + t.href;
                const active = pathname === href;
                return (
                  <Link
                    key={t.label}
                    href={href}
                    className={`px-3 lg:px-4 py-3 text-sm whitespace-nowrap border-b-2 transition-colors ${
                      active
                        ? "text-action border-action font-semibold"
                        : "text-dim border-transparent hover:text-fg"
                    }`}
                  >
                    {t.label}
                  </Link>
                );
              })}
            </nav>
          )}
          <div
            className={`flex-1 min-h-0 overflow-y-auto overscroll-contain p-4 lg:px-8 lg:py-6 ${
              dock ? "pb-24 xl:pb-8" : "pb-8"
            }`}
          >
            <div className="max-w-[1120px] mx-auto w-full">{children}</div>
          </div>
        </main>

        {dock && (
          <aside className="hidden xl:flex w-[340px] border-l border-line flex-col bg-panel shrink-0">
            {dock}
          </aside>
        )}
      </div>

      {dock && (
        <>
          <button
            onClick={() => setDockOpen(true)}
            className="xl:hidden fixed bottom-5 right-5 z-40 pill pill-primary shadow-lg"
          >
            {dockTitle}
          </button>
          {dockOpen && (
            <div className="xl:hidden fixed inset-0 z-50 flex flex-col justify-end">
              <div
                className="flex-1"
                style={{ background: "var(--color-overlay)" }}
                onClick={() => setDockOpen(false)}
              />
              <div className="bg-panel border-t border-line rounded-t-xl max-h-[85dvh] flex flex-col">
                <div className="flex items-center justify-between px-5 py-4 border-b border-line">
                  <span className="text-sm font-semibold">{dockTitle}</span>
                  <button onClick={() => setDockOpen(false)} className="type-meta text-dim">
                    Close
                  </button>
                </div>
                <div className="flex-1 overflow-y-auto flex flex-col">{dock}</div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
