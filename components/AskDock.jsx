"use client";

import { useEffect, useRef, useState } from "react";
import { doctorApi } from "@/lib/api";
import { splitCitations } from "@/lib/doctorFormat";
import { useRecord } from "./RecordContext";
import Tag, { RefRow } from "./Tag";

const SUGGESTIONS = [
  "What is the strongest evidence for the leading direction?",
  "Which core questions were never asked?",
  "Is there anything suggesting past activation or hypomania?",
  "What did they say about sleep and appetite?",
];

function Answer({ item }) {
  if (item.error) {
    return (
      <div className="rounded-2xl rounded-bl-[5px] px-4 py-3.5 text-[12px] leading-relaxed bg-panel border border-alarm/40">
        <div className="mb-2">
          <Tag tone="red">Could not answer</Tag>
        </div>
        {item.text}
      </div>
    );
  }
  return (
    <div className="rounded-2xl rounded-bl-[5px] px-4 py-3.5 text-[12px] leading-relaxed bg-panel border border-line">
      <p className="whitespace-pre-line">{item.text}</p>
      <RefRow refs={item.refs} />
    </div>
  );
}

export default function AskDock() {
  const { sessionId, record, status } = useRecord();
  const [thread, setThread] = useState([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [thread, busy]);

  const loaded = record?.transcript?.length || 0;

  async function ask(text) {
    const q = String(text || "").trim();
    if (!q || busy || !sessionId) return;
    setDraft("");
    setThread((prev) => [...prev, { q, text: "", refs: [], pending: true }]);
    setBusy(true);
    try {
      const data = await doctorApi.ask(sessionId, q);
      const { prose, refs } = splitCitations(data?.answer);
      setThread((prev) =>
        prev.map((item, i) =>
          i === prev.length - 1
            ? { q, text: prose || "Karma returned an empty answer for that.", refs, pending: false }
            : item
        )
      );
    } catch (err) {
      const message = err?.message || "That question could not be answered.";
      setThread((prev) =>
        prev.map((item, i) =>
          i === prev.length - 1 ? { q, text: message, refs: [], error: true, pending: false } : item
        )
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="px-4 py-4 border-b border-line flex items-center justify-between shrink-0">
        <span className="eyebrow">Ask this record</span>
        {status === "ready" ? (
          <Tag tone={loaded ? "green" : "grey"}>
            {loaded ? `${loaded} answers loaded` : "No answers yet"}
          </Tag>
        ) : (
          <Tag tone="grey">Loading</Tag>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-4 py-4 flex flex-col gap-3">
        {!thread.length && (
          <p className="text-[11px] text-dim leading-relaxed">
            Ask anything about this intake. Karma answers only from what the patient was actually
            asked, and names a gap when the record does not cover it.
          </p>
        )}

        {thread.map((item, i) => (
          <div key={i} className="flex flex-col gap-3">
            <div className="self-end max-w-[90%] bg-panel3 rounded-2xl rounded-br-[5px] px-3.5 py-2.5 text-[12px]">
              {item.q}
            </div>
            {item.pending ? (
              <div className="rounded-2xl rounded-bl-[5px] px-4 py-3.5 bg-panel border border-line">
                <span className="typing font-mono text-[12px] text-dim tracking-[0.3em]">
                  <span>.</span>
                  <span>.</span>
                  <span>.</span>
                </span>
                <span className="sr-only">Karma is reading the record</span>
              </div>
            ) : (
              <Answer item={item} />
            )}
          </div>
        ))}

        <div className="pt-1">
          <p className="eyebrow mb-2">Try asking</p>
          <div className="flex flex-wrap gap-1.5">
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                onClick={() => ask(s)}
                disabled={busy || status !== "ready"}
                className="text-left text-[10.5px] leading-snug px-2.5 py-1.5 rounded-lg border border-line text-dim hover:text-fg hover:border-line2 disabled:opacity-40"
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
          className="flex items-center gap-2.5 px-3.5 py-2 bg-panel2 border border-line2 rounded-md"
        >
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            disabled={busy || status !== "ready"}
            placeholder={busy ? "Karma is reading the record" : "Ask about this patient"}
            aria-label="Ask about this patient"
            className="flex-1 bg-transparent outline-none text-sm placeholder:text-faint min-w-0 disabled:opacity-60 py-1.5"
          />
          <button
            type="submit"
            aria-label="Send"
            disabled={busy || status !== "ready"}
            className="w-9 h-9 rounded-md bg-action text-action-fg grid place-items-center shrink-0 disabled:opacity-40"
          >
            <svg width="13" height="13" viewBox="0 0 14 14" aria-hidden="true">
              <path d="M7 11V3M3.5 6.5L7 3l3.5 3.5" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" />
            </svg>
          </button>
        </form>
        <p className="text-[9.5px] text-faint leading-snug mt-2.5">
          Answers come only from what she was asked. Karma will not fill a gap with general knowledge.
        </p>
      </div>
    </>
  );
}
