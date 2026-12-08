// Client for the FastAPI core. Everything goes through /api, which next.config.mjs
// rewrites onto the backend — so no provider key is ever in the browser.

const TOKEN_KEY = "karma_token";
const USER_KEY = "karma_user";
const LANG_KEY = "karma_lang";
const SESSION_KEY = "karma_session";
const CLINICIAN_KEY = "karma_clinician";
const FORCE_NEW_KEY = "karma_force_new";
const CONSENT_KEY = "karma_consent";

/* ---------- local storage, guarded ---------- */

function read(key) {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key, value) {
  if (typeof window === "undefined") return;
  try {
    if (value == null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    /* private window, or site data blocked — the app still works, it just forgets */
  }
}

export const token = {
  get: () => read(TOKEN_KEY),
  set: (t) => write(TOKEN_KEY, t),
  clear: () => {
    write(TOKEN_KEY, null);
    write(USER_KEY, null);
  },
};

export const storedUser = {
  get: () => {
    const raw = read(USER_KEY);
    if (!raw) return null;
    try {
      return JSON.parse(raw);
    } catch {
      return null;
    }
  },
  set: (u) => write(USER_KEY, u ? JSON.stringify(u) : null),
};

let _activeSid = null;

/** Drop leftover chat and session ids so a new login cannot see the last account. */
export function clearLocalIntake() {
  _activeSid = null;
  write(SESSION_KEY, null);
  if (typeof window === "undefined") return;
  try {
    const stores = [window.sessionStorage, window.localStorage];
    for (const store of stores) {
      const keys = [];
      for (let i = 0; i < store.length; i += 1) {
        const key = store.key(i);
        if (
          key &&
          (key === SESSION_KEY ||
            key === "karma_safety_ack" ||
            key.startsWith("karma_chat_") ||
            key.startsWith("karma_sid"))
        ) {
          keys.push(key);
        }
      }
      keys.forEach((key) => store.removeItem(key));
    }
  } catch {
    /* ignore */
  }
}

export function adoptUser(user) {
  const prev = storedUser.get();
  if (!prev || prev.id !== user?.id) {
    clearLocalIntake();
  }
  storedUser.set(user);
}

export const lang = {
  get: () => "en-IN",
  set: (code) => write(LANG_KEY, code || "en-IN"),
};

export const activeSession = {
  get: () => _activeSid || read(SESSION_KEY),
  set: (id) => {
    _activeSid = id || null;
    write(SESSION_KEY, id || null);
  },
  clear: () => {
    _activeSid = null;
    write(SESSION_KEY, null);
  },
};

export const assignedClinician = {
  get: () => {
    const raw = read(CLINICIAN_KEY);
    if (!raw) return null;
    try {
      return JSON.parse(raw);
    } catch {
      return null;
    }
  },
  set: (c) => write(CLINICIAN_KEY, c ? JSON.stringify(c) : null),
};

/** Per-user consent flag — once given, skip the consent screen on later logins. */
export const patientConsent = {
  has: (userId) => {
    if (!userId) return false;
    const raw = read(CONSENT_KEY);
    if (!raw) return false;
    try {
      const map = JSON.parse(raw);
      return Boolean(map?.[userId]);
    } catch {
      return false;
    }
  },
  grant: (userId) => {
    if (!userId) return;
    let map = {};
    const raw = read(CONSENT_KEY);
    if (raw) {
      try {
        map = JSON.parse(raw) || {};
      } catch {
        map = {};
      }
    }
    map[userId] = true;
    write(CONSENT_KEY, JSON.stringify(map));
  },
};

/** After auth: consent once, then always the patient home. */
export function patientHomePath(user) {
  const id = user?.id || storedUser.get()?.id;
  if (!id || !patientConsent.has(id)) return "/patient/consent";
  return "/patient/home";
}

/** When set, /session/start opens a fresh intake even if one is already complete. */
export const forceNewIntake = {
  get: () => {
    if (typeof window === "undefined") return false;
    try {
      return window.sessionStorage.getItem(FORCE_NEW_KEY) === "1";
    } catch {
      return false;
    }
  },
  set: (on) => {
    if (typeof window === "undefined") return;
    try {
      if (on) window.sessionStorage.setItem(FORCE_NEW_KEY, "1");
      else window.sessionStorage.removeItem(FORCE_NEW_KEY);
    } catch {
      /* ignore */
    }
  },
  consume: () => {
    const on = forceNewIntake.get();
    if (on) forceNewIntake.set(false);
    return on;
  },
};

/* ---------- transport ---------- */

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request(path, { method = "GET", json, auth = false, signal } = {}) {
  const headers = {};
  if (json !== undefined) headers["Content-Type"] = "application/json";
  if (auth) {
    const t = token.get();
    if (t) {
      headers["X-Karma-Token"] = t;
      headers.Authorization = `Bearer ${t}`;
    }
  }

  let res;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers,
      body: json !== undefined ? JSON.stringify(json) : undefined,
      signal,
    });
  } catch (err) {
    if (err?.name === "AbortError") throw err;
    throw new ApiError("Cannot reach Karma. Is the backend running on :8790?", 0);
  }

  const type = res.headers.get("content-type") || "";
  const body = type.includes("application/json") ? await res.json().catch(() => null) : await res.text();

  if (!res.ok) {
    const detail =
      (body && typeof body === "object" && (body.detail ?? body.error)) ||
      (typeof body === "string" && body) ||
      `Request failed (${res.status})`;
    throw new ApiError(typeof detail === "string" ? detail : JSON.stringify(detail), res.status);
  }
  if (body == null || typeof body !== "object") {
    throw new ApiError("Karma returned an empty response", res.status || 502);
  }
  return body;
}

