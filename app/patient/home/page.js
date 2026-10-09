"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import PatientShell from "@/components/PatientShell";
import PatientBar from "@/components/PatientBar";
import Tag from "@/components/Tag";
import { AlertModal, Button } from "@/components/ui";
import {
  activeSession,
  assignedClinician,
  forceNewIntake,
  patientApi,
  patientConsent,
  storedUser,
  token,
} from "@/lib/api";

function partsFrom(ts) {
  const d = new Date((ts || 0) * 1000);
  if (Number.isNaN(d.getTime())) return { m: "", d: "—", time: "" };
  return {
    m: d.toLocaleString(undefined, { month: "short" }),
    d: String(d.getDate()).padStart(2, "0"),
    time: d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", hour12: false }),
  };
}

function firstNameOf(user) {
  const name = String(user?.name || "").trim();
  if (!name) return null;
  return name.split(/\s+/)[0];
}

/** Two-line peek of the clinical note; expands in place when asked. */
function PeekSummary({ text }) {
  const [open, setOpen] = useState(false);
  const note = String(text || "").trim();
  if (!note) return null;

  const longEnough = note.length > 140 || note.split(/\n/).length > 2;

  return (
    <div className="mt-2">
      <div className="relative">
        <p
          className={`type-support text-dim leading-relaxed whitespace-pre-wrap ${
            open || !longEnough ? "" : "line-clamp-2"
          }`}
        >
          {note}
        </p>
        {!open && longEnough ? (
          <span
            className="pointer-events-none absolute inset-x-0 bottom-0 h-8 bg-gradient-to-t from-panel to-transparent"
            aria-hidden="true"
          />
        ) : null}
      </div>
      {longEnough ? (
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className="mt-1.5 type-meta font-medium text-action hover:text-action-hover"
        >
          {open ? "Show less" : "Read more"}
        </button>
      ) : null}
    </div>
  );
}

