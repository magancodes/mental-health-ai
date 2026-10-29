/** Demy module-intro notifications during patient intake. */

const SEEN_KEY = "karma_demy_modules_seen";

function questionPhrase(n) {
  const count = Math.max(0, Number(n) || 0);
  return `${count} ${count === 1 ? "question" : "questions"}`;
}

function seenMap() {
  if (typeof window === "undefined") return {};
  try {
    return JSON.parse(sessionStorage.getItem(SEEN_KEY) || "{}") || {};
  } catch {
    return {};
  }
}

export function hasSeenModuleIntro(sessionId, moduleId) {
  if (!sessionId || !moduleId) return false;
  const all = seenMap();
  const list = Array.isArray(all[sessionId]) ? all[sessionId] : [];
  return list.includes(moduleId);
}

export function markModuleIntroSeen(sessionId, moduleId) {
  if (!sessionId || !moduleId || typeof window === "undefined") return;
  try {
    const all = seenMap();
    const list = Array.isArray(all[sessionId]) ? all[sessionId] : [];
    if (!list.includes(moduleId)) {
      all[sessionId] = [...list, moduleId];
      sessionStorage.setItem(SEEN_KEY, JSON.stringify(all));
    }
  } catch {
    /* ignore */
  }
}

export function markTouchedModulesSeen(sessionId, modules = []) {
  for (const m of modules) {
    if (!m?.id) continue;
    if (m.status === "done" || m.current || Number(m.done) > 0) {
      markModuleIntroSeen(sessionId, m.id);
    }
  }
}

function whyText(mod) {
  return String(mod?.why_added || mod?.demy || mod?.blurb || "").trim();
}

function questionCount(mod) {
  return Math.max(0, Number(mod?.total) || Number(mod?.question_count) || 0);
}

/**
 * Build Demy copy for a module intro.
 * - opening: first module — welcome + why + count (never “I’ve added…”)
 * - module: later module — added notice + why + count
 */
export function moduleStartSpeech(mod, { kind = "module" } = {}) {
  if (!mod) return null;
  const why = whyText(mod);
  const n = questionCount(mod);
  if (!why && n <= 0) return null;

  const title = String(mod.title || (kind === "opening" ? "Getting started" : "New module")).trim();
  const detail = n > 0 ? `${questionPhrase(n)} in this module` : null;

  if (kind === "opening") {
    return {
      title,
      body: why || "We’ll take this one step at a time.",
      detail,
      kind,
    };
  }

  return {
    title,
    body: why
      ? `I’ve added this module. ${why}`
      : "I’ve added this module to your path.",
    detail,
    kind,
  };
}

export function announcementKindFor(mod) {
  return mod?.id === "start" ? "opening" : "module";
}

function pickActiveModule(modules = []) {
  return (
    modules.find((m) => m.current) ||
    modules.find((m) => m.status === "active") ||
    null
  );
}

function mergeModule(progressMod, apiMod) {
  if (!progressMod && !apiMod) return null;
  return {
    id: progressMod?.id || apiMod?.id || null,
    title: progressMod?.title || apiMod?.title || "",
    why_added: progressMod?.why_added || apiMod?.explanation || "",
    demy: progressMod?.demy || apiMod?.explanation || "",
    blurb: progressMod?.blurb || "",
    total: progressMod?.total || apiMod?.question_count || 0,
  };
}

/**
 * Decide what Demy should do after a turn / start / resume.
 * Pure helper — easy to unit test.
 *
 * @returns {{ type: "silence" } | { type: "announce", mod: object, kind: string } | { type: "track", moduleId: string|null }}
 */
export function resolveDemyModuleEvent({
  resuming = false,
  moduleStarted = false,
  apiModule = null,
  progressModules = [],
  previousModuleId = null,
  sessionId = null,
  alreadySeen = null,
} = {}) {
  const seen =
    typeof alreadySeen === "function"
      ? alreadySeen
      : (sid, mid) => hasSeenModuleIntro(sid, mid);

  if (resuming) {
    return { type: "silence", reason: "resume", trackModules: progressModules };
  }

  const active = pickActiveModule(progressModules);
  const fromStartFlag = moduleStarted
    ? mergeModule(
        progressModules.find((m) => m.id === apiModule?.id) || active,
        apiModule
      )
    : null;

  const transitionMod =
    !moduleStarted &&
    previousModuleId &&
    active?.id &&
    active.id !== previousModuleId
      ? active
      : null;

  const candidate = fromStartFlag || transitionMod;
  if (!candidate?.id) {
    return { type: "track", moduleId: active?.id || null, reason: "no_module_event" };
  }

  if (sessionId && seen(sessionId, candidate.id)) {
    return { type: "track", moduleId: candidate.id, reason: "already_seen" };
  }

  const kind = announcementKindFor(candidate);
  const speech = moduleStartSpeech(candidate, { kind });
  if (!speech) {
    return { type: "track", moduleId: candidate.id, reason: "empty_speech" };
  }

  return {
    type: "announce",
    mod: candidate,
    kind,
    speech,
    reason: fromStartFlag ? "module_started" : "module_transition",
  };
}