/* ---------- patient ---------- */

function startPayload(extra) {
  const user = storedUser.get();
  const clinician = assignedClinician.get();
  return {
    ...(extra || {}),
    assigned_to: extra?.assigned_to || clinician?.id,
    clinician_name: extra?.clinician_name || clinician?.name,
    name: extra?.name || user?.name,
    age: extra?.age ?? user?.age,
  };
}

export const patientApi = {
  async login(username, password) {
    const data = await request("/auth/login", { method: "POST", json: { username, password } });
    token.set(data.token);
    adoptUser(data.user);
    return data.user;
  },

  languages: () => request("/voice/languages"),

  clinicians: () => request("/clinicians"),

  linkClinician: (clinician) =>
    request("/patient/clinician", {
      method: "POST",
      json: { clinician_id: clinician.id, name: clinician.name },
      auth: true,
    }),

  journal: () => request("/patient/journal", { auth: true }),

  intakeStatus: () => request("/patient/intake-status", { auth: true }),

  discardSession: (sessionId) =>
    request(`/patient/session/${encodeURIComponent(sessionId)}/discard`, {
      method: "POST",
      auth: true,
    }),

  progress: (sessionId) => {
    const q = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : "";
    return request(`/patient/progress${q}`, { auth: true });
  },

  start: (payload) =>
    request("/session/start", {
      method: "POST",
      json: startPayload({ ...(payload || {}), language_code: "en-IN" }),
      auth: true,
    }),

  /** Non-streaming turn. Returns { assistant, chips, session, safety_gate, done }. */
  send: (sessionId, text, { source = "text", wantChips = true } = {}) =>
    request("/session/message", {
      method: "POST",
      json: {
        session_id: sessionId,
        text,
        source,
        language_code: "en-IN",
        want_chips: wantChips,
      },
      auth: true,
    }),

  /** Speech to text. `blob` is a 16 kHz mono WAV. */
  async stt(blob, languageCode) {
    const form = new FormData();
    form.append("file", blob, "speech.wav");
    form.append("language_code", "en-IN");
    form.append("mode", "transcribe");

    const res = await fetch("/api/voice/stt", { method: "POST", body: form });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const d = data?.detail;
      throw new ApiError(typeof d === "string" ? d : "Could not transcribe that", res.status);
    }
    return data;
  },

  /** Reply text to a playable audio blob (ElevenLabs mp3 or Sarvam wav). */
  async tts(text, languageCode) {
    const res = await fetch("/api/voice/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, language_code: "en-IN" }),
    });
    if (!res.ok) throw new ApiError("Voice unavailable", res.status);
    return res.blob();
  },

  /**
   * Streaming turn over SSE. Calls onDelta as reply text arrives so the caller
   * can speak or render it early. Resolves with the final event.
   */
  async stream(sessionId, text, { source = "voice", wantChips = false, onDelta, signal } = {}) {
    const headers = { "Content-Type": "application/json" };
    const t = token.get();
    if (t) headers.Authorization = `Bearer ${t}`;
    const res = await fetch("/api/session/voice_stream", {
      method: "POST",
      headers,
      body: JSON.stringify({
        session_id: sessionId,
        text,
        source,
        language_code: "en-IN",
        want_chips: wantChips,
      }),
      signal,
    });
    if (!res.ok || !res.body) {
      throw new ApiError("Karma could not answer that turn", res.status);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let full = "";
    let final = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const frames = buffer.split("\n\n");
      buffer = frames.pop() || "";

      for (const frame of frames) {
        const line = frame.trim();
        if (!line.startsWith("data:")) continue;
        let event;
        try {
          event = JSON.parse(line.slice(5).trim());
        } catch {
          continue;
        }
        if (event.type === "assistant_delta") {
          full += event.delta;
          onDelta?.(full, event.delta);
        } else if (event.type === "final") {
          final = event;
        } else if (event.type === "error") {
          throw new ApiError(event.error || "Turn failed", 502);
        }
      }
    }

    const assistant = final?.assistant || full;
    return {
      assistant,
      chips: final?.chips || [],
      session: final?.session || null,
      safetyGate: !!final?.safety_gate,
      safety_gate: !!final?.safety_gate,
      safetyInterrupt: !!final?.safety_interrupt,
      done: !!final?.done,
    };
  },
};

