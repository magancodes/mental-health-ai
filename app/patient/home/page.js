"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import Demy from "@/components/Demy";
import DemyModal from "@/components/DemyModal";
import {
  activeSession,
  assignedClinician,
  forceNewIntake,
  patientApi,
  patientConsent,
  storedUser,
  token,
} from "@/lib/api";
import {
  explainProgressChange,
  readProgressAck,
  writeProgressAck,
} from "@/lib/demyDiscoveries";

function partsFrom(ts) {
  const d = new Date((ts || 0) * 1000);
  if (Number.isNaN(d.getTime())) return { m: "", d: "—", time: "", label: "" };
  return {
    m: d.toLocaleString(undefined, { month: "short" }).toUpperCase(),
    d: String(d.getDate()).padStart(2, "0"),
    time: d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", hour12: false }),
    label: d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }),
  };
}

function firstNameOf(user) {
  const name = String(user?.name || "").trim();
  if (!name) return null;
  return name.split(/\s+/)[0];
}

function statusLabel(status) {
  if (status === "done") return "Done";
  if (status === "active") return "Up next";
  if (status === "progress") return "Continue";
  if (status === "locked") return "Soon";
  return "Ready";
}

/** Soft accent per module — tint only, never loud. */
const MODULE_LOOK = {
  start: { tint: "#F7E0C8", ink: "#9A5A3A", icon: "✦" },
  mood: { tint: "#F3D6D0", ink: "#9A4F4A", icon: "◎" },
  sleep: { tint: "#D9E4F0", ink: "#4A6A8A", icon: "☾" },
  mind: { tint: "#E8DCF0", ink: "#6A5080", icon: "◇" },
  body: { tint: "#D8E8DC", ink: "#3F6B52", icon: "○" },
  safety: { tint: "#F5D8CE", ink: "#A04A3A", icon: "♡" },
  life: { tint: "#F0E4C4", ink: "#8A6A30", icon: "⌂" },
  energy: { tint: "#F5E0B8", ink: "#9A6A28", icon: "☀" },
  health: { tint: "#D4E6E2", ink: "#3A6B62", icon: "+" },
};

const PREVIEW_MODULES = [
  {
    id: "start",
    title: "About you",
    blurb: "How you feel and how long it has been going on.",
    demy: "Hi, I am Demy. We will take this one small step at a time.",
    points: 15,
    size: "wide",
    status: "ready",
    done: 0,
    total: 2,
    current: true,
    points_earned: 0,
  },
  {
    id: "mood",
    title: "Mood",
    blurb: "Low mood, interest, and the shape of your days.",
    points: 25,
    size: "square",
    status: "locked",
    done: 0,
    total: 3,
    current: false,
    points_earned: 0,
  },
  {
    id: "sleep",
    title: "Sleep",
    blurb: "Rest, nights, and how sleep has changed.",
    points: 20,
    size: "square",
    status: "locked",
    done: 0,
    total: 1,
    current: false,
    points_earned: 0,
  },
  {
    id: "mind",
    title: "Thinking",
    blurb: "Focus, worth, and hard thoughts.",
    points: 25,
    size: "square",
    status: "locked",
    done: 0,
    total: 3,
    current: false,
    points_earned: 0,
  },
  {
    id: "body",
    title: "Body & drive",
    blurb: "Appetite, energy, and how you move through the day.",
    points: 20,
    size: "square",
    status: "locked",
    done: 0,
    total: 3,
    current: false,
    points_earned: 0,
  },
];

function ModuleIcon({ id }) {
  const look = MODULE_LOOK[id] || MODULE_LOOK.start;
  return (
    <span
      className="inline-grid place-items-center w-8 h-8 rounded-xl shrink-0 font-gilroy text-[13px]"
      style={{ background: look.tint, color: look.ink }}
      aria-hidden="true"
    >
      {look.icon}
    </span>
  );
}

