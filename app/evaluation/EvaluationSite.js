"use client";

import Link from "next/link";
import ArchFlow from "@/components/evaluation/ArchFlow";
import Reveal from "@/components/evaluation/Reveal";
import "./evaluation.css";

const PROBLEMS = [
  [
    "Unstructured narrative",
    "Mood history arrives as free text. Clinicians must manually extract symptom presence, duration, and impairment.",
  ],
  [
    "Untraced decisions",
    "Provisional formulation is hard to audit without a per-question value and evidence quote.",
  ],
  [
    "Safety mid-flow",
    "Risk language can appear outside the safety block. Routing must interrupt the mood bank when needed.",
  ],
];

const PIPELINE = [
  ["POST /api/chat", "Patient turn enters via Next.js proxy to FastAPI."],
  ["normalize()", "LLM maps reply → PRESENT | ABSENT | YES | NO | days + quote."],
  ["features[qid]", "Store only the current QID. No raw-chat rule reads."],
  ["route()", "Deterministic next QID: depression, bipolar, or SR ladder."],
  ["packet", "Clinician console gets features, evidence, provisional path."],
];

const CONTRACT = [
  ["qid", "string", "Approved bank question id"],
  ["value", "enum", "PRESENT · ABSENT · YES · NO · int days · UNSURE"],
  ["evidence", "string", "Verbatim span from the patient reply"],
  ["next_qid", "string|null", "Router output for the following turn"],
];

const STACK = [
  ["Client", "Next.js App Router, React, Tailwind"],
  ["API edge", "Next.js /api reverse-proxy → FastAPI"],
  ["Interview", "Python session engine + Mood MVP Q-bank"],
  ["Normalizer", "OpenRouter / Azure OpenAI JSON schema"],
  ["Rules", "Deterministic MDE / bipolar / SR ladder"],
  ["Persistence", "Supabase Postgres (intakes, memory, sign-offs)"],
  ["Hosting", "Vercel (web) · Railway (API)"],
];

const EVALS = [
  ["eval/mdd", "Unipolar depression path with clean exclusions."],
  ["eval/bipolar-ii", "Current MDE + past hypomania features."],
  ["eval/incomplete", "UNSURE exclusion keeps formulation open."],
  ["eval/safety", "Mid-flow interrupt into SR02 to SR13 ladder."],
];

