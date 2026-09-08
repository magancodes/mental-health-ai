(() => {
  const state = {
    sessionId: null,
    questions: [],
    busy: false,
    continuous: false,
    listening: false,
    speaking: false,
    recognition: null,
    speakQueue: [],
    speakTimer: null,
    partialBubble: null,
  };

  const $ = (id) => document.getElementById(id);
  const toast = (msg) => {
    const el = $("toast");
    el.hidden = false;
    el.textContent = msg;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { el.hidden = true; }, 4200);
  };

  async function api(path, opts = {}) {
    const res = await fetch(path, opts);
    const ct = res.headers.get("content-type") || "";
    const data = ct.includes("application/json") ? await res.json() : await res.text();
    if (!res.ok) {
      const msg = typeof data === "string" ? data : (data.detail || JSON.stringify(data));
      throw new Error(msg);
    }
    return data;
  }

  function escapeHtml(s) {
    return String(s)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  }

  function setStatus(label, detail) {
    $("kpiStatus").textContent = label;
    if (detail) $("kpiFocus").textContent = detail;
  }

  function setOrb(mode) {
    const orb = $("btnVoiceToggle");
    orb.classList.remove("live", "speaking");
    if (mode === "listen") {
      orb.classList.add("live");
      $("orbCore").textContent = "Listen";
      $("voiceModeLabel").textContent = "Listening… speak naturally";
    } else if (mode === "speak") {
      orb.classList.add("speaking");
      $("orbCore").textContent = "Karma";
      $("voiceModeLabel").textContent = "Karma is speaking";
    } else if (mode === "think") {
      $("orbCore").textContent = "…";
      $("voiceModeLabel").textContent = "Thinking…";
    } else {
      $("orbCore").textContent = state.continuous ? "Stop" : "Talk";
      $("voiceModeLabel").textContent = state.continuous
        ? "Voice call on — tap orb to stop"
        : "Tap to start continuous voice";
    }
  }

  function preferVoice() {
    const voices = window.speechSynthesis ? speechSynthesis.getVoices() : [];
    const prefer = [
      /en-IN/i, /Google UK English Female/i, /Microsoft Aria/i, /Samantha/i, /Female/i, /en-GB/i, /en-US/i,
    ];
    for (const re of prefer) {
      const v = voices.find((x) => re.test(x.name) || re.test(x.lang));
      if (v) return v;
    }
    return voices.find((v) => v.lang && v.lang.startsWith("en")) || voices[0] || null;
  }

  function stopSpeaking() {
    state.speaking = false;
    state.speakQueue = [];
    if (window.speechSynthesis) speechSynthesis.cancel();
  }

  function speakText(text, { onEnd } = {}) {
    if (!$("chkSpeak").checked || !window.speechSynthesis || !text.trim()) {
      if (onEnd) onEnd();
      return;
    }
    stopSpeaking();
    state.speaking = true;
    setOrb("speak");
    $("voiceStatus").textContent = "Speaking reply…";
    const u = new SpeechSynthesisUtterance(text.trim());
    const voice = preferVoice();
    if (voice) u.voice = voice;
    u.rate = 1.08;
    u.pitch = 1.0;
    u.onend = () => {
      state.speaking = false;
      if (onEnd) onEnd();
    };
    u.onerror = () => {
      state.speaking = false;
      if (onEnd) onEnd();
    };
    speechSynthesis.speak(u);
  }

  /** Speak sentence chunks as they arrive for lower perceived latency. */
  function enqueueSpeakChunk(sentence) {
    if (!$("chkSpeak").checked || !window.speechSynthesis || !sentence.trim()) return;
    state.speakQueue.push(sentence.trim());
    pumpSpeakQueue();
  }

  function pumpSpeakQueue() {
    if (state.speaking || !state.speakQueue.length) return;
    if (!$("chkSpeak").checked) {
      state.speakQueue = [];
      return;
    }
    const next = state.speakQueue.shift();
    state.speaking = true;
    setOrb("speak");
    const u = new SpeechSynthesisUtterance(next);
    const voice = preferVoice();
    if (voice) u.voice = voice;
    u.rate = 1.08;
    u.onend = () => {
      state.speaking = false;
      if (state.speakQueue.length) pumpSpeakQueue();
      else if (state.continuous && $("chkAutoListen").checked) startListening();
      else setOrb(state.continuous ? "idle" : "idle");
    };
    u.onerror = () => {
      state.speaking = false;
      if (state.continuous && $("chkAutoListen").checked) startListening();
    };
    speechSynthesis.speak(u);
  }

  function renderTranscript(turns = []) {
    const root = $("transcript");
    root.innerHTML = "";
    state.partialBubble = null;
    if (!turns.length) {
      root.innerHTML = `<div class="bubble assistant"><span class="who">Karma</span>Start a session to begin the mood interview.</div>`;
      return;
    }
    for (const t of turns) {
      appendBubble(t.role === "user" ? "user" : "assistant", t.text, t.source);
    }
  }

  function appendBubble(role, text, source) {
    const root = $("transcript");
    const div = document.createElement("div");
    div.className = `bubble ${role}`;
    const who = role === "user" ? "You" : "Karma";
    const src = source === "voice" ? `<span class="src">voice</span>` : "";
    div.innerHTML = `<span class="who">${who}</span><span class="body">${escapeHtml(text)}</span>${src}`;
    root.appendChild(div);
    root.scrollTop = root.scrollHeight;
    return div;
  }

  function ensurePartialAssistant() {
    if (state.partialBubble) return state.partialBubble;
    state.partialBubble = appendBubble("assistant", "", "voice");
    return state.partialBubble;
  }

  function groupQuestions() {
    const map = new Map();
    for (const q of state.questions) {
      if (!map.has(q.section)) map.set(q.section, []);
      map.get(q.section).push(q);
    }
    return map;
  }

  function renderSections(answers = {}, gaps = []) {
    const gapSet = new Set(gaps.map((g) => (typeof g === "string" ? g : g.id)));
    const groups = groupQuestions();
    $("sectionCount").textContent = `${groups.size} sections`;
    const root = $("sections");
    root.innerHTML = "";
    for (const [section, qs] of groups) {
      const filled = qs.filter((q) => answers[q.id] && answers[q.id].value != null && answers[q.id].value !== "" && answers[q.id].value !== "unknown").length;
      const pct = Math.round((filled / qs.length) * 100);
      const details = document.createElement("details");
      details.className = "section";
      if (["entry", "gate", "depression", "safety", "bipolar"].includes(section)) details.open = true;
      details.innerHTML = `<summary><span>${section}</span><span class="pct">${filled}/${qs.length} · ${pct}%</span></summary>`;
      const list = document.createElement("div");
      list.className = "q-list";
      for (const q of qs) {
        const a = answers[q.id];
        const done = a && a.value != null && a.value !== "" && a.value !== "unknown";
        const row = document.createElement("div");
        row.className = `q-row${done ? " filled" : ""}${q.safety ? " safety" : ""}`;
        const ansText = done ? String(a.value) : (gapSet.has(q.id) ? "needed" : "—");
        row.innerHTML = `<span class="q-id">${q.id}</span><span title="${escapeHtml(q.text)}">${escapeHtml(q.text)}</span><span class="q-ans${done ? " done" : ""}" title="${escapeHtml(ansText)}">${escapeHtml(ansText)}</span>`;
        list.appendChild(row);
      }
      details.appendChild(list);
      root.appendChild(details);
    }
  }

  function renderFlags(flags = []) {
    const root = $("flagList");
    root.innerHTML = "";
    if (!flags.length) {
      root.innerHTML = `<li class="empty">No safety signals yet</li>`;
      $("kpiSafety").textContent = "Clear";
      $("kpiSafety").className = "ok";
      $("kpiFlags").textContent = "no flags";
      return;
    }
    for (const f of flags) {
      const li = document.createElement("li");
      li.textContent = f;
      root.appendChild(li);
    }
    $("kpiSafety").textContent = "Review";
    $("kpiSafety").className = "bad";
    $("kpiFlags").textContent = flags.join(", ");
  }

  function updateKpis(session) {
    const cov = session.coverage_pct || 0;
    $("kpiCoverage").textContent = `${cov}%`;
    $("coverageBar").style.width = `${Math.min(100, cov)}%`;
    $("kpiAnswered").textContent = Object.keys(session.answers || {}).length;
    $("kpiGaps").textContent = `${(session.gaps || []).length} gaps`;
    $("sessionPill").textContent = `Session ${session.id}`;
  }

  async function refreshPacket(sessionId) {
    if (!sessionId) return;
    try {
      const [json, md] = await Promise.all([
        api(`/api/session/${sessionId}/packet.json`),
        api(`/api/session/${sessionId}/packet.md`),
      ]);
      $("pktNarrative").textContent = json.patient_narrative || "—";
      const ps = json.pathway_suggestion || {};
      $("pktPathway").innerHTML = `
        <li>Depression screen: <b>${ps.depression_screen_positive ? "positive" : "not established"}</b></li>
        <li>Bipolar screen: <b>${ps.bipolar_screen_positive_or_uncertain ? "positive/uncertain" : "not established"}</b></li>
        <li>Suggested scales: <b>${(ps.next_scales || []).join(", ") || "none yet"}</b></li>
      `;
      const hints = ps.differential_hints || [];
      $("pktHints").innerHTML = hints.length ? hints.map((h) => `<li>${escapeHtml(h)}</li>`).join("") : "<li>None yet</li>";
      const gaps = (json.questionnaire_completion || {}).unresolved_gaps || [];
      $("pktGaps").innerHTML = gaps.length
        ? gaps.map((g) => `<li><b>${escapeHtml(g.id)}</b> — ${escapeHtml(g.question)}</li>`).join("")
        : "<li>Core gaps cleared for this pass</li>";
      $("pktMd").textContent = typeof md === "string" ? md : JSON.stringify(md, null, 2);
      $("btnDlMd").href = `/api/session/${sessionId}/packet.md`;
      $("btnDlJson").href = `/api/session/${sessionId}/packet.json`;
      $("btnRefreshPacket").disabled = false;
    } catch (err) {
      toast(err.message);
    }
  }

  function applySession(session) {
    state.sessionId = session.id;
    renderTranscript(session.turns || []);
    renderSections(session.answers || {}, session.gaps || []);
    renderFlags(session.safety_flags || []);
    updateKpis(session);
    refreshPacket(session.id);
  }

  async function startSession() {
    stopListening();
    stopSpeaking();
    state.busy = true;
    try {
      const data = await api("/api/session/start", { method: "POST" });
      applySession(data.session);
      setStatus("Ready", "Voice or text");
      // Speak opening for voice-first feel
      speakText(data.assistant, {
        onEnd: () => {
          if (state.continuous && $("chkAutoListen").checked) startListening();
          else setOrb("idle");
        },
      });
    } catch (err) {
      toast(err.message);
    } finally {
      state.busy = false;
    }
  }

  async function streamVoiceTurn(text, source = "voice") {
    if (!text.trim()) return;
    if (!state.sessionId) await startSession();
    stopListening();
    stopSpeaking();
    state.busy = true;
    setOrb("think");
    setStatus("Thinking…", "streaming");
    $("voiceStatus").textContent = "Getting reply…";
    $("wave").hidden = false;

    appendBubble("user", text, source);
    const partial = ensurePartialAssistant();
    const bodyEl = partial.querySelector(".body");
    let full = "";
    let spokenUpto = 0;

    try {
      const res = await fetch("/api/session/voice_stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: state.sessionId, text, source }),
      });
      if (!res.ok) throw new Error(await res.text());
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const part of parts) {
          const line = part.trim();
          if (!line.startsWith("data:")) continue;
          const event = JSON.parse(line.slice(5).trim());
          if (event.type === "assistant_delta") {
            full += event.delta;
            bodyEl.textContent = full;
            $("transcript").scrollTop = $("transcript").scrollHeight;
            // Speak complete sentences as they arrive
            const slice = full.slice(spokenUpto);
            const m = slice.match(/^(.*?[\.!\?](?:\s|$))/);
            if (m && m[1].trim().length > 12) {
              enqueueSpeakChunk(m[1]);
              spokenUpto += m[1].length;
            }
          } else if (event.type === "final") {
            // flush remainder to TTS
            const rest = full.slice(spokenUpto).trim();
            if (rest) enqueueSpeakChunk(rest);
            else if (!state.speakQueue.length && !state.speaking) {
              // nothing spoken yet (tiny reply) — speak all
              if (full.trim()) enqueueSpeakChunk(full.trim());
            }
            state.partialBubble = null;
            applySession(event.session);
            if (event.focus) $("kpiFocus").textContent = `Focus: ${event.focus.join(", ")}`;
            setStatus(event.done ? "Packet ready" : "In call", "voice");
            if (!$("chkSpeak").checked && state.continuous && $("chkAutoListen").checked) {
              startListening();
            }
          } else if (event.type === "error") {
            throw new Error(event.error || "stream error");
          }
        }
      }
    } catch (err) {
      toast(err.message);
      setOrb("idle");
      if (state.continuous) startListening();
    } finally {
      state.busy = false;
      $("wave").hidden = true;
      if (!state.speaking && !state.speakQueue.length) {
        if (state.continuous && $("chkAutoListen").checked) startListening();
        else setOrb("idle");
      }
    }
  }

  function getRecognition() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return null;
    if (state.recognition) return state.recognition;
    const rec = new SR();
    rec.lang = "en-IN";
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;
    rec.onstart = () => {
      state.listening = true;
      setOrb("listen");
      $("voiceStatus").textContent = "Listening — pause when finished";
      $("wave").hidden = false;
      setStatus("Listening", "speak now");
    };
    rec.onresult = (e) => {
      let interim = "";
      let finalText = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) finalText += t;
        else interim += t;
      }
      if (interim) $("voiceStatus").textContent = interim;
      if (finalText.trim()) {
        // barge-in: stop Karma if user talks
        stopSpeaking();
        streamVoiceTurn(finalText.trim(), "voice");
      }
    };
    rec.onerror = (e) => {
      state.listening = false;
      $("wave").hidden = true;
      if (e.error === "no-speech" && state.continuous) {
        startListening();
        return;
      }
      $("voiceStatus").textContent = `Mic: ${e.error}`;
      setOrb("idle");
    };
    rec.onend = () => {
      state.listening = false;
      $("wave").hidden = true;
      // If continuous and not busy/speaking, restart quickly
      if (state.continuous && !state.busy && !state.speaking && $("chkAutoListen").checked) {
        setTimeout(() => {
          if (state.continuous && !state.busy && !state.speaking && !state.listening) startListening();
        }, 180);
      } else if (!state.continuous) {
        setOrb("idle");
      }
    };
    state.recognition = rec;
    return rec;
  }

  function startListening() {
    if (state.busy || state.speaking) return;
    const rec = getRecognition();
    if (!rec) {
      toast("Speech recognition not supported in this browser — use Chrome/Edge");
      return;
    }
    try {
      stopSpeaking();
      rec.start();
    } catch (_) {
      // already started
    }
  }

  function stopListening() {
    state.listening = false;
    try { state.recognition && state.recognition.stop(); } catch (_) {}
  }

  function toggleContinuous() {
    state.continuous = !state.continuous;
    $("btnVoiceToggle").setAttribute("aria-pressed", String(state.continuous));
    if (state.continuous) {
      toast("Voice call started");
      if (!state.sessionId) {
        startSession().then(() => {});
      } else {
        startListening();
      }
    } else {
      stopListening();
      stopSpeaking();
      setOrb("idle");
      $("voiceStatus").textContent = "Voice call stopped";
      setStatus("Paused", "—");
    }
  }

  async function sendText(text) {
    if (!text.trim()) return;
    await streamVoiceTurn(text.trim(), "text");
  }

  // Push-to-talk (single utterance)
  $("btnMic").addEventListener("click", () => {
    if (state.listening) {
      stopListening();
      return;
    }
    state.continuous = false;
    startListening();
  });

  $("btnVoiceToggle").addEventListener("click", toggleContinuous);
  $("btnNew").addEventListener("click", () => {
    state.continuous = false;
    startSession();
  });
  $("btnRefreshPacket").addEventListener("click", () => refreshPacket(state.sessionId));
  $("textForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const v = $("textInput").value;
    $("textInput").value = "";
    sendText(v);
  });

  if (window.speechSynthesis) {
    speechSynthesis.onvoiceschanged = () => preferVoice();
  }

  async function boot() {
    try {
      const health = await api("/api/health");
      $("healthPill").textContent = `Chat: ${health.chat_model} · Voice: browser STT+TTS`;
      $("healthPill").classList.add("ok");
    } catch (_) {
      $("healthPill").textContent = "API offline";
      $("healthPill").classList.add("bad");
    }
    try {
      state.questions = await api("/api/questions");
      renderSections({}, []);
    } catch (err) {
      toast(err.message);
    }
    await startSession();
  }

  boot();
})();
