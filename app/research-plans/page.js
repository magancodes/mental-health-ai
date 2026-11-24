import Link from "next/link";
import { RESEARCH_META, MODULES } from "./catalog";
import criteriaMap from "../../docs/plans/2026-11-24-module-criteria-question-format.json";
import sources from "../../docs/plans/2026-11-24-research-sources.json";

export const metadata = {
  title: "Research plans · Karma AI",
  description:
    "Literature-backed diagnosis module plans matching the Bipolar I question and criteria format.",
};

function LiveBadge({ live }) {
  if (!live) return null;
  const tone = live.startsWith("Not")
    ? "border-line text-dim"
    : live.startsWith("Partial")
      ? "border-clay/40 text-clay"
      : "border-line text-fg";
  return (
    <span className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${tone}`}>
      {live}
    </span>
  );
}

export default function ResearchPlansPage() {
  const sourceCount = sources.sources?.length ?? 0;
  const proposed = criteriaMap.proposed_modules || {};

  return (
    <main className="min-h-screen bg-[radial-gradient(1200px_600px_at_10%_-10%,#efe2d2_0%,transparent_55%),radial-gradient(900px_500px_at_100%_0%,#d9e4dc_0%,transparent_50%),linear-gradient(180deg,#f7f1ea_0%,#efe8df_45%,#e7efe9_100%)] text-fg">
      <div className="mx-auto max-w-4xl px-6 pb-20 pt-10">
        <div className="flex items-center justify-between gap-4">
          <Link href="/" className="font-gilroy text-[12px] font-semibold text-dim hover:text-fg">
            ← Karma home
          </Link>
          <p className="font-mono text-[11px] text-dim">{RESEARCH_META.prepared}</p>
        </div>

        <header className="mt-10">
          <p className="font-gilroy text-[11px] font-semibold uppercase tracking-[0.18em] text-dim">
            Docs · research pass
          </p>
          <h1 className="font-cormorant mt-3 text-[42px] font-medium leading-[1.05] tracking-tight text-fg md:text-[52px]">
            {RESEARCH_META.title}
          </h1>
          <p className="mt-4 max-w-[54ch] font-gilroy text-[15px] leading-relaxed text-dim">
            {RESEARCH_META.baseline}
          </p>
          <p className="mt-3 inline-flex rounded-full border border-line bg-panel/70 px-3 py-1 font-gilroy text-[12px] text-dim">
            {RESEARCH_META.status}
          </p>
        </header>

        <section className="mt-12">
          <h2 className="font-gilroy text-[13px] font-semibold uppercase tracking-[0.14em] text-dim">
            Research method
          </h2>
          <ul className="mt-4 space-y-2">
            {RESEARCH_META.method.map((item) => (
              <li key={item} className="flex gap-3 font-gilroy text-[14px] leading-relaxed text-fg">
                <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-clay" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
          <p className="mt-4 font-gilroy text-[13px] text-dim">
            {sourceCount} verified sources recorded in{" "}
            <code className="font-mono text-[12px]">docs/plans/2026-11-24-research-sources.json</code>
            . Full markdown plans are in the repository under{" "}
            <code className="font-mono text-[12px]">docs/plans/</code>.
          </p>
        </section>

        <section className="mt-14">
          <h2 className="font-gilroy text-[13px] font-semibold uppercase tracking-[0.14em] text-dim">
            Module plans
          </h2>
          <div className="mt-5 space-y-4">
            {MODULES.map((mod) => (
              <article
                key={mod.id}
                className="border-t border-line/80 bg-transparent pt-5 first:border-t-0 first:pt-0"
              >
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-2">
                  <h3 className="font-cormorant text-[28px] font-medium leading-none text-fg">
                    {mod.name}
                  </h3>
                  <LiveBadge live={mod.live} />
                </div>
                <p className="mt-2 font-mono text-[11px] text-dim">{mod.file}</p>
                <p className="mt-3 max-w-[60ch] font-gilroy text-[14px] leading-relaxed text-fg/90">
                  {mod.summary}
                </p>
                {mod.literature?.length ? (
                  <div className="mt-4">
                    <p className="font-gilroy text-[11px] font-semibold uppercase tracking-[0.12em] text-dim">
                      From papers
                    </p>
                    <ul className="mt-2 space-y-1.5">
                      {mod.literature.map((line) => (
                        <li key={line} className="font-gilroy text-[13px] leading-relaxed text-dim">
                          {line}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {mod.questionFormat ? (
                  <div className="mt-4 rounded-[18px] border border-line/70 bg-panel/50 px-4 py-3">
                    <p className="font-gilroy text-[11px] font-semibold uppercase tracking-[0.12em] text-dim">
                      Question / criteria format
                    </p>
                    <ul className="mt-2 space-y-1">
                      {mod.questionFormat.requires.map((req) => (
                        <li key={req} className="font-mono text-[12px] leading-relaxed text-fg">
                          · {req}
                        </li>
                      ))}
                    </ul>
                    <p className="mt-2 font-gilroy text-[12px] text-dim">
                      Domains: {mod.questionFormat.domains}
                    </p>
                  </div>
                ) : null}
              </article>
            ))}
          </div>
        </section>

        <section className="mt-16">
          <h2 className="font-gilroy text-[13px] font-semibold uppercase tracking-[0.14em] text-dim">
            Proposed gates (machine map)
          </h2>
          <div className="mt-5 space-y-3">
            {Object.entries(proposed).map(([key, value]) => (
              <div key={key} className="rounded-[18px] border border-line/70 bg-panel/40 px-4 py-3">
                <p className="font-mono text-[12px] font-semibold text-fg">{key}</p>
                <p className="mt-1 font-gilroy text-[12px] text-dim">
                  live: {String(value.live)} · function: {value.function}
                </p>
                <ul className="mt-2 space-y-1">
                  {(value.requires || []).slice(0, 6).map((req) => (
                    <li key={req} className="font-mono text-[11px] leading-relaxed text-fg/90">
                      · {req}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>

        <footer className="mt-16 border-t border-line pt-6 font-gilroy text-[12px] leading-relaxed text-dim">
          Screening metrics from literature are not Karma diagnostic accuracy claims. Module plans follow
          the Step structure of{" "}
          <code className="font-mono text-[11px]">docs/reviews/2026-11-03-bipolar-I-implementation-plan.md</code>.
        </footer>
      </div>
    </main>
  );
}
