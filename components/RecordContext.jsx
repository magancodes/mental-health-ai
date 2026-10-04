"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { doctorApi } from "@/lib/api";

const RecordCtx = createContext(null);

/** The record is fetched once by the patient layout and read by every tab. */
export function useRecord() {
  const value = useContext(RecordCtx);
  if (!value) throw new Error("useRecord must be used inside a RecordProvider");
  return value;
}

const EMPTY = {
  impression: "",
  findings: "",
  direction: "",
  diagnosis: null,
  safety: null,
  differential: [],
  ruledOut: [],
  evidence: [],
  qids: { total: null, band: "Not scorable", domains: [] },
  ymrsHeld: [],
  timeline: { episodes: [], onsetOrder: [] },
  unresolved: [],
  transcript: [],
  interview_trail: [],
  chat_log: [],
  mvp_cds: null,
  degraded: false,
};

/** Fill in whatever the backend left out so no tab has to null-check twice. */
function normalise(record) {
  const r = record || {};
  const timeline = r.timeline || {};
  const qids = r.qids || {};
  return {
    ...EMPTY,
    ...r,
    safety: r.safety || null,
    differential: Array.isArray(r.differential) ? r.differential : [],
    ruledOut: Array.isArray(r.ruledOut) ? r.ruledOut : [],
    evidence: Array.isArray(r.evidence) ? r.evidence : [],
    ymrsHeld: Array.isArray(r.ymrsHeld) ? r.ymrsHeld : [],
    unresolved: Array.isArray(r.unresolved) ? r.unresolved : [],
    transcript: Array.isArray(r.transcript) ? r.transcript : [],
    interview_trail: Array.isArray(r.interview_trail)
      ? r.interview_trail
      : Array.isArray(r.mvp_cds?.interview_trail)
        ? r.mvp_cds.interview_trail
        : [],
    chat_log: Array.isArray(r.chat_log) ? r.chat_log : [],
    mvp_cds: r.mvp_cds && typeof r.mvp_cds === "object" ? r.mvp_cds : null,
    qids: {
      total: qids.total ?? null,
      band: qids.band || "Not scorable",
      domains: Array.isArray(qids.domains) ? qids.domains : [],
    },
    timeline: {
      episodes: Array.isArray(timeline.episodes) ? timeline.episodes : [],
      onsetOrder: Array.isArray(timeline.onsetOrder) ? timeline.onsetOrder : [],
    },
    degraded: !!r.degraded,
  };
}

export function RecordProvider({ sessionId, children }) {
  const [state, setState] = useState({
    status: "loading",
    record: null,
    patient: null,
    viewRole: null,
    error: null,
  });

  const load = useCallback(async () => {
    if (!sessionId) return;
    setState((prev) => ({ ...prev, status: "loading", error: null }));
    try {
      const data = await doctorApi.record(sessionId);
      setState({
        status: "ready",
        record: normalise(data?.record),
        patient: data?.patient || null,
        viewRole: data?.view_role || null,
        error: null,
      });
    } catch (err) {
      setState({
        status: err?.status === 404 ? "missing" : "error",
        record: null,
        patient: null,
        viewRole: null,
        error: err?.message || "Could not load this record",
      });
    }
  }, [sessionId]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <RecordCtx.Provider value={{ ...state, sessionId, reload: load }}>{children}</RecordCtx.Provider>
  );
}
