"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import DemyGuide from "@/components/DemyGuide";
import {
  activeSession,
  assignedClinician,
  forceNewIntake,
  patientApi,
} from "@/lib/api";

const SAFETY_ACK = "karma_safety_ack";

const MODULE_UNLOCK_COPY = {
  safety: {
    title: "Safety check unlocked",
    body: "A new module appeared so we can make sure you are safe. Take it one question at a time — I am with you.",
  },
  energy: {
    title: "High-energy path opened",
    body: "Based on what you shared, we unlocked a few questions about unusually up or restless periods.",
  },
  health: {
    title: "Health check unlocked",
    body: "Almost finished. A short module on substances and medicines just opened for your doctor.",
  },
  life: {
    title: "Daily life unlocked",
    body: "We can now talk about how this has affected home, work, or school.",
  },
};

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
  const moduleIdsRef = useRef([]);
  const doneModulesRef = useRef([]);

  const [question, setQuestion] = useState("");
  const [chips, setChips] = useState([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [progress, setProgress] = useState(null);
  const [sessionId, setSessionId] = useState(null);
  const [pointsFlash, setPointsFlash] = useState(null);
  const [discovery, setDiscovery] = useState(null);

  function noteProgressChanges(p) {
    if (!p?.modules) return;
    const ids = p.modules.map((m) => m.id);
    const prev = moduleIdsRef.current;
    if (prev.length) {
      const added = ids.filter((id) => !prev.includes(id));
      for (const id of added) {
        const copy = MODULE_UNLOCK_COPY[id];
        const mod = p.modules.find((m) => m.id === id);
        setDiscovery(
          copy || {
            title: `${mod?.title || "New module"} unlocked`,
            body: "A new set of questions just opened from what you shared. Answer them when you are ready.",
          }
        );
        break;
      }
    }
    moduleIdsRef.current = ids;

    const doneIds = p.modules.filter((m) => m.status === "done").map((m) => m.id);
    const newlyDone = doneIds.filter((id) => !doneModulesRef.current.includes(id));
    if (newlyDone.length && prev.length) {
      const mod = p.modules.find((m) => m.id === newlyDone[0]);
      if (mod) {
        setDiscovery({
          title: `${mod.title} complete`,
          body: "You finished this module and earned points. Keep going — tap an answer below when you are ready.",
        });
      }
    }
    doneModulesRef.current = doneIds;
  }

  async function refreshProgress(sid) {
    try {
      const p = await patientApi.progress(sid);
      setProgress(p);
      noteProgressChanges(p);
      return p;
    } catch {
      return null;
    }
  }

  async function applyTurn(result) {
    const sid = result?.session?.id || activeSession.get();
    if (sid) {
      activeSession.set(sid);
      setSessionId(sid);
    }
    setQuestion(result?.assistant || "");
    setChips(Array.isArray(result?.chips) ? result.chips : []);
    const prevPts = pointsRef.current || 0;
    const p = await refreshProgress(sid);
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
        setDiscovery({
          title: "Safety support",
          body: "We need a short safety pause. I will walk you through the next screen carefully.",
        });
        router.push("/patient/safety");
        return;
      }
    }
    if (result?.done || result?.session?.complete || p?.complete) {
      setDone(true);
      setChips([]);
      setDiscovery({
        title: "Intake complete",
        body: "You finished every open module. Head home to see what was sent to your doctor.",
      });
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
        setDiscovery({
          title: "Hi, I am Demy",
          body: "Answer each question below — tap a choice or type. I will pop up when a new module unlocks or you finish one.",
        });
        await applyTurn(result);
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
        left="Modules"
        leftHref="/patient/home"
        muted={false}
        showProgress
        sessionId={sessionId}
      />

      <div className="flex-1 flex flex-col px-5 pb-6 min-h-0">
        <div className="flex items-center justify-between gap-3 mb-2">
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
          <div className="rounded-full bg-panel border border-line px-2.5 py-1 text-center shrink-0 relative">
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
        </div>

        <div className="h-1.5 rounded-full bg-panel2 overflow-hidden mb-3">
          <div className="h-full rounded-full bg-clay transition-[width]" style={{ width: `${pct}%` }} />
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto">
          <div className="rounded-[20px] bg-panel border border-line px-4 py-3.5 mb-3">
            {busy && !question ? (
              <p className="font-gilroy text-[13px] text-dim">Fetching the next question…</p>
            ) : (
              <p className="font-gilroy text-[14px] font-medium leading-relaxed text-fg">
                {question || "…"}
              </p>
            )}
            {error ? <p className="font-gilroy text-[12px] text-alarm mt-2">{error}</p> : null}
          </div>

          {done ? (
            <div className="space-y-3">
              <p className="font-gilroy text-[13px] text-dim leading-relaxed">
                You earned {pointsEarned} points. Head home to see the summary sent to your doctor.
              </p>
              <button
                type="button"
                className="pill pill-lime w-full"
                onClick={() => router.push("/patient/home")}
              >
                Back to modules
              </button>
            </div>
          ) : (
            <>
              {chips.length > 0 ? (
                <div className="flex flex-wrap gap-2 mb-3">
                  {chips.map((chip) => (
                    <button
                      key={chip}
                      type="button"
                      disabled={busy}
                      onClick={() => sendAnswer(chip)}
                      className="px-3.5 py-2 rounded-full border border-line2 bg-panel font-gilroy text-[12.5px] font-medium text-fg hover:border-clay/50 hover:bg-[#F7E0C8] disabled:opacity-50"
                    >
                      {chip}
                    </button>
                  ))}
                </div>
              ) : null}
            </>
          )}
        </div>

        {/* Composer: Demy frogs up on top of this typing box */}
        <div className={`relative mt-2 shrink-0 overflow-visible ${discovery ? "min-h-[11rem]" : ""}`}>
          <DemyGuide discovery={discovery} onDismiss={() => setDiscovery(null)} />
          {!done ? (
            <form
              className="flex gap-2 items-end relative z-10"
              onSubmit={(e) => {
                e.preventDefault();
                sendAnswer(draft);
              }}
            >
              <input
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="Type your answer…"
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
          <div className="mt-3 flex gap-1.5 overflow-x-auto pb-1">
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
        ) : null}
      </div>
    </PatientShell>
  );
}