export default function PatientHomePage() {
  const router = useRouter();
  const [entries, setEntries] = useState([]);
  const [status, setStatus] = useState("loading");
  const [hasOpenIntake, setHasOpenIntake] = useState(false);
  const [openSessionId, setOpenSessionId] = useState(null);
  const [greeting, setGreeting] = useState(null);
  const [discardTarget, setDiscardTarget] = useState(null);
  const [discardBusy, setDiscardBusy] = useState(false);
  const [discardError, setDiscardError] = useState("");

  useEffect(() => {
    const user = storedUser.get();
    setGreeting(firstNameOf(user));
    forceNewIntake.set(false);

    if (!token.get()) {
      router.replace("/patient/login");
      return;
    }
    if (user?.id && !patientConsent.has(user.id)) {
      router.replace("/patient/consent");
      return;
    }

    Promise.all([
      patientApi.journal(),
      patientApi.intakeStatus().catch(() => null),
    ])
      .then(([data, intake]) => {
        setEntries(Array.isArray(data?.entries) ? data.entries : []);
        if (data?.clinician) assignedClinician.set(data.clinician);
        setHasOpenIntake(Boolean(intake?.has_open_intake));
        setOpenSessionId(intake?.open_session_id || null);
        setStatus("ready");
      })
      .catch(() => setStatus("ready"));
  }, [router]);

  function beginNewSession() {
    forceNewIntake.set(true);
  }

  async function confirmDiscard() {
    if (!discardTarget?.id || discardBusy) return;
    setDiscardBusy(true);
    setDiscardError("");
    try {
      const result = await patientApi.discardSession(discardTarget.id);
      if (activeSession.get() === discardTarget.id) activeSession.clear();
      setEntries((prev) => prev.filter((e) => e.id !== discardTarget.id));
      setHasOpenIntake(Boolean(result?.has_open_intake));
      setOpenSessionId(result?.open_session_id || null);
      setDiscardTarget(null);
    } catch (err) {
      setDiscardError(err?.message || "Could not discard that intake.");
    } finally {
      setDiscardBusy(false);
    }
  }

  const openEntries = entries.filter((e) => !e.complete);
  const pastEntries = entries.filter((e) => e.complete);

  return (
    <PatientShell>
      <PatientBar left="Home" leftHref="/patient/home" muted={false} />
      <div className="px-5">
        <p className="type-meta mb-1.5">Home</p>
        <h1 className="type-page mb-5">
          {greeting ? `Hi, ${greeting}` : "Your intakes"}
        </h1>
      </div>

      <div className="flex-1 overflow-y-auto px-5 pb-6">
        {status === "loading" && <p className="type-meta">Loading your intakes…</p>}

        {status === "ready" && entries.length === 0 && (
          <p className="type-support text-dim leading-relaxed mb-6">
            Past intakes show up here with a short summary and the clinician they were sent to.
            Nothing has been recorded for you yet.
          </p>
        )}

        {(hasOpenIntake || openEntries.length > 0) && (
          <div className="mb-6">
            <p className="text-sm font-semibold mb-3">In progress</p>
            {(openEntries.length
              ? openEntries
              : openSessionId
                ? [
                    {
                      id: openSessionId,
                      complete: false,
                      topic: "Intake in progress",
                      note: "",
                      assigned_name: null,
                      assigned_to: null,
                      created_at: null,
                    },
                  ]
                : []
            ).map((e) => {
                const when = partsFrom(e.created_at);
                const pct = Math.max(0, Math.min(100, Math.round(Number(e.coverage_pct) || 0)));
                return (
                  <div key={e.id} className="rounded-xl bg-panel border border-line2 p-4 mb-3">
                    <div className="flex items-start justify-between gap-3 mb-2">
                      <div>
                        <p className="type-card">Intake in progress</p>
                        {e.created_at ? (
                          <p className="font-mono type-meta mt-1">
                            {when.m} {when.d} · {when.time}
                          </p>
                        ) : null}
                      </div>
                      <Tag tone="amber">{pct}% complete</Tag>
                    </div>
                    <div className="mb-3">
                      <div
                        className="h-1.5 rounded-full bg-panel3 overflow-hidden mb-2"
                        role="progressbar"
                        aria-valuenow={pct}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-label="Intake completion"
                      >
                        <div
                          className="h-full rounded-full bg-action transition-[width] duration-300"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <p className="type-support text-dim leading-relaxed">
                        This assessment is {pct}% complete. Please continue so we can finish it
                        properly before sharing a screening summary or provisional clinical impression.
                      </p>
                    </div>
                    <p className="type-support text-dim mb-3">
                      Going to{" "}
                      <span className="text-fg font-medium">
                        {e.assigned_name || "a clinician (not chosen yet)"}
                      </span>
                    </p>
                    <div className="flex flex-col gap-2">
                      <Button
                        className="w-full"
                        onClick={() => {
                          if (e.id) activeSession.set(e.id);
                          if (e.assigned_to) {
                            assignedClinician.set({
                              id: e.assigned_to,
                              name: e.assigned_name || "",
                            });
                            router.push("/patient/session");
                          } else if (assignedClinician.get()?.id) {
                            router.push("/patient/session");
                          } else {
                            router.push("/patient/clinician");
                          }
                        }}
                      >
                        Continue this intake
                      </Button>
                      <Button
                        variant="secondary"
                        className="w-full text-[color:var(--color-danger)]"
                        onClick={() => {
                          setDiscardError("");
                          setDiscardTarget(e);
                        }}
                      >
                        Discard intake
                      </Button>
                    </div>
                  </div>
                );
              })}
          </div>
        )}

        {pastEntries.length > 0 && (
          <div className="mb-4">
            <p className="text-sm font-semibold mb-3">Past intakes</p>
            {pastEntries.map((e) => {
              const when = partsFrom(e.created_at);
              const finished = Boolean(e.complete);
              return (
                <div key={e.id} className="flex gap-3.5 mb-3.5">
                  <div className="shrink-0 w-11 text-center relative">
                    <p className="font-mono type-meta">{when.m}</p>
                    <p className="type-card leading-tight">{when.d}</p>
                    <span className="absolute left-1/2 top-14 bottom-[-14px] w-px bg-line -translate-x-1/2" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="rounded-xl bg-panel border border-line p-4">
                      <div className="flex items-start justify-between gap-2 mb-2">
                        <div className="min-w-0">
                          {finished ? (
                            <>
                              <p className="type-meta mb-1">Provisional impression</p>
                              <p className="type-card">{e.topic}</p>
                            </>
                          ) : (
                            <p className="type-card">Intake in progress</p>
                          )}
                        </div>
                        <Tag tone={finished ? "green" : "amber"}>
                          {finished ? "Finished" : `${Math.round(e.coverage_pct || 0)}% complete`}
                        </Tag>
                      </div>
                      {e.note ? <PeekSummary text={e.note} /> : null}
                      <p className="type-support text-dim mt-3">
                        Submitted to{" "}
                        <span className="text-fg font-medium">
                          {e.assigned_name || "your clinician"}
                        </span>
                      </p>
                      <p className="font-mono type-meta mt-1.5">{when.time}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setDiscardError("");
                        setDiscardTarget(e);
                      }}
                      className="mt-2 type-meta hover:text-[color:var(--color-danger)]"
                    >
                      Discard intake
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="px-5 pb-6 shrink-0">
        <Link href="/patient/clinician?new=1" onClick={beginNewSession} className="block">
          <Button className="w-full">Start new session</Button>
        </Link>
      </div>

      <AlertModal
        open={Boolean(discardTarget)}
        title="Discard this intake?"
        confirmLabel={discardBusy ? "Discarding…" : "Discard intake"}
        cancelLabel="Keep it"
        busy={discardBusy}
        error={discardError}
        onConfirm={confirmDiscard}
        onCancel={() => !discardBusy && setDiscardTarget(null)}
      >
        Removes it from your home and from your clinician&apos;s view. This cannot be undone.
      </AlertModal>
    </PatientShell>
  );
}
