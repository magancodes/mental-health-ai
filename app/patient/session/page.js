"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import useVoiceCall from "@/lib/useVoiceCall";
import { activeSession, assignedClinician, forceNewIntake, patientApi } from "@/lib/api";

const SAFETY_ACK = "karma_safety_ack";

function turnsToMessages(turns) {
  return (turns || [])
    .filter((t) => t?.text)
    .map((t) => ({
      from: t.role === "user" ? "me" : "them",
      text: t.text,
    }));
}

function safetyAcked(id) {
  if (!id || typeof window === "undefined") return false;
  try {
    return sessionStorage.getItem(SAFETY_ACK) === id;
  } catch {
    return false;
  }
}

export default function SessionPage() {
  const router = useRouter();
  const [messages, setMessages] = useState([]);
  const [chips, setChips] = useState([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);
  const [intakeDone, setIntakeDone] = useState(false);
  const endRef = useRef(null);
  const gated = useRef(false);
  const started = useRef(false);

  useEffect(() => {
    try {
      const keys = [];
      for (let i = 0; i < sessionStorage.length; i += 1) {
        const key = sessionStorage.key(i);
        if (key && key.startsWith("karma_chat_")) keys.push(key);
      }
      keys.forEach((key) => sessionStorage.removeItem(key));
    } catch {
      /* ignore */
    }
    if (!assignedClinician.get()?.id) router.replace("/patient/clinician");
  }, [router]);

  const call = useVoiceCall({
    language: "en-IN",
    onOpening: (text, id, nextChips) => {
      activeSession.set(id);
      setMessages([{ from: "them", text }]);
      setChips(nextChips || []);
    },
    onResume: (turns, session, nextChips) => {
      const id = session?.id;
      if (id) activeSession.set(id);
      const fromServer = turnsToMessages(turns);
      setMessages(fromServer.length ? fromServer : []);
      setChips(nextChips || []);
      if (session?.complete) setIntakeDone(true);
    },
    onTurn: ({ patient, assistant, chips: next, done, session }) => {
      setMessages((prev) => [
        ...prev,
        { from: "me", text: patient },
        { from: "them", text: assistant },
      ]);
      setChips(next || []);
      if (done || session?.complete) setIntakeDone(true);
    },
    onSafetyGate: (result) => {
      // Only leave chat after the SR mini-assessment finishes (backend sets
      // safety_gate when complete + safety_triggered).
      if (!result?.done) return;
      const id = activeSession.get();
      if (gated.current || safetyAcked(id)) return;
      gated.current = true;
      router.push("/patient/safety");
    },
    onComplete: (result) => {
      if (result?.safety_gate || result?.session?.safety_triggered) {
        const id = activeSession.get();
        if (!gated.current && !safetyAcked(id)) {
          gated.current = true;
          router.push("/patient/safety");
          return;
        }
      }
      setIntakeDone(true);
      setChips([]);
    },
    onAlreadyComplete: () => {
      setIntakeDone(true);
      setChips([]);
    },
  });

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    (async () => {
      const fresh = forceNewIntake.get();
      if (!fresh) {
        try {
          const s = await patientApi.intakeStatus();
          if (s?.has_complete_intake && !s?.has_open_intake) {
            router.replace("/patient/home");
            return;
          }
        } catch {
          /* start will resume or open as needed */
        }
      } else {
        activeSession.clear();
      }
      call.startChat?.();
    })();
  }, [call, router]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, pending, intakeDone]);

  async function submit(text) {
    const said = (text || "").trim();
    if (!said || pending || intakeDone) return;
    setDraft("");
    setChips([]);
    setPending(true);
    try {
      await call.sendText(said);
    } finally {
      setPending(false);
    }
  }

  const coverage = intakeDone ? 100 : Math.max(0, Math.min(100, call.coverage || 0));

  return (
    <PatientShell>
      <PatientBar
        left="Home"
        leftHref="/patient/home"
        muted
        showProgress
        sessionId={call.sessionId || activeSession.get()}
      />

      <div className="flex-1 overflow-y-auto px-5">
        <div className="flex flex-col gap-2.5 pb-4">
          {messages.length === 0 && !pending && !intakeDone && (
            <div className="pt-6 text-center">
              <p className="type-support text-dim leading-relaxed">
                Type whatever is on your mind to begin. There is no right answer to anything Karma
                asks.
              </p>
            </div>
          )}

          {messages.map((m, i) => (
            <div
              key={i}
              className={m.from === "me" ? "self-end max-w-[82%]" : "self-start max-w-[86%]"}
            >
              <div
                className={`px-4 py-3 type-body leading-snug rounded-xl ${
                  m.from === "me"
                    ? "bg-action text-action-fg rounded-br-sm font-medium"
                    : "bg-panel border border-line text-fg rounded-bl-sm"
                }`}
              >
                {m.text}
              </div>
            </div>
          ))}

          {pending && (
            <div className="self-start max-w-[86%]">
              <div className="px-4 py-3 rounded-xl rounded-bl-sm bg-panel border border-line flex gap-1.5 items-center" aria-live="polite" aria-label="Karma is typing">
                {[0, 1, 2].map((i) => (
                  <span
                    key={i}
                    className="w-1.5 h-1.5 rounded-full bg-faint animate-pulse"
                    style={{ animationDelay: `${i * 0.18}s` }}
                  />
                ))}
              </div>
            </div>
          )}

          {!pending && !intakeDone && chips.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-1">
              {chips.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => submit(c)}
                  className="px-3.5 py-2.5 min-h-[44px] rounded-md border border-line2 bg-panel text-[15px] text-fg hover:border-action hover:bg-accent"
                >
                  {c}
                </button>
              ))}
            </div>
          )}

          {call.error && (
            <div role="alert" className="rounded-lg border border-[color:var(--color-danger)] bg-[color:var(--color-danger-bg)] px-4 py-3 mt-1">
              <p className="type-support text-[color:var(--color-danger)] leading-relaxed">{call.error}</p>
            </div>
          )}

          <div ref={endRef} />
        </div>
      </div>

      <div className="px-5 pb-6 pt-2 shrink-0">
        <div className="mb-3">
          <div className="flex items-center justify-between gap-3 mb-1.5">
            <p className="type-meta">Evaluation</p>
            <p className="font-mono type-meta tabular-nums" aria-live="polite">
              {Math.round(coverage)}% complete
            </p>
          </div>
          <div
            className="h-1.5 rounded-full bg-panel3 overflow-hidden"
            role="progressbar"
            aria-valuenow={Math.round(coverage)}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Evaluation progress"
          >
            <div
              className="h-full rounded-full bg-action transition-[width] duration-300"
              style={{ width: `${coverage}%` }}
            />
          </div>
        </div>

        {intakeDone ? (
          <div className="space-y-2.5">
            <p className="text-center type-support text-dim leading-relaxed px-2">
              This intake is complete. Your clinician has what they need before your visit.
            </p>
            <Link href="/patient/home" className="block">
              <button type="button" className="pill pill-primary w-full">
                Back to home
              </button>
            </Link>
          </div>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submit(draft);
            }}
            className="composer-shell flex items-center gap-2.5 px-3 py-2 bg-panel border border-line rounded-xl transition-[border-color,box-shadow]"
          >
            <input
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="Write it your own way"
              disabled={pending}
              aria-label="Your message"
              className="composer-input flex-1 bg-transparent type-body placeholder:text-faint min-w-0 disabled:opacity-60 py-2"
            />
            <button
              type="submit"
              aria-label="Send"
              disabled={pending || !draft.trim()}
              className="w-11 h-11 rounded-md bg-action text-action-fg grid place-items-center shrink-0 disabled:opacity-40"
            >
              <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
                <path
                  d="M7 11V3M3.5 6.5L7 3l3.5 3.5"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  fill="none"
                  strokeLinecap="round"
                />
              </svg>
            </button>
          </form>
        )}
      </div>
    </PatientShell>
  );
}
