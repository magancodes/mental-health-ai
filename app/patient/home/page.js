"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import DemyCompanion from "@/components/DemyCompanion";
import { MODULE_LOOK, indexOfModule, navigableModules } from "@/lib/patientModules";
import { demyDiscardSpeech, demyHomeSpeech } from "@/lib/demyCompanion";
import {
  activeSession,
  assignedClinician,
  forceNewIntake,
  patientApi,
  patientConsent,
  storedUser,
  token,
} from "@/lib/api";

function statusLabel(mod) {
  if (mod?.current) return "Here now";
  if (mod?.status === "done") return "Answered";
  if (mod?.status === "progress" || Number(mod?.done) > 0) return "Started";
  return "Up next";
}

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
  const [expandedPastId, setExpandedPastId] = useState(null);
  const [peekIndex, setPeekIndex] = useState(0);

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
  const intakeUnderway = hasOpenIntake || openEntries.length > 0;

  useEffect(() => {
    setExpandedPastId(null);
  }, [lastSent?.id]);

  const modules = progress?.modules || [];
  const browse = useMemo(() => navigableModules(modules), [modules]);
  const pointsEarned = progress?.points_earned ?? 0;
  const pointsTotal = progress?.points_total ?? 205;
  const pct = Math.max(0, Math.min(100, Math.round(Number(progress?.coverage_pct) || 0)));
  const active = modules.find((m) => m.current) || modules.find((m) => m.status === "active");
  const doneCount = modules.filter((m) => m.status === "done").length;
  const reviewSid = openEntries[0]?.id || openSessionId || progress?.session_id;

  useEffect(() => {
    setPeekIndex(indexOfModule(browse, active?.id));
  }, [browse, active?.id]);

  const peekSafe = browse.length
    ? Math.max(0, Math.min(peekIndex, browse.length - 1))
    : 0;
  const peekMod = browse[peekSafe] || active || null;
  const peekLook = MODULE_LOOK[peekMod?.id] || MODULE_LOOK.start;

  const demySpeech = useMemo(
    () =>
      demyHomeSpeech({
        name: greeting,
        intakeUnderway,
        complete: progress?.complete,
        activeTitle: active?.title,
        lastSent: Boolean(lastSent),
        loading: status === "loading",
      }),
    [status, greeting, intakeUnderway, progress?.complete, active?.title, lastSent]
  );

  const demyMood = intakeUnderway && !progress?.complete ? "guide" : "idle";
  const pointsPct = pointsTotal ? Math.round((pointsEarned / pointsTotal) * 100) : 0;

  return (
    <PatientShell>
      <PatientBar left="Home" leftHref="/patient/home" muted={false} />

      <div className={`flex-1 overflow-y-auto px-5 ${intakeUnderway ? "pb-10" : "pb-28"}`}>
        <div className="flex items-start justify-between gap-3 mb-5">
          <div className="min-w-0">
            <h1 className="font-serif text-[26px] font-normal leading-[1.08] tracking-tight">
              {greeting ? `Hi, ${greeting}` : "Your path"}
            </h1>
            <p className="font-gilroy text-[13px] text-dim mt-1.5 leading-relaxed">
              {intakeUnderway
                ? doneCount
                  ? `${doneCount} module${doneCount === 1 ? "" : "s"} done · ${pct}% of this intake`
                  : `Intake underway · ${pct}% so far`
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

        <DemyCompanion speech={demySpeech} mood={demyMood} className="mb-6" />

        {/* —— Now / open intake —— */}
        {intakeUnderway ? (
          <section className="mb-8">
            <div className="flex items-end justify-between gap-3 mb-3">
              <div>
                <p className="font-gilroy text-[11px] uppercase tracking-[0.12em] text-clay font-semibold">
                  Now
                </p>
                <h2 className="font-serif text-[22px] leading-none mt-1">Open intake</h2>
              </div>
              <p className="font-gilroy text-[12px] text-dim tabular-nums">{pct}%</p>
            </div>

            {reviewSid && peekMod ? (
              <Link
                href={`/patient/intake/${encodeURIComponent(reviewSid)}`}
                onClick={() => activeSession.set(reviewSid)}
                className="block rounded-[22px] border border-line bg-panel overflow-hidden mb-3 shadow-lift hover:border-clay/35 transition-colors"
              >
                <div className="px-4 pt-4 pb-4" style={{ background: peekLook.tint }}>
                  <div className="flex items-center justify-between gap-2 mb-3">
                    <button
                      type="button"
                      aria-label="Previous module"
                      disabled={peekSafe <= 0}
                      onClick={(e) => {
                        e.preventDefault();
                        e.stopPropagation();
                        setPeekIndex((i) => Math.max(0, i - 1));
                      }}
                      className="w-9 h-9 rounded-full border border-line bg-panel grid place-items-center font-gilroy text-[16px] text-fg disabled:opacity-30"
                    >
                      ←
                    </button>
                    <div className="min-w-0 flex-1 text-center">
                      <p className="font-gilroy text-[10px] uppercase tracking-[0.14em] text-dim">
                        Module {peekSafe + 1} of {browse.length || 1}
                        {` · ${statusLabel(peekMod)}`}
                      </p>
                      <p className="font-serif text-[20px] leading-tight text-fg mt-0.5 truncate">
                        {peekMod.title || "Your intake"}
                      </p>
                    </div>
                    <button
                      type="button"
                      aria-label="Next module"
                      disabled={peekSafe >= browse.length - 1}
                      onClick={(e) => {
                        e.preventDefault();
                        e.stopPropagation();
                        setPeekIndex((i) => Math.min(browse.length - 1, i + 1));
                      }}
                      className="w-9 h-9 rounded-full border border-line bg-panel grid place-items-center font-gilroy text-[16px] text-fg disabled:opacity-30"
                    >
                      →
                    </button>
                  </div>

                  <div className="flex items-center gap-3">
                    <span
                      className="inline-grid place-items-center w-9 h-9 rounded-xl shrink-0 font-gilroy text-[14px] bg-panel/70"
                      style={{ color: peekLook.ink }}
                      aria-hidden="true"
                    >
                      {peekLook.icon}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="font-gilroy text-[13px] font-semibold text-fg">
                        {peekMod.done}/{peekMod.total} answered
                      </p>
                      {peekMod.total ? (
                        <div className="h-1.5 rounded-full bg-black/5 overflow-hidden mt-2">
                          <div
                            className="h-full rounded-full"
                            style={{
                              width: `${Math.round(
                                (Number(peekMod.done || 0) /
                                  Math.max(Number(peekMod.total), 1)) *
                                  100
                              )}%`,
                              background: peekLook.ink,
                            }}
                          />
                        </div>
                      ) : null}
                    </div>
                  </div>

                  {String(peekMod.why_added || peekMod.demy || peekMod.blurb || "").trim() ? (
                    <p className="font-gilroy text-[13px] leading-relaxed text-fg/80 mt-3">
                      {String(peekMod.why_added || peekMod.demy || peekMod.blurb).trim()}
                    </p>
                  ) : null}
                </div>
              </Link>
            ) : null}

            <button type="button" className="pill pill-lime w-full h-12" onClick={openModule}>
              Continue
            </button>

            {(openEntries[0] || openSessionId) && (
              <div className="mt-2.5 flex justify-end px-1">
                <button
                  type="button"
                  onClick={() => {
                    setDiscardError("");
                    setDiscardTarget(openEntries[0] || { id: openSessionId });
                  }}
                  className="font-gilroy text-[12px] text-dim hover:text-alarm"
                >
                  Discard
                </button>
              </div>
            )}
          </section>
        ) : null}

        {/* —— Previous / completed intakes —— */}
        {pastEntries.length > 0 ? (
          <section className="mb-6">
            <div className="mb-3">
              <p className="font-gilroy text-[11px] uppercase tracking-[0.12em] text-dim font-semibold">
                History
              </p>
              <h2 className="font-serif text-[22px] leading-none mt-1">Previous intakes</h2>
            </div>

            {pastEntries.map((e, idx) => {
              const when = partsFrom(e.created_at);
              const expanded = expandedPastId === e.id;
              const isLatest = idx === 0;
              return (
                <button
                  key={e.id}
                  type="button"
                  aria-expanded={expanded}
                  onClick={() =>
                    setExpandedPastId((cur) => (cur === e.id ? null : e.id))
                  }
                  className={`w-full text-left rounded-[22px] border p-4 mb-2.5 transition-colors ${
                    isLatest
                      ? "border-green/25 bg-[#EAF3EC] hover:border-green/45"
                      : "border-line bg-panel hover:border-clay/35"
                  }`}
                >
                  <p
                    className={`font-gilroy text-[10px] uppercase tracking-[0.14em] font-semibold mb-1 ${
                      isLatest ? "text-green" : "text-dim"
                    }`}
                  >
                    {isLatest ? "Most recent · sent" : "Earlier · sent"}
                  </p>
                  <p className="font-serif text-[20px] leading-snug text-fg">{e.topic}</p>
                  <p className="font-gilroy text-[12px] text-dim mt-1.5">
                    To {e.assigned_name || "your clinician"}
                    {when.label ? ` · ${when.label}` : ""}
                  </p>

                  {e.note ? (
                    <p
                      className={`font-gilroy text-[12.5px] text-dim leading-relaxed whitespace-pre-wrap mt-3 ${
                        expanded ? "" : "line-clamp-3"
                      }`}
                    >
                      {e.note}
                    </p>
                  ) : expanded ? (
                    <p className="font-gilroy text-[12.5px] text-dim mt-3">
                      No written summary for this intake.
                    </p>
                  ) : null}

                  <span
                    className={`mt-2.5 inline-block font-gilroy text-[12.5px] font-semibold ${
                      isLatest ? "text-green" : "text-clay"
                    }`}
                  >
                    {expanded ? "Show less" : "Show more"}
                  </span>

                  {expanded ? (
                    <span
                      role="link"
                      tabIndex={0}
                      onClick={(ev) => {
                        ev.preventDefault();
                        ev.stopPropagation();
                        activeSession.set(e.id);
                        router.push(`/patient/intake/${encodeURIComponent(e.id)}`);
                      }}
                      onKeyDown={(ev) => {
                        if (ev.key === "Enter" || ev.key === " ") {
                          ev.preventDefault();
                          ev.stopPropagation();
                          activeSession.set(e.id);
                          router.push(`/patient/intake/${encodeURIComponent(e.id)}`);
                        }
                      }}
                      className="mt-3 flex items-center justify-center h-11 rounded-full border border-line bg-panel font-gilroy text-[13px] font-semibold text-fg hover:border-clay/40"
                    >
                      Open overview
                    </span>
                  ) : null}
                </button>
              );
            })}
          </section>
        ) : null}

        {!intakeUnderway && status === "ready" && !pastEntries.length ? (
          <div className="rounded-[22px] border border-dashed border-line2 bg-panel/40 px-4 py-6 text-center mb-4">
            <p className="font-gilroy text-[13px] text-dim leading-relaxed max-w-[30ch] mx-auto">
              Whenever you’re ready, we’ll begin one gentle step at a time — I’ll stay with you.
            </p>
          </div>
        ) : null}
      </div>

      {!intakeUnderway ? (
        <div className="absolute bottom-0 left-0 right-0 px-5 pb-6 pt-3 bg-ink border-t border-line/60">
          <Link href="/patient/clinician?new=1" onClick={beginNewSession}>
            <button type="button" className="pill pill-lime w-full shadow-soft">
              Start new intake with Demy
            </button>
          </Link>
        </div>
      ) : null}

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
              <DemyCompanion speech={demyDiscardSpeech()} mood="guide" size={56} soft className="mb-4" />
              <p className="font-serif text-[24px] leading-tight mb-2">Set this intake aside?</p>
              <p className="font-gilroy text-[13px] text-dim leading-relaxed mb-5">
                It leaves your home and your clinician&apos;s view. You can always start again with me.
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
