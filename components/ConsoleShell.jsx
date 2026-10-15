"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import ClinicianLogout from "./ClinicianLogout";
import Mark from "./Mark";
import Tag from "./Tag";
import { storedUser } from "@/lib/api";
import { initialsFrom } from "@/lib/doctorFormat";

// Restore these tabs and set SIMPLE_TABS unused when bringing the full console back.
const FULL_TABS = [
  { href: "", label: "Summary" },
  { href: "/timeline", label: "Timeline" },
  { href: "/evidence", label: "Evidence" },
  { href: "/scales", label: "Scales" },
  { href: "/transcript", label: "Transcript" },
  { href: "/sign-off", label: "Sign off" },
];

const tabs = [
  { href: "", label: "Record" },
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

  // localStorage is only readable after mount, so the header name fills in then.
  useEffect(() => {
    setUser(storedUser.get());
  }, []);

  return (
    <div className="min-h-[100dvh] lg:h-[100dvh] flex flex-col bg-ink">
      <header className="h-14 border-b border-line flex items-center justify-between px-4 lg:px-5 shrink-0">
        <div className="flex items-center gap-3 min-w-0">
          <button
            onClick={() => setRailOpen(true)}
            aria-label="Open patient panel"
            className="lg:hidden flex flex-col gap-[3px] p-2 -ml-2"
          >
            <span className="block w-4 h-[1.6px] bg-fg rounded" />
            <span className="block w-4 h-[1.6px] bg-fg rounded" />
          </button>
          <Mark size={20} />
          <span className="font-mono text-[10px] tracking-[0.14em] uppercase font-bold hidden sm:inline">Karma AI</span>
          <Link href="/doctor/caseload" className="text-xs text-faint hover:text-fg truncate">
            Caseload / {patient?.name || "Loading"}
          </Link>
        </div>
        <div className="flex items-center gap-2.5 shrink-0">
          {(patient?.safety_triggered || patient?.safetyLabel === "Safety triggered") ? (
            <Tag tone="red">Safety triggered</Tag>
          ) : patient?.safety === "red" ? (
            <Tag tone="red">{patient?.safetyLabel || "Safety gate"}</Tag>
          ) : null}
          <span className="text-xs text-dim hidden md:inline">{user?.name || "Clinician"}</span>
          <span className="w-7 h-7 rounded-full bg-greendeep text-green grid place-items-center font-mono text-[10px] font-bold">
            {initialsFrom(user?.name)}
          </span>
          <ClinicianLogout />
        </div>
      </header>

      <div className="flex-1 flex min-h-0">
        <aside className="hidden lg:block w-[250px] border-r border-line p-4 overflow-y-auto shrink-0">{rail}</aside>

        {railOpen && (
          <div className="lg:hidden fixed inset-0 z-50 flex">
            <div className="w-[280px] max-w-[85vw] bg-ink border-r border-line p-4 overflow-y-auto">
              <button
                onClick={() => setRailOpen(false)}
                className="mb-4 font-mono text-[9px] tracking-[0.14em] uppercase text-dim"
              >
                Close
              </button>
              <div onClick={() => setRailOpen(false)}>{rail}</div>
            </div>
            <div className="flex-1 bg-black/60" onClick={() => setRailOpen(false)} />
          </div>
        )}

        <main className="flex-1 min-w-0 flex flex-col">
          {tabs.length > 1 && (
            <nav className="flex gap-0.5 px-3 lg:px-6 border-b border-line overflow-x-auto shrink-0">
              {tabs.map((t) => {
                const href = base + t.href;
                const active = pathname === href;
                return (
                  <Link
                    key={t.label}
                    href={href}
                    className={`px-3 lg:px-4 py-2.5 text-[12px] whitespace-nowrap border-b-2 ${
                      active ? "text-fg border-clay font-medium" : "text-dim border-transparent hover:text-fg"
                    }`}
                  >
                    {t.label}
                  </Link>
                );
              })}
            </nav>
          )}
          <div className="flex-1 lg:overflow-y-auto p-4 lg:p-6 pb-24 xl:pb-6">{children}</div>
        </main>

        {dock && (
          <aside className="hidden xl:flex w-[352px] border-l border-line flex-col bg-panel shrink-0">{dock}</aside>
        )}
      </div>

      {dock && (
        <>
          <button
            onClick={() => setDockOpen(true)}
            className="xl:hidden fixed bottom-5 right-5 z-40 pill pill-lime h-12 px-5 shadow-lg"
          >
            {dockTitle}
          </button>
          {dockOpen && (
            <div className="xl:hidden fixed inset-0 z-50 flex flex-col justify-end">
              <div className="flex-1 bg-black/60" onClick={() => setDockOpen(false)} />
              <div className="bg-panel border-t border-line rounded-t-3xl max-h-[85dvh] flex flex-col shadow-soft">
                <div className="flex items-center justify-between px-5 py-4 border-b border-line">
                  <span className="eyebrow">{dockTitle}</span>
                  <button onClick={() => setDockOpen(false)} className="font-mono text-[9px] uppercase text-dim">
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
