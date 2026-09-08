"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import Waveform from "@/components/Waveform";
import useVoiceCall from "@/lib/useVoiceCall";
import { activeSession, lang } from "@/lib/api";
import { DEFAULT_LANGUAGE } from "@/lib/languages";

const STATUS = {
  idle: "Ready when you are",
  connecting: "Connecting",
  listening: "Listening",
  capturing: "I'm listening",
  thinking: "One moment",
  speaking: "Karma is speaking",
  ended: "Session complete",
};

function clock(seconds) {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function Toggle({ mode, setMode }) {
  return (
    <div className="flex p-1 bg-panel2 rounded-[30px] gap-1">
      {["call", "chat"].map((m) => {
        const on = mode === m;
        return (
          <button
            key={m}
            onClick={() => setMode(m)}
            className={`flex-1 h-11 rounded-[26px] font-mono text-[10px] tracking-[0.12em] uppercase font-bold transition-colors ${
              on ? (m === "call" ? "bg-lime text-ink" : "bg-cream text-ink") : "text-faint"
            }`}
          >
            {m}
          </button>
        );
      })}
    </div>
  );
}

export default function SessionPage() {
  const router = useRouter();
  const [mode, setMode] = useState("call");
  const [language, setLanguage] = useState(DEFAULT_LANGUAGE);
  const [messages, setMessages] = useState([]);
  const [chips, setChips] = useState([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);
  const endRef = useRef(null);
  // The safety flag stays raised for the rest of the session, so without this
  // guard every later turn would bounce the patient back to the safety screen.
  const gated = useRef(false);

  useEffect(() => {
    setLanguage(lang.get());
  }, []);

  const call = useVoiceCall({
    language,
    onOpening: (text, id) => {
      activeSession.set(id);
      setMessages([{ from: "them", text }]);
    },
    onTurn: ({ patient, assistant, chips: next }) => {
      setMessages((prev) => [...prev, { from: "me", text: patient }, { from: "them", text: assistant }]);
      setChips(next || []);
    },
    onSafetyGate: () => {
      if (gated.current) return;
      gated.current = true;
      call.end();
      router.push("/patient/safety");
    },
    onComplete: (result) => {
      const count = result?.session?.answered_count ?? answeredRef.current;
      router.push(`/patient/done?answers=${count}&secs=${elapsedRef.current}`);
    },
  });

  const { phase, live, reply, heard, error, analyserRef, coverage, answered, elapsed } = call;

  // onComplete reads these without needing to be re-created each turn.
  const answeredRef = useRef(0);
  const elapsedRef = useRef(0);
  answeredRef.current = answered;
  elapsedRef.current = elapsed;

  useEffect(() => {
    if (mode === "chat") endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, mode, pending]);

  // The bars should move while the patient talks, not while Karma does.
  const barsActive = phase === "listening" || phase === "capturing";

  const hint = useMemo(() => {
    if (error) return error;
    switch (phase) {
      case "speaking":
        return "Talk any time â€” I'll stop and listen.";
      case "capturing":
        return "Take your time. I'll wait for you to finish.";
      case "listening":
        return "Just start talking whenever you're ready.";
      case "thinking":
        return "Thinking about what you said.";
      case "connecting":
        return "Setting up your microphone.";
      default:
        return "";
    }
  }, [error, phase]);

  async function submit(text) {
    const said = (text || "").trim();
    if (!said || pending) return;
    setDraft("");
    setChips([]);
    setPending(true);
    // Show it immediately in chat; the hook echoes it back via onTurn, so the
    // optimistic copy is replaced rather than duplicated.
    try {
      await call.sendText(said);
    } finally {
      setPending(false);
    }
  }

  return (
    <PatientShell>
      <PatientBar
        left={live ? `Live ${clock(elapsed)}` : "Journal"}
        muted={!live}
      />

      <div className="px-5 pb-3 shrink-0">
        <Toggle
          mode={mode}
          setMode={(m) => {
            setMode(m);
            if (m === "chat" && live) call.end();
          }}
        />
      </div>

      {/* ---------- call, before it starts ---------- */}
      {mode === "call" && !live && (
        <div className="flex-1 flex flex-col justify-between px-5 pb-8">
          <div className="pt-4">
            <p className="eyebrow">Pre-consultation intake</p>
            <h1 className="font-serif text-[38.5px] leading-[1.05] mt-3">
              Talk it through,
              <br />
              at your pace.
            </h1>
          </div>

          <div className="grid place-items-center py-6">
            <svg viewBox="0 0 250 250" className="w-full max-w-[250px]" aria-hidden="true">
              <circle cx="125" cy="125" r="104" fill="none" stroke="rgba(255,255,255,.07)" />
              <circle cx="125" cy="125" r="78" fill="none" stroke="rgba(255,255,255,.07)" />
              <path d="M125 33a92 92 0 0 1 0 184z" fill="#DCF35A" />
              <path d="M125 55a70 70 0 0 0 0 140z" fill="#6B3DF5" />
              <circle cx="125" cy="125" r="30" fill="#0A0A0B" />
              <circle cx="125" cy="125" r="13" fill="#F2A3D6" />
            </svg>
          </div>

          <div>
            {error && (
              <div className="rounded-card border border-alarm/40 bg-alarm/[0.07] px-4 py-3 mb-4">
                <p className="text-[12px] text-fg/85 leading-relaxed">{error}</p>
              </div>
            )}
            <p className="text-[12px] text-dim text-center leading-relaxed mb-4">
              Karma speaks, you answer out loud. No buttons to hold â€” and you can
              cut in whenever you like.
            </p>
            <button
              onClick={() => call.start()}
              disabled={phase === "connecting"}
              className="pill pill-lime w-full disabled:opacity-50"
            >
              {phase === "connecting" ? "Connecting" : "Start the call"}
            </button>
            <p className="font-mono text-[9px] text-faint text-center mt-3.5 tracking-[0.08em]">
              Or switch to chat and type instead
            </p>
          </div>
        </div>
      )}

      {/* ---------- call, live ---------- */}
      {mode === "call" && live && (
        <div className="flex-1 flex flex-col justify-between px-5 pb-8">
          <div className="text-center pt-3">
            <p className="eyebrow">{STATUS[phase] || "In session"}</p>
            <h1 className="font-serif text-[27.5px] leading-[1.14] mt-4 min-h-[3.4em]">
              {reply || "â€¦"}
            </h1>
          </div>

          <Waveform analyserRef={analyserRef} active={barsActive} />

          <div>
            <div className="rounded-card bg-panel2 px-4 py-4 mb-4">
              <p className="eyebrow mb-2">You said</p>
              <p className="text-[14px] text-dim leading-relaxed">
                {heard || "Nothing yet â€” start whenever you want."}
              </p>
            </div>

            <div className="flex items-center justify-between gap-3 mb-4">
              <p className="text-[11px] text-faint leading-snug flex-1">{hint}</p>
              {coverage > 0 && (
                <span className="font-mono text-[9px] text-faint shrink-0 tabular-nums">
                  {Math.round(coverage)}% covered
                </span>
              )}
            </div>

            <div className="flex gap-3 items-center">
              <button
                onClick={() => setMode("chat")}
                className="pill pill-ghost flex-1 px-3"
              >
                Switch to typing
              </button>
              <button
                onClick={() => call.end()}
                aria-label="End call"
                className="pill pill-danger w-16 h-16 rounded-full px-0 shrink-0"
              >
                <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
                  <path
                    d="M4 3.5h3.5l1.4 4.2-2.1 1.4a11 11 0 0 0 4.1 4.1l1.4-2.1 4.2 1.4V16c0 .8-.7 1.5-1.5 1.5A13.5 13.5 0 0 1 2.5 5C2.5 4.2 3.2 3.5 4 3.5z"
                    fill="#fff"
                    transform="rotate(135 10 10)"
                  />
                </svg>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ---------- chat ---------- */}
      {mode === "chat" && (
        <>
          <div className="flex-1 overflow-y-auto px-5">
            <div className="flex flex-col gap-2.5 pb-4">
              {messages.length === 0 && !pending && (
                <div className="pt-6 text-center">
                  <p className="text-[12.5px] text-dim leading-relaxed">
                    Type whatever is on your mind to begin. There is no right answer
                    to anything Karma asks.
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
                        ? "bg-lime text-ink rounded-br-[7px] font-medium"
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

              {!pending && chips.length > 0 && (
                <div className="flex flex-wrap gap-2 mt-1">
                  {chips.map((c) => (
                    <button
                      key={c}
                      onClick={() => submit(c)}
                      className="px-4 py-2.5 border border-line2 rounded-[20px] text-[12.5px] text-fg hover:bg-white/5"
                    >
                      {c}
                    </button>
                  ))}
                </div>
              )}

              {error && (
                <div className="rounded-card border border-alarm/40 bg-alarm/[0.07] px-4 py-3 mt-1">
                  <p className="text-[12px] text-fg/85 leading-relaxed">{error}</p>
                </div>
              )}

              <div ref={endRef} />
            </div>
          </div>

          <div className="px-5 pb-6 pt-2 shrink-0">
            {answered > 0 && (
              <div className="rounded-card border border-line px-3.5 py-3 mb-3 flex items-center gap-2.5">
                <span className="w-2 h-2 rounded-full bg-green shrink-0" />
                <p className="text-[11px] text-dim">
                  {answered} {answered === 1 ? "answer" : "answers"} recorded
                  {coverage > 0 && ` Â· ${Math.round(coverage)}% of the core covered`}
                </p>
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                submit(draft);
              }}
              className="flex items-center gap-2.5 px-3 py-2.5 bg-panel2 rounded-[32px]"
            >
              <span
                className="w-9 h-9 rounded-full bg-pink grid place-items-center shrink-0"
                aria-hidden="true"
              >
                <svg width="16" height="16" viewBox="0 0 16 16">
                  <g fill="#0A0A0B">
                    <circle cx="5" cy="5" r="1.8" />
                    <circle cx="11" cy="5" r="1.8" />
                    <circle cx="5" cy="11" r="1.8" />
                    <circle cx="11" cy="11" r="1.8" />
                  </g>
                </svg>
              </span>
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
                    stroke="#F4F2ED"
                    strokeWidth="1.8"
                    fill="none"
                    strokeLinecap="round"
                  />
                </svg>
              </button>
            </form>
          </div>
        </>
      )}
    </PatientShell>
  );
}
