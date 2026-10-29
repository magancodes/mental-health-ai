/**
 * Contract tests for Demy intake notifications.
 * Mirrors lib/demyDiscoveries.js (Next compiles that file; Node runs this).
 * Run: node lib/demyDiscoveries.test.mjs
 */

function questionPhrase(n) {
  const count = Math.max(0, Number(n) || 0);
  return `${count} ${count === 1 ? "question" : "questions"}`;
}

function whyText(mod) {
  return String(mod?.why_added || mod?.demy || mod?.blurb || "").trim();
}

function questionCount(mod) {
  return Math.max(0, Number(mod?.total) || Number(mod?.question_count) || 0);
}

function moduleStartSpeech(mod, { kind = "module" } = {}) {
  if (!mod) return null;
  const why = whyText(mod);
  const n = questionCount(mod);
  if (!why && n <= 0) return null;
  const title = String(mod.title || (kind === "opening" ? "Getting started" : "New module")).trim();
  const detail = n > 0 ? `${questionPhrase(n)} in this module` : null;
  if (kind === "opening") {
    return { title, body: why || "We’ll take this one step at a time.", detail, kind };
  }
  return {
    title,
    body: why ? `I’ve added this module. ${why}` : "I’ve added this module to your path.",
    detail,
    kind,
  };
}

function announcementKindFor(mod) {
  return mod?.id === "start" ? "opening" : "module";
}