export default function EvaluationSite() {
  return (
    <div className="pitch-page font-sans">
      <nav className="pitch-nav">
        <Link href="/evaluation" className="flex items-center gap-2.5 no-underline">
          <span className="w-7 h-7 rounded-[8px] bg-clay text-panel grid place-items-center font-mono text-[11px] font-bold">
            K
          </span>
          <span className="font-serif text-[22px] leading-none text-fg">Karma AI</span>
        </Link>
        <div className="pitch-nav-links">
          <a href="#problem">Problem</a>
          <a href="#pipeline">Pipeline</a>
          <a href="#architecture">Architecture</a>
          <a href="#stack">Stack</a>
          <a href="#evals">Evals</a>
        </div>
        <div className="flex items-center gap-2">
          <a
            href="https://github.com/magancodes/mental-health-ai"
            className="pill pill-ghost pill-sm hidden sm:inline-flex no-underline"
            target="_blank"
            rel="noreferrer"
          >
            GitHub
          </a>
          <Link href="/" className="pill pill-lime pill-sm no-underline">
            Open app
          </Link>
        </div>
      </nav>

      <header className="pitch-hero pitch-hero-tech">
        <div className="pitch-hero-wash" aria-hidden />
        <div className="pitch-hero-grid" aria-hidden />

        <div className="pitch-hero-inner">
          <div className="pitch-hero-copy">
            <p className="eyebrow text-lime">B.Tech · system brief</p>
            <h1 className="pitch-hero-brand">Karma AI</h1>
            <p className="pitch-hero-headline">
              Free text in. <em>Typed features</em> out.
            </p>
            <p className="pitch-hero-line">
              Mood pre-consultation engine: normalize each reply, route the Q-bank, hand
              clinicians an evidence-linked packet.
            </p>
            <div className="pitch-hero-actions">
              <a href="#architecture" className="pill pill-lime no-underline">
                Watch one turn
              </a>
              <Link href="/" className="pill pill-ghost no-underline">
                Open the app
              </Link>
            </div>
            <div className="pitch-hero-meta">
              <span>LLM normalize</span>
              <span>Rules on features</span>
              <span>SR interrupt</span>
            </div>
          </div>

          <div className="pitch-hero-preview">
            <div className="pitch-hero-phone">
              <div className="pitch-hero-phone-bar">
                <span className="mark">K</span>
                <span className="font-mono text-[10px] tracking-[0.14em] uppercase text-faint">
                  Chat
                </span>
                <span className="ml-auto font-mono text-[10px] tracking-[0.08em] text-lime">
                  D01
                </span>
              </div>
              <div className="pitch-hero-thread">
                <div className="pitch-hero-bubble them">
                  Have you been feeling unusually low, sad, empty or hopeless compared with
                  how you normally feel?
                </div>
                <div className="pitch-hero-bubble me">
                  Yes. I&apos;m sad and empty most of the day.
                </div>
              </div>
            </div>

            <div className="pitch-hero-float">
              <span className="qid">D01</span>
              <div>
                <span className="val">Present</span>
              </div>
              <p className="ev">
                Evidence: &ldquo;sad and empty most of the day&rdquo;
              </p>
            </div>
          </div>
        </div>
      </header>

      <section className="pitch-section" id="problem">
        <div className="pitch-wrap">
          <Reveal>
            <p className="eyebrow">01 / Problem</p>
            <h2 className="font-serif text-[34px] sm:text-[42px] leading-[1.05] mt-3 max-w-[18ch]">
              Intake without a typed contract
            </h2>
            <p className="text-[14px] text-dim leading-relaxed mt-3 max-w-[48ch]">
              Outpatient mood assessment needs DSM-aligned structure. Patients speak freely.
              Without a normalize → store → route loop, the clinician console stays narrative-only.
            </p>
          </Reveal>
          <div className="grid gap-3 mt-8 md:grid-cols-3">
            {PROBLEMS.map(([title, body], i) => (
              <Reveal key={title} delay={i * 0.05}>
                <div className="panelc h-full">
                  <p className="font-mono text-[10px] tracking-[0.14em] uppercase text-lime">
                    {String(i + 1).padStart(2, "0")}
                  </p>
                  <h3 className="font-serif text-[22px] leading-tight mt-3">{title}</h3>
                  <p className="text-[13px] text-dim leading-relaxed mt-2">{body}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      <section className="pitch-section" id="pipeline">
        <div className="pitch-wrap">
          <Reveal>
            <p className="eyebrow">02 / Pipeline</p>
            <h2 className="font-serif text-[34px] sm:text-[42px] leading-[1.05] mt-3 max-w-[16ch]">
              Turn contract
            </h2>
            <p className="text-[14px] text-dim leading-relaxed mt-3 max-w-[48ch]">
              Each patient turn answers exactly one QID. Downstream logic never sees the
              transcript. It reads <span className="text-fg font-mono text-[12px]">features</span> only.
            </p>
          </Reveal>

          <div className="grid gap-3 mt-8 lg:grid-cols-2">
            <div className="grid gap-3">
              {PIPELINE.map(([title, body], i) => (
                <Reveal key={title} delay={i * 0.03}>
                  <div className="panelc flex gap-4 items-start">
                    <span className="font-mono text-[10px] tracking-[0.12em] text-lime shrink-0 pt-1">
                      {String(i + 1).padStart(2, "0")}
                    </span>
                    <div>
                      <h3 className="font-mono text-[13px] tracking-[0.04em] text-fg">{title}</h3>
                      <p className="text-[13px] text-dim mt-1.5 leading-relaxed">{body}</p>
                    </div>
                  </div>
                </Reveal>
              ))}
            </div>

            <Reveal delay={0.08}>
              <div className="panelc h-full overflow-hidden">
                <p className="font-mono text-[10px] tracking-[0.14em] uppercase text-faint mb-4">
                  normalize response schema
                </p>
                <pre className="font-mono text-[11px] sm:text-[12px] leading-[1.55] text-dim overflow-x-auto m-0 whitespace-pre">{`{
  "qid": "MDD02",
  "value": "PRESENT",
  "evidence": "I have felt empty for weeks",
  "confidence": 0.86
}`}</pre>
                <div className="mt-5 border-t border-line pt-4 grid gap-2">
                  {CONTRACT.map(([field, type, note]) => (
                    <div
                      key={field}
                      className="grid grid-cols-[5.5rem_4.5rem_1fr] gap-2 text-[11px] font-mono"
                    >
                      <span className="text-lime">{field}</span>
                      <span className="text-faint">{type}</span>
                      <span className="text-dim normal-case tracking-normal font-sans text-[12px]">
                        {note}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </Reveal>
          </div>
        </div>
      </section>

      <section className="pitch-section" id="architecture">
        <div className="pitch-wrap">
          <Reveal>
            <p className="eyebrow">03 / Architecture</p>
            <h2 className="font-serif text-[34px] sm:text-[42px] leading-[1.05] mt-3 max-w-[18ch]">
              One turn, end to end
            </h2>
            <p className="text-[14px] text-dim leading-relaxed mt-3 mb-7 max-w-[48ch]">
              Patient chat sends a reply. Watch it become a typed feature and land on the clinician record.
            </p>
          </Reveal>
          <Reveal delay={0.06}>
            <ArchFlow />
          </Reveal>
        </div>
      </section>

      <section className="pitch-section" id="stack">
        <div className="pitch-wrap">
          <Reveal>
            <p className="eyebrow">04 / Stack</p>
            <h2 className="font-serif text-[34px] sm:text-[42px] leading-[1.05] mt-3">
              Implementation surface
            </h2>
            <p className="text-[14px] text-dim leading-relaxed mt-3 max-w-[48ch]">
              LLM is constrained to normalization and safety scan. Formulation is rule-based and assistive.
            </p>
          </Reveal>
          <div className="mt-7 border-t border-line">
            {STACK.map(([k, v]) => (
              <Reveal key={k}>
                <div className="grid grid-cols-[8.5rem_1fr] sm:grid-cols-[10rem_1fr] gap-3 sm:gap-4 py-4 border-b border-line">
                  <span className="font-mono text-[10px] tracking-[0.12em] uppercase text-lime pt-1.5">
                    {k}
                  </span>
                  <span className="font-serif text-[20px] sm:text-[24px] leading-tight text-fg">
                    {v}
                  </span>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      <section className="pitch-section" id="evals">
        <div className="pitch-wrap">
          <Reveal>
            <p className="eyebrow">05 / Evaluation scripts</p>
            <h2 className="font-serif text-[34px] sm:text-[42px] leading-[1.05] mt-3 max-w-[16ch]">
              Fixed patient traces
            </h2>
            <p className="text-[14px] text-dim leading-relaxed mt-3 max-w-[48ch]">
              Same engine, different feature trajectories. Used to demonstrate routing and safety.
            </p>
          </Reveal>
          <div className="grid gap-3 mt-8 sm:grid-cols-2">
            {EVALS.map(([id, body], i) => (
              <Reveal key={id} delay={i * 0.04}>
                <div className="panelc">
                  <p className="font-mono text-[11px] tracking-[0.06em] text-lime">{id}</p>
                  <p className="text-[13px] text-dim mt-2 leading-relaxed">{body}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      <section className="pitch-section">
        <div className="pitch-wrap">
          <Reveal>
            <div className="rounded-card bg-panel border border-line px-6 py-10 sm:px-10 sm:py-12">
              <p className="font-mono text-[10px] tracking-[0.16em] uppercase text-lime">
                Invariant
              </p>
              <h2 className="font-serif text-[32px] sm:text-[42px] leading-[1.05] mt-3 max-w-[18ch]">
                Rules never read raw chat
              </h2>
              <p className="text-[14px] text-dim leading-relaxed mt-3 max-w-[44ch]">
                Normalization produces typed features + evidence. Routing and provisional path
                are deterministic over that store. Clinician remains the decision-maker.
              </p>
              <div className="flex flex-wrap gap-2.5 mt-7">
                <Link href="/" className="pill pill-lime no-underline">
                  Open the app
                </Link>
                <a
                  href="https://github.com/magancodes/mental-health-ai"
                  className="pill pill-ghost no-underline"
                  target="_blank"
                  rel="noreferrer"
                >
                  Repository
                </a>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      <footer className="px-5 sm:px-10 py-8 flex flex-wrap justify-between gap-3 border-t border-line">
        <span className="font-serif text-[20px] text-fg">Karma AI</span>
        <span className="font-mono text-[10px] tracking-[0.12em] uppercase text-faint">
          B.Tech · normalize · route · record
        </span>
      </footer>
    </div>
  );
}
