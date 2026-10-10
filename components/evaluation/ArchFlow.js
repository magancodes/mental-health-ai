"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useEffect, useState } from "react";

const QUESTION =
  "Have you been feeling unusually low, sad, empty or hopeless compared with how you normally feel?";
const REPLY =
  "Yes. I'm sad and empty most of the day, and it's different from my usual self.";
const EVIDENCE = "sad and empty most of the day";

const STAGES = [
  { id: "send", label: "Patient send", hint: "lime bubble → /api" },
  { id: "proxy", label: "API proxy", hint: "Next.js → FastAPI" },
  { id: "interview", label: "Interview", hint: "bind turn to D01" },
  { id: "normalize", label: "Normalize", hint: "LLM → typed feature" },
  { id: "rules", label: "Rules", hint: "features → next_qid" },
  { id: "store", label: "Postgres", hint: "persist intake row" },
  { id: "clinician", label: "Clinician", hint: "packet + evidence" },
];

const CYCLE_MS = 1600;

export default function ArchFlow({ className = "" }) {
  const reduce = useReducedMotion();
  const [stage, setStage] = useState(0);
  const [cycle, setCycle] = useState(0);

  useEffect(() => {
    if (reduce) return undefined;
    const id = window.setInterval(() => {
      setStage((s) => {
        const next = (s + 1) % STAGES.length;
        if (next === 0) setCycle((c) => c + 1);
        return next;
      });
    }, CYCLE_MS);
    return () => window.clearInterval(id);
  }, [reduce]);

  const current = STAGES[stage];
  const packetOn = stage >= 1 && stage <= 5;
  const showNorm = stage >= 3;
  const showClinician = stage >= 6;
  const highlight = current.id;

  return (
    <div className={`proto ${className}`} aria-label="Prototype request animation">
      <div className="proto-top">
        <div>
          <p className="proto-kicker">Live turn</p>
          <p className="proto-title">Message → feature → record</p>
        </div>
        <div className="proto-status">
          <span className="proto-dot" />
          <span>
            {String(stage + 1).padStart(2, "0")} · <strong>{current.label}</strong>
          </span>
        </div>
      </div>

      <div className="proto-rail" aria-hidden>
        <div
          className="proto-rail-fill"
          style={{ width: `${((stage + 1) / STAGES.length) * 100}%` }}
        />
      </div>

      <div className="proto-stage-row">
        {STAGES.map((s, i) => (
          <button
            key={s.id}
            type="button"
            className={`proto-chip${i === stage ? " is-on" : ""}${i < stage ? " is-done" : ""}`}
            onClick={() => setStage(i)}
          >
            {s.label}
          </button>
        ))}
      </div>

      <div className="proto-board">
        {/* Patient phone */}
        <div className={`proto-phone${highlight === "send" ? " is-hot" : ""}`}>
          <div className="proto-phone-bar">
            <span className="proto-mark">K</span>
            <span className="font-mono text-[10px] tracking-[0.14em] uppercase text-faint">
              Chat
            </span>
            <span className="proto-qid">D01</span>
          </div>

          <div className="proto-thread">
            <div className="proto-bubble them">{QUESTION}</div>

            <motion.div
              key={`reply-${cycle}`}
              className="proto-bubble me"
              initial={reduce ? false : { opacity: 0, y: 16, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
            >
              {REPLY}
            </motion.div>
          </div>

          <div className="proto-composer">
            <div className="proto-chips">
              <span className="proto-chip-pill is-active">Yes, I&apos;ve been low</span>
              <span className="proto-chip-pill">No, not really</span>
            </div>
            <div className="proto-input-row">
              <span className="proto-input-fake">Type a reply…</span>
              <span className={`proto-send${stage === 0 ? " is-flash" : ""}`}>↑</span>
            </div>
          </div>
        </div>

        {/* Pipeline middle */}
        <div className="proto-pipe">
          <p className="proto-pipe-label">Control plane</p>

          <div className="proto-nodes">
            {[
              ["proxy", "API proxy", "/api/chat"],
              ["interview", "Interview", "qid = D01"],
              ["normalize", "Normalizer", "JSON mode"],
              ["rules", "Rules", "next_qid"],
              ["store", "Postgres", "features[]"],
            ].map(([id, title, sub]) => (
              <div
                key={id}
                className={`proto-node${highlight === id ? " is-on" : ""}${
                  STAGES.findIndex((s) => s.id === id) < stage ? " is-lit" : ""
                }`}
              >
                <span className="proto-node-title">{title}</span>
                <span className="proto-node-sub">{sub}</span>
              </div>
            ))}
          </div>

          <AnimatePresence mode="wait">
            {packetOn ? (
              <motion.div
                key={highlight}
                className="proto-packet"
                initial={reduce ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.3 }}
              >
                <span className="proto-packet-tag">payload</span>
                <code>
                  {highlight === "normalize" || showNorm
                    ? `{ qid: "D01", value: "PRESENT" }`
                    : `{ text: "Yes. I'm sad and empty…" }`}
                </code>
              </motion.div>
            ) : (
              <motion.div
                key="hint"
                className="proto-packet is-idle"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
              >
                <span className="proto-packet-tag">waiting</span>
                <code>patient turn</code>
              </motion.div>
            )}
          </AnimatePresence>

          <AnimatePresence>
            {showNorm ? (
              <motion.pre
                key="json"
                className="proto-json"
                initial={reduce ? false : { opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0 }}
              >
{`{
  "qid": "D01",
  "value": "PRESENT",
  "evidence": "${EVIDENCE}"
}`}
              </motion.pre>
            ) : null}
          </AnimatePresence>
        </div>

        {/* Clinician panel */}
        <div className={`proto-console${highlight === "clinician" || showClinician ? " is-hot" : ""}`}>
          <div className="proto-console-bar">
            <span className="font-mono text-[10px] tracking-[0.14em] uppercase text-faint">
              Record
            </span>
            <span className="proto-tag">Mood MVP</span>
          </div>

          <p className="font-serif text-[22px] leading-tight text-fg mt-3 mb-1">Meera Sen</p>
          <p className="font-mono text-[10px] tracking-[0.1em] uppercase text-dim mb-4">
            Provisional · review
          </p>

          <div className="proto-feature">
            <div className="proto-feature-head">
              <span className="font-mono text-[10px] text-lime">D01</span>
              <span
                className={`proto-value${showClinician ? " is-on" : ""}`}
              >
                {showClinician ? "PRESENT" : "—"}
              </span>
            </div>
            <p className="proto-evidence">
              {showClinician ? (
                <>
                  Evidence: <em>&ldquo;{EVIDENCE}&rdquo;</em>
                </>
              ) : (
                <span className="text-faint">Waiting for normalized feature…</span>
              )}
            </p>
          </div>

          <div className="proto-feature is-dim">
            <div className="proto-feature-head">
              <span className="font-mono text-[10px] text-faint">D02</span>
              <span className="proto-value">pending</span>
            </div>
            <p className="proto-evidence text-faint">next_qid after rules</p>
          </div>

          <AnimatePresence>
            {showClinician ? (
              <motion.p
                className="proto-path"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
              >
                Path updating from stored features only
              </motion.p>
            ) : null}
          </AnimatePresence>
        </div>
      </div>

      <p className="proto-note">{current.hint} · rules never read raw chat</p>
    </div>
  );
}
