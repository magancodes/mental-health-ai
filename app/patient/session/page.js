"use client";

import { useEffect, useRef, useState } from "react";
import PeriodAnswerForm from "@/components/PeriodAnswerForm";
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
  const [answerForm, setAnswerForm] = useState(null);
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
    onOpening: (text, id, nextChips, session) => {
      activeSession.set(id);
      setMessages([{ from: "them", text }]);
      setChips(nextChips || []);
      setAnswerForm(session?.answer_form || null);
    },
    onResume: (turns, session, nextChips) => {
      setAnswerForm(session?.answer_form || null);
      const id = session?.id;
      if (id) activeSession.set(id);
      const fromServer = turnsToMessages(turns);
      setMessages(fromServer.length ? fromServer : []);
      setChips(nextChips || []);
      if (session?.complete) setIntakeDone(true);
    },
    onTurn: ({ patient, assistant, chips: next, done, session }) => {
      setAnswerForm(session?.answer_form || null);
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
              <p className="text-[12.5px] text-dim leading-relaxed">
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
                className={`px-4 py-3 text-[13.5px] leading-snug rounded-[20px] ${
                  m.from === "me"
                    ? "bg-clay text-panel rounded-br-[7px] font-medium"
                    : "bg-panel2 text-fg rounded-bl-[7px]"
                }`}
              >
                {m.text}
              </div>
            </div>
          ))}

          {pending && (
            <div className="self-start max-w-[86%]">
              <div className="px-4 py-3 rounded-[20px] rounded-bl-[7px] bg-panel2 flex gap-1.5 items-center">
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

          {intakeDone ? <p className="text-[13px] text-dim">Your interview answers are complete. Your clinician will review the findings and any remaining uncertainties.</p> : null}
          {!intakeDone && answerForm ? <PeriodAnswerForm key={`${answerForm.question_id}-${answerForm.context_hash}`} form={answerForm} busy={pending} onSubmit={submit} /> : null}
          {!pending && !intakeDone && !answerForm && chips.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-1">
              {chips.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => submit(c)}
                  className="px-3.5 py-2 rounded-full border border-line2 bg-panel2 text-[12.5px] text-fg hover:border-lime/50 hover:bg-lime/10"
                >
                  {c}
                </button>
              ))}
            </div>
          )}

          {call.error && (
            <div className="rounded-card border border-alarm/40 bg-alarm/[0.07] px-4 py-3 mt-1">
              <p className="text-[12px] text-fg/85 leading-relaxed">{call.error}</p>
            </div>
          )}

          <div ref={endRef} />
        </div>
      </div>

      <div className="px-5 pb-6 pt-2 shrink-0">
        <div className="mb-3">
          <div className="flex items-center justify-between gap-3 mb-1.5">
            <p className="font-mono text-[9.5px] tracking-[0.1em] uppercase text-faint">
              Evaluation
            </p>
            <p className="font-mono text-[10px] text-dim tabular-nums">
              {Math.round(coverage)}% complete
            </p>
          </div>
          <div className="h-1.5 rounded-full bg-panel3 overflow-hidden">
            <div
              className="h-full rounded-full bg-lime transition-[width] duration-300"
              style={{ width: `${coverage}%` }}
            />
          </div>
        </div>

        {intakeDone ? (
          <div className="space-y-2.5">
            <p className="text-center text-[12px] text-dim leading-relaxed px-2">
              This intake is complete. Your clinician has what they need before your visit.
            </p>
            <Link href="/patient/home">
              <button type="button" className="pill pill-lime w-full">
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
            className="flex items-center gap-2.5 px-3 py-2.5 bg-panel2 rounded-[32px]"
          >
            <input
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="Write it your own way"
              disabled={pending}
              className="flex-1 bg-transparent outline-none text-[13.5px] placeholder:text-faint min-w-0 disabled:opacity-60"
            />
            <button
              type="submit"
              aria-label="Send"
              disabled={pending || !draft.trim()}
              className="w-9 h-9 rounded-full bg-panel3 grid place-items-center shrink-0 disabled:opacity-40"
            >
              <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
                <path
                  d="M7 11V3M3.5 6.5L7 3l3.5 3.5"
                  stroke="#2A211A"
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
