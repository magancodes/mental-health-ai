/** Turn a progress diff into Demy's explanation of a new gate or module. */

const ACK_KEY = "karma_demy_progress_ack";

function questionPhrase(n) {
  const count = Math.max(0, Number(n) || 0);
  return `${count} ${count === 1 ? "question" : "questions"}`;
}

export function ackFromProgress(progress) {
  if (!progress) return null;
  return {
    modules: (progress.modules || []).map((m) => ({
      id: m.id,
      title: m.title,
      demy: m.demy,
    })),
    open_gates: (progress.open_gates || []).map((g) => ({
      id: g.id,
      label: g.label,
      why: g.why,
      question_ids: g.question_ids || [],
      questions_added: g.questions_added || 0,
    })),
    route_count: Number.isFinite(Number(progress.route_count))
      ? Number(progress.route_count)
      : null,
  };
}

export function readProgressAck(sessionId) {
  if (!sessionId || typeof window === "undefined") return null;
  try {
    const all = JSON.parse(sessionStorage.getItem(ACK_KEY) || "{}");
    return all[sessionId] || null;
  } catch {
    return null;
  }
}

export function writeProgressAck(sessionId, progress) {
  if (!sessionId || typeof window === "undefined" || !progress) return;
  try {
    const all = JSON.parse(sessionStorage.getItem(ACK_KEY) || "{}");
    all[sessionId] = ackFromProgress(progress);
    sessionStorage.setItem(ACK_KEY, JSON.stringify(all));
  } catch {
    /* storage unavailable */
  }
}

/**
 * Compare the last acknowledged progress with the latest one.
 * Returns null on the first snapshot so an in-progress intake does not
 * replay every gate the moment this screen opens.
 */
export function explainProgressChange(prev, next) {
  if (!prev || !next) return null;

  const prevModuleIds = new Set((prev.modules || []).map((m) => m.id));
  const addedModules = (next.modules || []).filter((m) => m?.id && !prevModuleIds.has(m.id));

  const prevGateIds = new Map(
    (prev.open_gates || []).map((g) => [g.id, new Set(g.question_ids || [])])
  );
  const gateEvents = [];
  for (const gate of next.open_gates || []) {
    const before = prevGateIds.get(gate.id);
    const ids = gate.question_ids || [];
    if (!before) {
      gateEvents.push({
        id: gate.id,
        label: gate.label,
        why: gate.why,
        added: ids.length || Number(gate.questions_added) || 0,
        followup: false,
      });
    } else {
      const added = ids.filter((id) => !before.has(id)).length;
      if (added > 0) {
        gateEvents.push({
          id: gate.id,
          label: gate.label,
          why: gate.why,
          added,
          followup: true,
        });
      }
    }
  }

  if (!addedModules.length && !gateEvents.length) return null;

  const prevCount = Number.isFinite(Number(prev.route_count)) ? Number(prev.route_count) : null;
  const nextCount = Number.isFinite(Number(next.route_count)) ? Number(next.route_count) : null;
  const gateAdded = gateEvents.reduce((sum, g) => sum + g.added, 0);
  const routeDelta =
    prevCount != null && nextCount != null ? Math.max(0, nextCount - prevCount) : null;
  const increased = routeDelta != null ? Math.max(routeDelta, gateAdded) : gateAdded;

  const primaryGate = gateEvents[0];
  const primaryModule = addedModules[0];

  let title;
  let why;
  if (primaryGate?.followup) {
    title = "A few more questions opened";
    why = "I opened this because your last answer asked for a closer look, so the gate grew.";
  } else if (primaryGate) {
    title = primaryGate.id === "safety" ? "A safety gate opened" : "A new gate opened";
    why =
      primaryGate.why ||
      "I opened this because a new gate just unlocked from what you shared.";
  } else {
    title = `${primaryModule.title || "A new module"} unlocked`;
    why = `I opened this because a new module, ${primaryModule.title || "the next step"}, was added to your path.`;
  }

  const fromTo =
    increased > 0 && routeDelta === increased && prevCount != null && nextCount != null
      ? `, from ${prevCount} to ${nextCount}`
      : "";
  const countLine =
    increased > 0
      ? `That adds ${questionPhrase(increased)}${fromTo}.`
      : `The number of questions stays at ${
          nextCount != null ? String(nextCount) : "the same count"
        }. Nothing extra was added — this step was already on your path.`;

  const moduleLine =
    primaryModule && primaryGate
      ? ` ${primaryModule.title} is now on your path as well.`
      : addedModules.length > 1
        ? ` ${addedModules.length} new modules are now on your path.`
        : "";

  return {
    title,
    body: `${why} ${countLine}${moduleLine}`.replace(/\s+/g, " ").trim(),
    detail: increased > 0 ? `+${increased} ${increased === 1 ? "question" : "questions"}` : "No extra questions",
    increased,
  };
}
