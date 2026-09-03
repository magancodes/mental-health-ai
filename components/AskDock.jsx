"use client";

import { useEffect, useRef, useState } from "react";
import { record } from "@/lib/data";
import { RefRow } from "./Tag";
import Tag from "./Tag";

function Answer({ item }) {
  return (
    <div
      className={`rounded-2xl rounded-bl-[5px] px-4 py-3.5 text-[13px] leading-relaxed bg-panel border ${
        item.gap ? "border-caution/35" : "border-line"
      }`}
    >
      {item.gap && (
        <div className="mb-2">
          <Tag tone="amber">Not in the record</Tag>
        </div>
      )}
      {item.a}
      <RefRow refs={item.refs} />
      {item.gap && (
        <button className="pill pill-ghost pill-sm mt-3">Add to her next session</button>
      )}
    </div>
  );
}

export default function AskDock() {
  const [thread, setThread] = useState([record.ask.seed[0], record.ask.seed[1]]);
  const [draft, setDraft] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [thread]);

  function ask(text) {
    const q = text.trim();
    if (!q) return;
    const lower = q.toLowerCase();
    const match = record.ask.seed.find((s) => {
      const words = s.q.toLowerCase().replace(/[^a-z ]/g, "").split(" ").filter((w) => w.length > 4);
      return words.some((w) => lower.includes(w));
    });
    setThread((prev) => [...prev, match ? { ...match, q } : { ...record.ask.fallback, q }]);
    setDraft("");
  }

  return (
    <>
      <div className="px-4 py-4 border-b border-line flex items-center justify-between shrink-0">
        <span className="eyebrow">Ask this record</span>
        <Tag tone="green">47 answers loaded</Tag>
      </div>

      <div className="flex-1 overflow-y-auto px-4 py-4 flex flex-col gap-3">
        {thread.map((item, i) => (
          <div key={i} className="flex flex-col gap-3">
            <div className="self-end max-w-[90%] bg-panel3 rounded-2xl rounded-br-[5px] px-3.5 py-2.5 text-[13px]">
              {item.q}
            </div>
            <Answer item={item} />
          </div>
        ))}

        <div className="pt-1">
          <p className="eyebrow mb-2">Try asking</p>
          <div className="flex flex-wrap gap-1.5">
            {record.ask.suggestions.map((s) => (
              <button
                key={s}
                onClick={() => ask(s)}
                className="text-left text-[11.5px] leading-snug px-2.5 py-1.5 rounded-lg border border-line text-dim hover:text-fg hover:border-line2"
              >
                {s}
              </button>
            ))}
          </div>
        </div>
        <div ref={endRef} />
      </div>

      <div className="px-4 py-3.5 border-t border-line shrink-0">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(draft);
          }}
          className="flex items-center gap-2.5 px-3.5 py-2 bg-panel2 rounded-[32px]"
        >
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Ask about this patient"
            className="flex-1 bg-transparent outline-none text-[13px] placeholder:text-faint min-w-0"
          />
          <button type="submit" aria-label="Send" className="w-8 h-8 rounded-full bg-lime grid place-items-center shrink-0">
            <svg width="13" height="13" viewBox="0 0 14 14" aria-hidden="true">
              <path d="M7 11V3M3.5 6.5L7 3l3.5 3.5" stroke="#0A0A0B" strokeWidth="1.8" fill="none" strokeLinecap="round" />
            </svg>
          </button>
        </form>
        <p className="text-[10.5px] text-faint leading-snug mt-2.5">
          Answers come only from what she was asked. Karma will not fill a gap with general knowledge.
        </p>
      </div>
    </>
  );
}