export default function PatientHomePage() {
  const router = useRouter();
  const [entries, setEntries] = useState([]);
  const [status, setStatus] = useState("loading");
  const [hasOpenIntake, setHasOpenIntake] = useState(false);
  const [openSessionId, setOpenSessionId] = useState(null);
  const [greeting, setGreeting] = useState(null);
  const [progress, setProgress] = useState(null);
  const [discardTarget, setDiscardTarget] = useState(null);
  const [discardBusy, setDiscardBusy] = useState(false);
  const [discardError, setDiscardError] = useState("");
  const [summaryOpen, setSummaryOpen] = useState(false);
  const [summaryOverflows, setSummaryOverflows] = useState(false);
  const [explain, setExplain] = useState(null);
  const noteRef = useRef(null);
  const pendingAckRef = useRef(null);

  useEffect(() => {
    const user = storedUser.get();
    setGreeting(firstNameOf(user));
    forceNewIntake.set(false);

    if (!token.get()) {
      router.replace("/patient/login");
      return;
    }
    if (user?.id && !patientConsent.has(user.id)) {
      router.replace("/patient/consent");
      return;
    }

    Promise.all([
      patientApi.journal(),
      patientApi.intakeStatus().catch(() => null),
    ])
      .then(async ([data, intake]) => {
        setEntries(Array.isArray(data?.entries) ? data.entries : []);
        if (data?.clinician) assignedClinician.set(data.clinician);
        const open = Boolean(intake?.has_open_intake);
        setHasOpenIntake(open);
        setOpenSessionId(intake?.open_session_id || null);
        if (open || intake?.open_session_id) {
          try {
            const p = await patientApi.progress(intake.open_session_id);
            setProgress(p);
            if (p?.session_id) activeSession.set(p.session_id);
            const prevAck = p?.session_id ? readProgressAck(p.session_id) : null;
            const found = explainProgressChange(prevAck, p);
            if (found) {
              pendingAckRef.current = { sid: p.session_id, progress: p };
              setExplain(found);
            } else if (p?.session_id) {
              writeProgressAck(p.session_id, p);
            }
          } catch {
            setProgress(null);
          }
        } else {
          setProgress(null);
        }
        setStatus("ready");
      })
      .catch(() => setStatus("ready"));
  }, [router]);

  function beginNewSession() {
    forceNewIntake.set(true);
  }

  async function confirmDiscard() {
    if (!discardTarget?.id || discardBusy) return;
    setDiscardBusy(true);
    setDiscardError("");
    try {
      const result = await patientApi.discardSession(discardTarget.id);
      if (activeSession.get() === discardTarget.id) activeSession.clear();
      setEntries((prev) => prev.filter((e) => e.id !== discardTarget.id));
      setHasOpenIntake(Boolean(result?.has_open_intake));
      setOpenSessionId(result?.open_session_id || null);
      setProgress(null);
      setDiscardTarget(null);
    } catch (err) {
      setDiscardError(err?.message || "Could not discard that intake.");
    } finally {
      setDiscardBusy(false);
    }
  }

  function goContinue(sessionId, assignedTo, assignedName) {
    if (sessionId) activeSession.set(sessionId);
    if (assignedTo) {
      assignedClinician.set({ id: assignedTo, name: assignedName || "" });
      router.push("/patient/module");
      return;
    }
    if (assignedClinician.get()?.id) {
      router.push("/patient/module");
      return;
    }
    router.push("/patient/clinician");
  }

  function openModule() {
    if (!hasOpenIntake) {
      beginNewSession();
      router.push("/patient/clinician?new=1");
      return;
    }
    const e = openEntries[0];
    goContinue(e?.id || openSessionId, e?.assigned_to, e?.assigned_name);
  }

  const openEntries = entries.filter((e) => !e.complete);
  const pastEntries = entries.filter((e) => e.complete);
  const lastSent = pastEntries[0] || null;

  useEffect(() => {
    setSummaryOpen(false);
  }, [lastSent?.id]);

  useEffect(() => {
    if (summaryOpen) return undefined;
    const el = noteRef.current;
    if (!el) {
      setSummaryOverflows(false);
      return undefined;
    }
    const measure = () => {
      setSummaryOverflows(el.scrollHeight > el.clientHeight + 2);
    };
    measure();
    const id = window.requestAnimationFrame(measure);
    return () => window.cancelAnimationFrame(id);
  }, [lastSent?.note, summaryOpen, status]);

  function dismissExplain() {
    const pending = pendingAckRef.current;
    if (pending?.sid && pending.progress) writeProgressAck(pending.sid, pending.progress);
    pendingAckRef.current = null;
    setExplain(null);
  }
  const modules = progress?.modules?.length ? progress.modules : PREVIEW_MODULES;
  const pointsEarned = progress?.points_earned ?? 0;
  const pointsTotal = progress?.points_total ?? 205;
  const pct = Math.max(0, Math.min(100, Math.round(Number(progress?.coverage_pct) || 0)));
  const active = modules.find((m) => m.current) || modules.find((m) => m.status === "active");
  const doneCount = modules.filter((m) => m.status === "done").length;

  const demySpeech = useMemo(() => {
    if (status === "loading") return "One moment while I fetch your path…";
    if (progress?.complete) return "You finished this intake. Your doctor has the summary.";
    if (active?.demy) return active.demy;
    if (!hasOpenIntake && !lastSent) {
      return "Hi, I am Demy. When you are ready, we can start a calm modular intake together.";
    }
    if (!hasOpenIntake && lastSent) {
      return "Your last summary is below. Start a new intake whenever you feel ready.";
    }
    return "Pick a module to continue. I will stay with you.";
  }, [status, progress, active, hasOpenIntake, lastSent]);

  const pointsPct = pointsTotal ? Math.round((pointsEarned / pointsTotal) * 100) : 0;

  return (
    <PatientShell>
      <PatientBar left="Home" leftHref="/patient/home" muted={false} />

      <div className="flex-1 overflow-y-auto px-5 pb-28">
        {/* Greeting + points */}
        <div className="flex items-start justify-between gap-3 mb-5">
          <div className="min-w-0">
            <h1 className="font-serif text-[26px] font-normal leading-[1.08] tracking-tight">
              {greeting ? `Hi, ${greeting}` : "Your path"}
            </h1>
            <p className="font-gilroy text-[13px] text-dim mt-1.5 leading-relaxed">
              {hasOpenIntake
                ? `${doneCount} of ${modules.length} modules done · keep going gently`
                : "Small steps with Demy. No rush."}
            </p>
          </div>
          <div
            className="relative w-[58px] h-[58px] shrink-0 grid place-items-center rounded-full"
            style={{
              background: `conic-gradient(#C4785A ${pointsPct}%, #EFE4D6 0)`,
            }}
            title={`${pointsEarned} of ${pointsTotal} points`}
          >
            <div className="w-[46px] h-[46px] rounded-full bg-ink grid place-items-center">
              <div className="text-center leading-none">
                <p className="font-gilroy text-[15px] font-semibold text-clay">{pointsEarned}</p>
                <p className="font-gilroy text-[8px] uppercase tracking-[0.08em] text-faint mt-0.5">pts</p>
              </div>
            </div>
          </div>
        </div>

        {/* Demy guide card */}
        <div className="rounded-[24px] border border-[#E8C4A0]/60 bg-[#FFF6EE] p-4 mb-5 shadow-lift">
          <Demy mood={active ? "guide" : "idle"} size={64} speech={demySpeech} />
        </div>

        {/* Continue strip */}
        {hasOpenIntake || openEntries.length > 0 ? (
          <div className="rounded-[22px] border border-clay/25 bg-[#F8E6D4] p-4 mb-5">
            <div className="flex items-center justify-between gap-2 mb-2">
              <div>
                <p className="font-gilroy text-[11px] uppercase tracking-[0.12em] text-clay font-semibold">
                  In progress
                </p>
                <p className="font-serif text-[18px] text-fg mt-0.5 leading-snug">
                  {active?.title ? `Next: ${active.title}` : "Your intake"}
                </p>
              </div>
              <span className="font-gilroy text-[13px] font-semibold text-clay bg-panel/80 px-2.5 py-1 rounded-full">
                {pct}%
              </span>
            </div>
            <div className="h-2.5 rounded-full bg-panel/70 overflow-hidden mb-3.5">
              <div
                className="h-full rounded-full bg-clay transition-[width] duration-500"
                style={{ width: `${pct}%` }}
              />
            </div>
            <button type="button" className="pill pill-lime w-full h-12" onClick={openModule}>
              Continue with Demy
            </button>
            {(openEntries[0] || openSessionId) && (
              <button
                type="button"
                onClick={() => {
                  setDiscardError("");
                  setDiscardTarget(openEntries[0] || { id: openSessionId });
                }}
                className="mt-2.5 w-full text-center font-gilroy text-[12px] text-dim hover:text-alarm"
              >
                Discard intake
              </button>
            )}
          </div>
        ) : null}

        {/* Last summary */}
        {lastSent ? (
          <div className="rounded-[22px] border border-green/25 bg-[#EAF3EC] p-4 mb-5">
            <div className="flex items-start justify-between gap-2 mb-2">
              <div className="min-w-0">
                <p className="font-gilroy text-[10px] uppercase tracking-[0.14em] text-green font-semibold mb-1">
                  Last summary sent
                </p>
                <p className="font-serif text-[20px] leading-snug text-fg">{lastSent.topic}</p>
              </div>
              <span className="shrink-0 font-gilroy text-[10px] font-semibold uppercase tracking-[0.08em] text-green bg-panel/80 px-2 py-1 rounded-full">
                Sent
              </span>
            </div>
            {lastSent.note ? (
              <p
                ref={noteRef}
                className={`font-gilroy text-[12.5px] text-dim leading-relaxed whitespace-pre-wrap mt-2 ${
                  summaryOpen ? "" : "line-clamp-4"
                }`}
              >
                {lastSent.note}
              </p>
            ) : null}
            {lastSent.note && (summaryOverflows || summaryOpen) ? (
              <button
                type="button"
                aria-expanded={summaryOpen}
                onClick={() => setSummaryOpen((open) => !open)}
                className="mt-2 font-gilroy text-[12.5px] font-semibold text-green"
              >
                {summaryOpen ? "Show less" : "Show more"}
              </button>
            ) : null}
            <p className="font-gilroy text-[12px] text-dim mt-3">
              To{" "}
              <span className="text-fg font-medium">{lastSent.assigned_name || "your clinician"}</span>
              {lastSent.created_at ? ` · ${partsFrom(lastSent.created_at).label}` : ""}
            </p>
          </div>
        ) : null}

        {/* Modules */}
        <div className="flex items-end justify-between mb-2.5 gap-2">
          <div>
            <h2 className="font-serif text-[22px] leading-none">Your modules</h2>
            <p className="font-gilroy text-[12px] text-dim mt-1">Tap any open tile to continue</p>
          </div>
        </div>

        {status === "loading" ? (
          <p className="font-gilroy text-[13px] text-dim">Loading modules…</p>
        ) : (
          <div className="bento mb-4">
            {modules.map((m) => {
              const look = MODULE_LOOK[m.id] || MODULE_LOOK.start;
              const clickable = m.status !== "locked";
              // Compact 2-col grid: only "start" / wide modules span full width
              const sizeClass = m.size === "wide" || m.id === "start" ? "bento-wide" : "";
              const fill = m.total ? Math.round((m.done / m.total) * 100) : 0;
              const tileStyle = {
                background:
                  m.status === "done"
                    ? "#EAF3EC"
                    : m.current || m.status === "active"
                      ? look.tint
                      : m.status === "locked"
                        ? "#F7F1E8"
                        : "#FFF9F2",
                borderColor:
                  m.current || m.status === "active"
                    ? `${look.ink}44`
                    : m.status === "done"
                      ? "rgba(92,155,126,0.35)"
                      : "rgba(42,33,26,0.10)",
              };

              const inner = (
                <>
                  <div className="flex items-start justify-between gap-1.5 mb-1.5">
                    <ModuleIcon id={m.id} />
                    <span
                      className="font-gilroy text-[9px] font-semibold uppercase tracking-[0.08em] px-1.5 py-0.5 rounded-full"
                      style={{
                        background: m.status === "locked" ? "#EFE4D6" : "#FFF9F2",
                        color: m.status === "done" ? "#3F6B52" : look.ink,
                      }}
                    >
                      {statusLabel(m.status)}
                    </span>
                  </div>
                  <p className="font-serif text-[17px] leading-tight text-fg">{m.title}</p>
                  <p className="font-gilroy text-[11px] text-dim leading-snug mt-1 mb-2 line-clamp-2">
                    {m.blurb}
                  </p>
                  <div className="mt-auto">
                    <div className="h-1 rounded-full bg-black/5 overflow-hidden mb-1.5">
                      <div
                        className="h-full rounded-full transition-[width]"
                        style={{
                          width: `${m.status === "locked" ? 0 : fill}%`,
                          background: look.ink,
                        }}
                      />
                    </div>
                    <div className="flex items-center justify-between gap-1">
                      <p className="font-gilroy text-[10px] text-faint">
                        {m.done}/{m.total} · +{m.points}
                      </p>
                      {m.status === "done" ? (
                        <span className="font-gilroy text-[11px] text-green font-semibold">Done ✓</span>
                      ) : m.status === "locked" ? (
                        <span className="font-gilroy text-[10px] text-faint">Soon</span>
                      ) : (
                        <span className="font-gilroy text-[11px] font-semibold" style={{ color: look.ink }}>
                          Open →
                        </span>
                      )}
                    </div>
                  </div>
                </>
              );

              if (!clickable) {
                return (
                  <div
                    key={m.id}
                    className={`bento-tile flex flex-col opacity-80 ${sizeClass}`}
                    style={tileStyle}
                  >
                    {inner}
                  </div>
                );
              }

              return (
                <button
                  key={m.id}
                  type="button"
                  className={`bento-tile flex flex-col ${sizeClass} ${
                    m.current ? "ring-2 ring-clay/25 shadow-lift" : ""
                  }`}
                  style={tileStyle}
                  onClick={openModule}
                >
                  {inner}
                </button>
              );
            })}
          </div>
        )}

        {pastEntries.length > 1 ? (
          <div className="mt-6">
            <p className="font-serif text-[20px] mb-3">Earlier intakes</p>
            {pastEntries.slice(1).map((e) => {
              const when = partsFrom(e.created_at);
              return (
                <div
                  key={e.id}
                  className="rounded-[18px] bg-panel border border-line p-3.5 mb-2.5 flex gap-3"
                >
                  <div
                    className="w-1 rounded-full shrink-0"
                    style={{ background: "#5C9B7E" }}
                    aria-hidden="true"
                  />
                  <div className="min-w-0">
                    <p className="font-gilroy text-[14px] font-semibold">{e.topic}</p>
                    <p className="font-gilroy text-[11px] text-dim mt-1">
                      {when.label} · {e.assigned_name || "your clinician"}
                    </p>
                  </div>
                </div>
              );
            })}
          </div>
        ) : null}
      </div>

      {/* Sticky primary action */}
      {!hasOpenIntake ? (
        <div className="absolute bottom-0 left-0 right-0 px-5 pb-6 pt-3 bg-ink border-t border-line/60">
          <Link href="/patient/clinician?new=1" onClick={beginNewSession}>
            <button type="button" className="pill pill-lime w-full shadow-soft">
              Start new intake with Demy
            </button>
          </Link>
        </div>
      ) : null}

      <DemyModal discovery={explain} onDismiss={dismissExplain} />

      {discardTarget && (
        <div className="fixed inset-0 z-50 flex justify-center">
          <div className="w-full max-w-[430px] relative">
            <button
              type="button"
              className="absolute inset-0 bg-black/40"
              onClick={() => !discardBusy && setDiscardTarget(null)}
              aria-label="Close"
            />
            <div className="absolute left-0 right-0 bottom-0 rounded-t-[28px] bg-panel border-t border-line px-5 pt-4 pb-8">
              <div className="w-10 h-1 rounded-full bg-line2 mx-auto mb-4" />
              <p className="font-serif text-[26px] leading-tight mb-2">Discard this intake?</p>
              <p className="font-gilroy text-[13px] text-dim leading-relaxed mb-5">
                Removes it from your home and from your clinician&apos;s view. This cannot be undone.
              </p>
              {discardError ? <p className="text-[12px] text-alarm mb-3">{discardError}</p> : null}
              <button
                type="button"
                disabled={discardBusy}
                onClick={confirmDiscard}
                className="pill pill-danger w-full mb-2.5 disabled:opacity-50"
              >
                {discardBusy ? "Discarding…" : "Discard intake"}
              </button>
              <button
                type="button"
                disabled={discardBusy}
                onClick={() => setDiscardTarget(null)}
                className="pill pill-ghost w-full"
              >
                Keep it
              </button>
            </div>
          </div>
        </div>
      )}
    </PatientShell>
  );
}