function pickActiveModule(modules = []) {
  return modules.find((m) => m.current) || modules.find((m) => m.status === "active") || null;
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

function resolveDemyModuleEvent({
  resuming = false,
  moduleStarted = false,
  apiModule = null,
  progressModules = [],
  previousModuleId = null,
  sessionId = null,
  alreadySeen = () => false,
} = {}) {
  if (resuming) {
    return { type: "silence", reason: "resume", trackModules: progressModules };
  }
  const active = pickActiveModule(progressModules);
  const fromStartFlag = moduleStarted
    ? mergeModule(progressModules.find((m) => m.id === apiModule?.id) || active, apiModule)
    : null;
  const transitionMod =
    !moduleStarted && previousModuleId && active?.id && active.id !== previousModuleId
      ? active
      : null;
  const candidate = fromStartFlag || transitionMod;
  if (!candidate?.id) {
    return { type: "track", moduleId: active?.id || null, reason: "no_module_event" };
  }
  if (sessionId && alreadySeen(sessionId, candidate.id)) {
    return { type: "track", moduleId: candidate.id, reason: "already_seen" };
  }
  const kind = announcementKindFor(candidate);
  const speech = moduleStartSpeech(candidate, { kind });
  if (!speech) return { type: "track", moduleId: candidate.id, reason: "empty_speech" };
  return {
    type: "announce",
    mod: candidate,
    kind,
    speech,
    reason: fromStartFlag ? "module_started" : "module_transition",
  };
}

let passed = 0;
function check(name, fn) {
  try {
    fn();
    passed += 1;
    console.log(`ok  ${name}`);
  } catch (err) {
    console.error(`FAIL ${name}`);
    console.error(err);
    process.exitCode = 1;
  }
}

check("opening speech never says added", () => {
  const s = moduleStartSpeech(
    {
      id: "start",
      title: "Getting started",
      why_added: "We’d like to understand how you’ve been feeling.",
      total: 2,
    },
    { kind: "opening" }
  );
  if (!s.body.includes("understand how you’ve been feeling")) throw new Error(s.body);
  if (/I’ve added/i.test(s.body)) throw new Error("opening must not say added");
  if (s.detail !== "2 questions in this module") throw new Error(s.detail);
});

check("later module speech mentions added + why + count", () => {
  const s = moduleStartSpeech(
    {
      id: "mood_thoughts",
      title: "Mood and thoughts",
      demy: "These questions help us understand your mood.",
      total: 4,
    },
    { kind: "module" }
  );
  if (!s.body.startsWith("I’ve added this module.")) throw new Error(s.body);
  if (s.detail !== "4 questions in this module") throw new Error(s.detail);
});

check("resume is always silence", () => {
  const ev = resolveDemyModuleEvent({
    resuming: true,
    moduleStarted: true,
    apiModule: { id: "start", started: true },
    progressModules: [{ id: "start", current: true, total: 2, demy: "hi" }],
    sessionId: "s1",
    alreadySeen: () => false,
  });
  if (ev.type !== "silence" || ev.reason !== "resume") throw new Error(JSON.stringify(ev));
});

check("fresh start announces opening", () => {
  const ev = resolveDemyModuleEvent({
    resuming: false,
    moduleStarted: true,
    apiModule: {
      id: "start",
      title: "Getting started",
      explanation: "Welcome why.",
      question_count: 2,
      started: true,
    },
    progressModules: [
      { id: "start", title: "Getting started", current: true, total: 2, why_added: "Welcome why." },
    ],
    previousModuleId: null,
    sessionId: "s1",
    alreadySeen: () => false,
  });
  if (ev.type !== "announce" || ev.kind !== "opening") throw new Error(JSON.stringify(ev));
  if (/I’ve added/i.test(ev.speech.body)) throw new Error(ev.speech.body);
});

check("mid-intake module.started announces added", () => {
  const ev = resolveDemyModuleEvent({
    resuming: false,
    moduleStarted: true,
    apiModule: {
      id: "mood_thoughts",
      title: "Mood and thoughts",
      explanation: "Mood why.",
      question_count: 4,
      started: true,
    },
    progressModules: [
      { id: "start", status: "done", total: 2 },
      {
        id: "mood_thoughts",
        title: "Mood and thoughts",
        current: true,
        total: 4,
        why_added: "Mood why.",
      },
    ],
    previousModuleId: "start",
    sessionId: "s1",
    alreadySeen: () => false,
  });
  if (ev.type !== "announce" || ev.kind !== "module") throw new Error(JSON.stringify(ev));
  if (!ev.speech.body.includes("I’ve added this module")) throw new Error(ev.speech.body);
});

check("already-seen stays silent", () => {
  const ev = resolveDemyModuleEvent({
    resuming: false,
    moduleStarted: true,
    apiModule: { id: "mood_thoughts", started: true },
    progressModules: [{ id: "mood_thoughts", current: true, total: 4, demy: "why" }],
    previousModuleId: "start",
    sessionId: "s1",
    alreadySeen: (_s, mid) => mid === "mood_thoughts",
  });
  if (ev.type !== "track" || ev.reason !== "already_seen") throw new Error(JSON.stringify(ev));
});

check("transition backup without started flag", () => {
  const ev = resolveDemyModuleEvent({
    resuming: false,
    moduleStarted: false,
    apiModule: { id: "physical", started: false },
    progressModules: [
      {
        id: "physical",
        title: "Physical wellbeing",
        current: true,
        total: 6,
        demy: "Sleep and energy.",
      },
    ],
    previousModuleId: "mood_thoughts",
    sessionId: "s1",
    alreadySeen: () => false,
  });
  if (ev.type !== "announce" || ev.reason !== "module_transition") throw new Error(JSON.stringify(ev));
});

check("same-module turn is track-only", () => {
  const ev = resolveDemyModuleEvent({
    resuming: false,
    moduleStarted: false,
    apiModule: { id: "physical", started: false },
    progressModules: [{ id: "physical", current: true, total: 6, demy: "Sleep and energy." }],
    previousModuleId: "physical",
    sessionId: "s1",
    alreadySeen: () => false,
  });
  if (ev.type !== "track" || ev.moduleId !== "physical") throw new Error(JSON.stringify(ev));
});

if (process.exitCode) {
  console.error("\nSome Demy notification checks failed.");
} else {
  console.log(`\n${passed} checks passed.`);
}
