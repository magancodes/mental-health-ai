"use client";

import { useEffect, useRef, useState } from "react";
import PeriodAnswerForm from "@/components/PeriodAnswerForm";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import DemyGuide from "@/components/DemyGuide";
import AnswersDrawer from "@/components/AnswersDrawer";
import {
  activeSession,
  assignedClinician,
  forceNewIntake,
  patientApi,
} from "@/lib/api";
import {
  markModuleIntroSeen,
  markTouchedModulesSeen,
  resolveDemyModuleEvent,
} from "@/lib/demyDiscoveries";

const SAFETY_ACK = "karma_safety_ack";

function safetyAcked(id) {
  if (!id || typeof window === "undefined") return false;
  try {
    return sessionStorage.getItem(SAFETY_ACK) === id;
  } catch {
    return false;
  }
}

export default function ModuleIntakePage() {
  const router = useRouter();
  const started = useRef(false);
  const gated = useRef(false);
  const pointsRef = useRef(0);
  const currentModuleRef = useRef(null);

  const [question, setQuestion] = useState("");
  const [chips, setChips] = useState([]);
  const [answerForm, setAnswerForm] = useState(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [progress, setProgress] = useState(null);
  const [sessionId, setSessionId] = useState(null);
  const [pointsFlash, setPointsFlash] = useState(null);
  const [discovery, setDiscovery] = useState(null);
  const [answersOpen, setAnswersOpen] = useState(false);

  function applyDemyEvent(sid, event) {
    if (event?.type === "announce" && event.speech && event.mod?.id) {
      markModuleIntroSeen(sid, event.mod.id);
      currentModuleRef.current = event.mod.id;
      setDiscovery(event.speech);
      return;
    }
    if (event?.type === "silence") {
      markTouchedModulesSeen(sid, event.trackModules || []);
      const current =
        (event.trackModules || []).find((m) => m.current) ||
        (event.trackModules || []).find((m) => m.status === "active");
      if (current?.id) currentModuleRef.current = current.id;
      setDiscovery(null);
      return;
    }
    if (event?.moduleId) currentModuleRef.current = event.moduleId;
  }

  async function refreshProgress(sid) {
    try {
      const p = await patientApi.progress(sid);
      setProgress(p);
      return p;
    } catch {
      return null;
    }
  }

  async function applyTurn(result, { resuming = false } = {}) {
    const sid = result?.session?.id || activeSession.get();
    if (sid) {
      activeSession.set(sid);
      setSessionId(sid);
    }
    setQuestion(result?.assistant || "");
    setChips(Array.isArray(result?.chips) ? result.chips : []);
    setAnswerForm(result?.session?.answer_form || null);
    const prevPts = pointsRef.current || 0;
    const p = await refreshProgress(sid);

    applyDemyEvent(
      sid,
      resolveDemyModuleEvent({
        resuming,
        moduleStarted: Boolean(result?.module?.started),
        apiModule: result?.module || null,
        progressModules: p?.modules || [],
        previousModuleId: currentModuleRef.current,
        sessionId: sid,
      })
    );

    if (p && typeof p.points_earned === "number") {
      if (p.points_earned > prevPts) {
        setPointsFlash(`+${p.points_earned - prevPts} pts`);
        window.setTimeout(() => setPointsFlash(null), 1600);
      }
      pointsRef.current = p.points_earned;
    }
    if (result?.safety_gate && result?.done) {
      if (!gated.current && !safetyAcked(sid)) {
        gated.current = true;
        router.push("/patient/safety");
        return;
      }
    }
    if (result?.done || result?.session?.complete || p?.complete) {
      setDone(true);
      setChips([]);
    }
  }

  useEffect(() => {
    if (!assignedClinician.get()?.id) {
      router.replace("/patient/clinician");
      return;
    }
    if (started.current) return;
    started.current = true;

    (async () => {
      setBusy(true);
      setError("");
      try {
        if (!forceNewIntake.get()) {
          const s = await patientApi.intakeStatus().catch(() => null);
          if (s?.has_complete_intake && !s?.has_open_intake) {
            router.replace("/patient/home");
            return;
          }
        }
        const fresh = forceNewIntake.get();
        const result = await patientApi.start({ force_new: fresh || undefined });
        forceNewIntake.set(false);
        if (result?.session?.complete || result?.already_complete) {
          setDone(true);
          setQuestion(result?.assistant || "This intake is already complete.");
          await refreshProgress(result?.session?.id);
          return;
        }
        await applyTurn(result, { resuming: Boolean(result?.resumed) });
      } catch (err) {
        setError(err?.message || "Could not start the intake.");
      } finally {
        setBusy(false);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  async function sendAnswer(text) {
    const value = String(text || "").trim();
    if (!value || busy || done) return;
    const sid = sessionId || activeSession.get();
    if (!sid) {
      setError("No active session. Go home and try again.");
      return;
    }
    setBusy(true);
    setError("");
    setDraft("");
    // Clear any prior intro so a new module notice can replace it cleanly.
    setDiscovery(null);
    try {
      const result = await patientApi.send(sid, value, { source: "text", wantChips: true });
      await applyTurn(result);
    } catch (err) {
      setError(err?.message || "Could not send that answer.");
    } finally {
      setBusy(false);
    }
  }

  const activeModule =
    progress?.modules?.find((m) => m.current) ||
    progress?.modules?.find((m) => m.status === "active") ||
    progress?.modules?.[0];

  const pct = Math.max(0, Math.min(100, Math.round(Number(progress?.coverage_pct) || 0)));
  const pointsEarned = progress?.points_earned ?? 0;
  const pointsTotal = progress?.points_total ?? 0;

  return (
    <PatientShell>
      <PatientBar
        left="Dashboard"
        leftHref="/patient/home"
        muted={false}
        showProgress
        sessionId={sessionId}
      />

      <div className="flex-1 flex flex-col px-5 pb-6 min-h-0">
        <div className="flex items-center justify-between gap-2 mb-2">
          <div className="min-w-0">
            <p className="font-gilroy text-[10px] uppercase tracking-[0.14em] text-clay font-light">
              {activeModule?.title || "Intake"}
            </p>
            <p className="font-gilroy text-[12px] text-dim truncate">
              {activeModule
                ? `${activeModule.done}/${activeModule.total} in this module`
                : "Answer below"}
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <div className="rounded-full bg-panel border border-line px-2.5 py-1 text-center relative">
              <p className="font-gilroy text-[14px] font-semibold text-clay leading-none">
                {pointsEarned}
                <span className="text-[10px] text-faint font-medium">/{pointsTotal || "—"}</span>
              </p>
              {pointsFlash ? (
                <span className="absolute -top-2 -right-1 font-gilroy text-[11px] font-bold text-green">
                  {pointsFlash}
                </span>
              ) : null}
            </div>
            <button
              type="button"
              onClick={() => setAnswersOpen(true)}
              className="inline-flex items-center h-9 px-3 rounded-full border border-line bg-panel font-gilroy text-[12px] font-semibold text-fg hover:border-clay/40 transition-colors"
            >
              Overview
            </button>
          </div>
        </div>

        <div className="h-1.5 rounded-full bg-panel2 overflow-hidden mb-3">
          <div className="h-full rounded-full bg-clay transition-[width]" style={{ width: `${pct}%` }} />
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto">
          {/* Question — read-only, soft peach card */}
          <section className="rounded-[22px] border border-clay/25 bg-[#F8E6D4] px-4 py-4 mb-5">
            <p className="font-gilroy text-[10px] font-light uppercase tracking-[0.16em] text-clay mb-2">
              Question
            </p>
            {busy && !question ? (
              <p className="font-gilroy text-[13px] text-dim">Fetching the next question…</p>
            ) : (
              <p className="font-serif text-[17px] leading-snug text-fg">{question || "…"}</p>
            )}
            {error ? <p className="font-gilroy text-[12px] text-alarm mt-2">{error}</p> : null}
          </section>

          {done ? (
            <div className="space-y-3">
              <p className="font-gilroy text-[13px] text-dim leading-relaxed">Your interview answers are complete. Your clinician will review the findings and any remaining uncertainties.</p>
              <p className="font-gilroy text-[13px] text-dim leading-relaxed">
                You earned {pointsEarned} points. Head home to see the summary sent to your doctor.
              </p>
              <button
                type="button"
                className="pill pill-lime w-full"
                onClick={() => router.push("/patient/home")}
              >
                Back to dashboard
              </button>
            </div>
          ) : answerForm ? (
            <PeriodAnswerForm key={`${answerForm.question_id}-${answerForm.context_hash}`} form={answerForm} busy={busy} onSubmit={sendAnswer} />
          ) : chips.length > 0 ? (
            /* Answers — tappable white rows, clearly separate from question */
            <section className="w-full">
              <p className="font-gilroy text-[10px] font-light uppercase tracking-[0.16em] text-dim mb-2.5">
                Tap an answer
              </p>
              <div className="flex flex-col gap-2 w-full">
                {chips.map((chip, i) => (
                  <button
                    key={chip}
                    type="button"
                    disabled={busy}
                    onClick={() => sendAnswer(chip)}
                    className="w-full flex items-center gap-3 px-3.5 py-3.5 rounded-2xl border border-[#C4785A]/35 bg-panel text-left shadow-lift hover:border-clay hover:bg-[#FFF6EE] active:scale-[0.99] disabled:opacity-50 transition-all"
                  >
                    <span className="shrink-0 w-7 h-7 rounded-full bg-[#F8E6D4] text-clay grid place-items-center font-gilroy text-[11px] font-semibold">
                      {String.fromCharCode(65 + i)}
                    </span>
                    <span className="font-gilroy text-[14px] font-medium text-fg leading-snug flex-1">
                      {chip}
                    </span>
                    <span className="shrink-0 font-gilroy text-[12px] text-clay" aria-hidden="true">
                      →
                    </span>
                  </button>
                ))}
              </div>
            </section>
          ) : null}
        </div>

        {/* Composer below full-width options; Demy frogs up above it */}
        <div className={`relative mt-3 shrink-0 overflow-visible ${discovery ? "min-h-[11rem]" : ""}`}>
          <DemyGuide discovery={discovery} onDismiss={() => setDiscovery(null)} />
          {!done ? (
            <form
              className="flex gap-2 items-end relative z-10 w-full"
              onSubmit={(e) => {
                e.preventDefault();
                sendAnswer(draft);
              }}
            >
              <input
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="Or type your answer…"
                disabled={busy}
                className="field flex-1 !rounded-full !py-2.5 !text-[13px]"
              />
              <button
                type="submit"
                disabled={busy || !draft.trim()}
                className="pill pill-lime h-11 px-4 shrink-0 disabled:opacity-50"
              >
                Send
              </button>
            </form>
          ) : null}
        </div>

        {progress?.modules?.length ? (
          <button
            type="button"
            onClick={() => setAnswersOpen(true)}
            className="mt-3 w-full text-left"
            aria-label="Open intake overview"
          >
            <div className="flex gap-1.5 overflow-x-auto pb-1">
              {progress.modules.map((m) => (
                <div
                  key={m.id}
                  className={`shrink-0 rounded-full px-2.5 py-1 border font-gilroy text-[10px] font-medium ${
                    m.current
                      ? "bg-clay text-panel border-clay"
                      : m.status === "done"
                        ? "bg-mint border-green/30 text-green"
                        : "bg-panel border-line text-dim"
                  }`}
                >
                  {m.title}
                </div>
              ))}
            </div>
          </button>
        ) : null}
      </div>
      <AnswersDrawer
        open={answersOpen}
        onClose={() => setAnswersOpen(false)}
        sessionId={sessionId}
        title="Your intake"
        doneCount={(progress?.modules || []).filter((m) => m.status === "done").length}
        moduleCount={(progress?.modules || []).length}
        activeTitle={activeModule?.title || ""}
      />
    </PatientShell>
  );
}