/* ---------- clinician ---------- */

export const doctorApi = {
  users: () => request("/auth/users"),

  async login(username, password) {
    const data = await request("/auth/login", { method: "POST", json: { username, password } });
    token.set(data.token);
    adoptUser(data.user);
    return data.user;
  },

  async logout() {
    try {
      const { getSupabase } = await import("./supabase");
      await getSupabase()?.auth.signOut();
    } catch {
      /* ignore */
    }
    try {
      await request("/auth/logout", { method: "POST", auth: true });
    } catch {
      /* the local token is cleared either way */
    }
    token.clear();
    clearLocalIntake();
  },

  me: () => request("/auth/me", { auth: true }),

  /** Patient profiles (one row per patient) plus their latest useful call. */
  caseload: () => request("/clinician/sessions", { auth: true }),

  profile: (patientId) => request(`/clinician/patient/${patientId}`, { auth: true }),

  /** { record, patient, view_role } — the full provisional formulation. */
  record: (sessionId) => request(`/clinician/session/${sessionId}/record`, { auth: true }),

  packet: (sessionId) => request(`/clinician/session/${sessionId}/packet.json`, { auth: true }),

  packetMarkdown: (sessionId) => request(`/clinician/session/${sessionId}/packet.md`, { auth: true }),

  /** Grounded Q&A over one record. Answers cite item IDs, and say so when it's a gap. */
  ask: (sessionId, question) =>
    request(`/clinician/session/${sessionId}/ask`, { method: "POST", json: { question }, auth: true }),

  assign: (sessionId, assignedTo) =>
    request(`/clinician/session/${sessionId}/assign`, {
      method: "POST",
      json: { assigned_to: assignedTo || null },
      auth: true,
    }),

  signOff: (sessionId, payload) =>
    request(`/clinician/session/${sessionId}/sign-off`, {
      method: "POST",
      json: payload,
      auth: true,
    }),

  reviewCausality: (sessionId, payload) =>
    request(`/clinician/session/${sessionId}/causality-review`, {
      method: "POST", json: payload, auth: true,
    }),

  reviewPsychosis: (sessionId, payload) =>
    request(`/clinician/session/${sessionId}/psychosis-review`, {
      method: "POST", json: payload, auth: true,
    }),
  reviewPmddProspective: (sessionId, payload) =>
    request(`/clinician/session/${sessionId}/pmdd-prospective-review`, {method:"POST", json:payload, auth:true}),

  reviewPsychosisCongruence: (sessionId, payload) =>
    request(`/clinician/session/${sessionId}/psychosis-congruence`, {
      method: "POST", json: payload, auth: true,
    }),

  reviewMddContextSpecifier: (sessionId, payload) =>
    request(`/clinician/session/${sessionId}/mdd-context-specifier-review`, {
      method: "POST", json: payload, auth: true,
    }),

  reviewAdjustment: (sessionId,payload) => request(`/clinician/session/${sessionId}/adjustment-review`,{method:"POST",json:payload,auth:true}),

  reviewBipolarRemission: (sessionId, payload) =>
    request(`/clinician/session/${sessionId}/bipolar-remission-review`, {
      method: "POST", json: payload, auth: true,
    }),

  annotate: (sessionId, payload) =>
    request(`/clinician/session/${sessionId}/annotation`, {
      method: "POST",
      json: payload,
      auth: true,
    }),

  stats: () => request("/clinician/stats", { auth: true }),
};

export const health = () => request("/health");
