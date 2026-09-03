"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import { chatSeed, followUps } from "@/lib/data";

const bars = [24, 48, 84, 36, 116, 60, 140, 80, 108, 44, 72, 32, 56, 20, 32, 12];

function Toggle({ mode, setMode }) {
  return (
    <div className="flex p-1 bg-panel2 rounded-[30px] gap-1">
      {["call", "chat"].map((m) => {
        const on = mode === m;
        return (
          <button
            key={m}
            onClick={() => setMode(m)}
            className={`flex-1 h-11 rounded-[26px] font-mono text-[11px] tracking-[0.12em] uppercase font-bold transition-colors ${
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
  const [live, setLive] = useState(false);
  const [messages, setMessages] = useState(chatSeed);
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState("");
  const [done, setDone] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    if (mode === "chat") endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, mode]);

  const lastQuestion = [...messages].reverse().find((m) => m.from === "them")?.text || "";
  const lastAnswer = [...messages].reverse().find((m) => m.from === "me")?.text || "";
  const answered = messages.filter((m) => m.from === "me").length + 18;

  function advance(answer, isGate) {
    if (isGate && answer === "Yes, sometimes") {
      router.push("/patient/safety");
      return;
    }
    const next = followUps[step];
    setMessages((prev) => {
      const stripped = prev.map((m, i) => (i === prev.length - 1 ? { ...m, chips: undefined } : m));
      const out = [...stripped, { from: "me", text: answer }];
      if (next) out.push({ from: "them", ...next });
      else out.push({ from: "them", text: "That is everything I need for today. Dr. Ghosh will see all of this before Thursday." });
      return out;
    });
    if (next) setStep(step + 1);
    else setDone(true);
  }

  const activeChips = messages[messages.length - 1]?.chips;
  const gate = messages[messages.length - 1]?.gate;

  return (
    <PatientShell>
      <PatientBar left={live ? "Live 04:12" : "Journal"} muted={!live} />

      <div className="px-5 pb-3 shrink-0">
        <Toggle
          mode={mode}
          setMode={(m) => {
            setMode(m);
            if (m === "chat") setLive(false);
          }}
        />
      </div>

      {mode === "call" && !live && (
        <div className="flex-1 flex flex-col justify-between px-5 pb-8">
          <div className="pt-4">
            <p className="eyebrow">Session 2 of your intake</p>
            <h1 className="font-serif text-[42px] leading-[1.05] mt-3">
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
            <p className="text-[13px] text-dim text-center leading-relaxed mb-4">
              Karma will speak, you answer out loud.
              <br />
              Switch to typing whenever you want.
            </p>
            <button onClick={() => setLive(true)} className="pill pill-lime w-full">
              Start the call
            </button>
            <p className="font-mono text-[10px] text-faint text-center mt-3.5 tracking-[0.08em]">
              Last session ended 3 days ago at question 22
            </p>
          </div>
        </div>
      )}

      {mode === "call" && live && (
        <div className="flex-1 flex flex-col justify-between px-5 pb-8">
          <div className="text-center pt-3">
            <p className="eyebrow">Karma is speaking</p>
            <h1 className="font-serif text-[32px] leading-[1.12] mt-4">{lastQuestion}</h1>
          </div>

          <div className="wf flex items-center justify-center gap-[7px] h-[170px]" aria-hidden="true">
            {bars.map((h, i) => (
              <span
                key={i}
                style={{ height: `${h}px`, animationDelay: `${i * 0.07}s` }}
                className={`w-[7px] rounded-full ${i < 6 ? "bg-lime" : i < 10 ? "bg-purple" : "bg-pink"}`}
              />
            ))}
          </div>

          <div>
            <div className="rounded-card bg-panel2 px-4 py-4 mb-5">
              <p className="eyebrow mb-2">You said</p>
              <p className="text-[15px] text-dim leading-relaxed">{lastAnswer || "Listening."}</p>
            </div>

            <div className="flex gap-3 items-center">
              <button aria-label="Mute" className="pill pill-dark w-16 h-16 rounded-full px-0 shrink-0">
                <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
                  <rect x="7" y="3" width="6" height="10" rx="3" fill="#F4F2ED" />
                  <path d="M4.5 9.5a5.5 5.5 0 0 0 11 0M10 15v2.5" stroke="#F4F2ED" strokeWidth="1.6" fill="none" strokeLinecap="round" />
                </svg>
              </button>
              <button onClick={() => setMode("chat")} className="pill pill-ghost flex-1 px-3">
                Switch to typing
              </button>
              <button
                onClick={() => setLive(false)}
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

      {mode === "chat" && (
        <>
          <div className="flex-1 overflow-y-auto px-5">
            <div className="flex flex-col gap-2.5 pb-4">
              <p className="font-mono text-[10px] text-faint text-center tracking-[0.12em] py-2">Today 9:32</p>
              {messages.map((m, i) => (
                <div key={i} className={m.from === "me" ? "self-end max-w-[82%]" : "self-start max-w-[86%]"}>
                  <div
                    className={`px-4 py-3 text-[14.5px] leading-snug rounded-[20px] ${
                      m.from === "me"
                        ? "bg-lime text-ink rounded-br-[7px] font-medium"
                        : "bg-panel2 text-fg rounded-bl-[7px]"
                    }`}
                  >
                    {m.text}
                  </div>
                </div>
              ))}

              {activeChips && (
                <div className="flex flex-wrap gap-2 mt-1">
                  {activeChips.map((c) => (
                    <button
                      key={c}
                      onClick={() => advance(c, gate)}
                      className="px-4 py-2.5 border border-line2 rounded-[20px] text-[13.5px] text-fg hover:bg-white/5"
                    >
                      {c}
                    </button>
                  ))}
                </div>
              )}

              {done && (
                <Link href="/patient/done" className="mt-3">
                  <button className="pill pill-lime w-full">Finish session</button>
                </Link>
              )}
              <div ref={endRef} />
            </div>
          </div>

          <div className="px-5 pb-6 pt-2 shrink-0">
            <div className="rounded-card border border-line px-3.5 py-3 mb-3 flex items-center gap-2.5">
              <span className="w-2 h-2 rounded-full bg-green shrink-0" />
              <p className="text-[12px] text-dim">
                You have answered {answered} questions. Around 6 minutes left.
              </p>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!draft.trim()) return;
                advance(draft.trim(), gate);
                setDraft("");
              }}
              className="flex items-center gap-2.5 px-3 py-2.5 bg-panel2 rounded-[32px]"
            >
              <span className="w-9 h-9 rounded-full bg-pink grid place-items-center shrink-0" aria-hidden="true">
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
                placeholder="Or write it your own way"
                className="flex-1 bg-transparent outline-none text-[14.5px] placeholder:text-faint min-w-0"
              />
              <button type="submit" aria-label="Send" className="w-9 h-9 rounded-full bg-panel3 grid place-items-center shrink-0">
                <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
                  <path d="M7 11V3M3.5 6.5L7 3l3.5 3.5" stroke="#F4F2ED" strokeWidth="1.8" fill="none" strokeLinecap="round" />
                </svg>
              </button>
            </form>
          </div>
        </>
      )}
    </PatientShell>
  );
}
