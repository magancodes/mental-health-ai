(() => {
  const state = {
    sessionId: null,
    inCall: false,
    busy: false,
    recording: false,
    startedAt: null,
    timer: null,
    callGen: 0,
    language: localStorage.getItem("karma_lang") || "hi-IN",
    mediaStream: null,
    audioCtx: null,
    processor: null,
    source: null,
    analyser: null,
    pcmChunks: [],
    audioEl: null,
    // VAD
    vadRaf: null,
    vadArmed: false, // true when we're allowed to auto-capture the patient's turn
    speaking: false, // assistant TTS currently playing
    voiceMs: 0,
    silenceMs: 0,
    lastFrameAt: 0,
  };

  const $ = (id) => document.getElementById(id);
  const TARGET_RATE = 16000;

  // --- VAD tuning ---
  const SPEECH_RMS = 0.018; // amplitude threshold to call it "speech"
  const BARGE_RMS = 0.03; // slightly higher bar to interrupt TTS (avoid false cut on echo/noise)
  const MIN_SPEECH_MS = 220; // ignore blips shorter than this
  const END_SILENCE_MS = 750; // silence needed to consider the utterance finished
  const MAX_UTTERANCE_MS = 20000; // hard cap per turn

  function toast(msg) {
    const el = $("toast");
    el.hidden = false;
    el.textContent = msg;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { el.hidden = true; }, 3500);
  }

  function setMode(mode) {
    const av = $("avatar");
    av.classList.remove("listening", "speaking");
    if (mode) av.classList.add(mode);
  }

  function setStatus(status, caption) {
    if (status != null) $("status").textContent = status;
    if (caption != null) $("caption").textContent = caption;
  }

  function tick() {
    if (!state.startedAt) return;
    const s = Math.floor((Date.now() - state.startedAt) / 1000);
    $("callTimer").textContent =
      `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  }

  function currentLang() {
    return ($("langSelect") && $("langSelect").value) || state.language || "hi-IN";
  }

  function readyForUser(promptText) {
    setMode(null);
    setStatus("your turn", promptText || "just start talking");
    $("typeForm").hidden = false;
    armListening();
  }

  function stopSpeak() {
    if (state.audioEl) {
      try {
        state.audioEl.pause();
        state.audioEl.removeAttribute("src");
        state.audioEl.load();
      } catch (_) {}
      state.audioEl = null;
    }
    state.speaking = false;
  }

  async function speakSarvam(text) {
    const line = (text || "").trim();
    if (!line) return;
    const gen = state.callGen;
    stopSpeak();
    state.speaking = true;
    setMode("speaking");
    try {
      const res = await fetch("/api/voice/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: line, language_code: currentLang() }),
      });
      if (!res.ok) throw new Error(await res.text());
      if (gen !== state.callGen) return;
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      state.audioEl = audio;
      const clear = () => {
        URL.revokeObjectURL(url);
        state.speaking = false;
        if (gen !== state.callGen) return;
        if (state.inCall && !state.recording) setMode(null);
      };
      audio.onended = clear;
      audio.onerror = clear;
      await audio.play();
    } catch (_) {
      state.speaking = false;
      if (gen === state.callGen) {
        setMode(null);
        toast("couldn't play voice — read the text");
      }
    }
  }

  function speakThenReady(text) {
    const line = (text || "").trim();
    setStatus("your turn", line);
    // Speak first — barge-in (below) lets the patient cut in early if they start talking.
    speakSarvam(line);
    armListening();
    $("typeForm").hidden = false;
  }

  async function ensureMic() {
    if (state.mediaStream) return state.mediaStream;
    state.mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        channelCount: 1,
      },
    });
    return state.mediaStream;
  }

  function downsample(float32, inRate, outRate) {
    if (outRate === inRate) return float32;
    const ratio = inRate / outRate;
    const len = Math.floor(float32.length / ratio);
    const out = new Float32Array(len);
    for (let i = 0; i < len; i++) {
      const idx = Math.floor(i * ratio);
      out[i] = float32[idx];
    }
    return out;
  }

  function encodeWav(float32, sampleRate) {
    const n = float32.length;
    const buffer = new ArrayBuffer(44 + n * 2);
    const view = new DataView(buffer);
    const writeStr = (off, s) => {
      for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i));
    };
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + n * 2, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, n * 2, true);
    let offset = 44;
    for (let i = 0; i < n; i++) {
      const s = Math.max(-1, Math.min(1, float32[i]));
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      offset += 2;
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  // --- Audio graph: set up once per call, torn down on end. Analyser drives
  // the voice-activity detector; the same mic feed is downsampled + recorded
  // into pcmChunks whenever the VAD says the patient is speaking.
  function setupAudioGraph(stream) {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    analyser.smoothingTimeConstant = 0.15;
    const processor = ctx.createScriptProcessor(4096, 1, 1);

    processor.onaudioprocess = (e) => {
      if (!state.recording) return;
      const input = e.inputBuffer.getChannelData(0);
      state.pcmChunks.push(new Float32Array(input));
    };

    const mute = ctx.createGain();
    mute.gain.value = 0;
    source.connect(analyser);
    source.connect(processor);
    processor.connect(mute);
    mute.connect(ctx.destination);

    state.audioCtx = ctx;
    state.source = source;
    state.analyser = analyser;
    state.processor = processor;
  }

  function teardownAudioGraph() {
    if (state.vadRaf) cancelAnimationFrame(state.vadRaf);
    state.vadRaf = null;
    try { state.processor?.disconnect(); } catch (_) {}
    try { state.analyser?.disconnect(); } catch (_) {}
    try { state.source?.disconnect(); } catch (_) {}
    try { state.audioCtx?.close(); } catch (_) {}
    state.processor = null;
    state.analyser = null;
    state.source = null;
    state.audioCtx = null;
    state.pcmChunks = [];
    state.recording = false;
    state.vadArmed = false;
  }

  function rms(data) {
    let sum = 0;
    for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
    return Math.sqrt(sum / data.length);
  }

  function armListening() {
    state.vadArmed = true;
    state.voiceMs = 0;
    state.silenceMs = 0;
    state.lastFrameAt = performance.now();
    if (!state.recording) setMode("listening");
  }

  function disarmListening() {
    state.vadArmed = false;
  }

  // Runs continuously for the whole call. Detects speech onset (starts
  // recording, and if the assistant is mid-sentence, barges in and cuts
  // the TTS immediately), then detects trailing silence to end the turn.
  function vadLoop() {
    state.vadRaf = requestAnimationFrame(vadLoop);
    if (!state.analyser) return;
    const now = performance.now();
    const dt = now - (state.lastFrameAt || now);
    state.lastFrameAt = now;

    const buf = new Float32Array(state.analyser.fftSize);
    state.analyser.getFloatTimeDomainData(buf);
    const level = rms(buf);

    if (state.speaking) {
      // Assistant is talking — only a clearly deliberate voice cuts it off.
      if (level > BARGE_RMS) {
        stopSpeak();
        setStatus("go ahead", "listening…");
        beginRecording();
        state.voiceMs = MIN_SPEECH_MS; // already past the debounce, start capturing now
      }
      return;
    }

    if (!state.vadArmed || state.busy) return;

    if (level > SPEECH_RMS) {
      state.voiceMs += dt;
      state.silenceMs = 0;
      if (!state.recording && state.voiceMs >= MIN_SPEECH_MS) {
        beginRecording();
      }
    } else if (state.recording) {
      state.silenceMs += dt;
      if (state.silenceMs >= END_SILENCE_MS) {
        finishRecording();
      } else if (state.silenceMs === 0) {
        // no-op
      }
    } else {
      state.voiceMs = 0;
    }

    if (state.recording && performance.now() - state.recordStartAt > MAX_UTTERANCE_MS) {
      finishRecording();
    }
  }

  function beginRecording() {
    if (state.recording) return;
    state.recording = true;
    state.pcmChunks = [];
    state.recordStartAt = performance.now();
    setMode("listening");
    setStatus("listening…", "go ahead, I'm listening");
  }

  function finishRecording() {
    if (!state.recording) return;
    state.recording = false;
    state.vadArmed = false;
    const chunks = state.pcmChunks;
    state.pcmChunks = [];
    const rate = state.audioCtx ? state.audioCtx.sampleRate : 48000;
    let total = 0;
    for (const c of chunks) total += c.length;
    if (total / rate < 0.35) {
      // too short — go back to listening rather than firing a near-empty request
      armListening();
      return;
    }
    const merged = new Float32Array(total);
    let off = 0;
    for (const c of chunks) {
      merged.set(c, off);
      off += c.length;
    }
    const down = downsample(merged, rate, TARGET_RATE);
    const wav = encodeWav(down, TARGET_RATE);
    transcribeAndSend(wav);
  }

  async function transcribeAndSend(blob) {
    state.busy = true;
    disarmListening();
    $("typeForm").hidden = true;
    setMode(null);
    setStatus("hearing you…", "one sec");
    try {
      const fd = new FormData();
      fd.append("file", blob, "speech.wav");
      fd.append("language_code", currentLang());
      fd.append("mode", currentLang() === "hi-IN" ? "codemix" : "transcribe");
      const res = await fetch("/api/voice/stt", { method: "POST", body: fd });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data);
        throw new Error(detail || "STT failed");
      }
      const text = (data.transcript || "").trim();
      if (data.language_code && data.language_code !== "unknown" && currentLang() === "unknown") {
        state.language = data.language_code;
        if ($("langSelect")) $("langSelect").value = data.language_code;
      }
      if (!text) {
        state.busy = false;
        toast("didn't catch that — try again");
        readyForUser("didn't catch that — try again");
        return;
      }
      state.busy = false;
      await sendUserText(text);
    } catch (err) {
      state.busy = false;
      toast(err.message || String(err));
      readyForUser("glitch — try again, or type");
    }
  }

  async function startCall() {
    if (state.busy) return;
    state.callGen += 1;
    stopSpeak();
    teardownAudioGraph();
    state.language = currentLang();
    localStorage.setItem("karma_lang", state.language);
    $("langSelect").disabled = true;
    $("ended").hidden = true;
    $("btnStart").hidden = true;
    $("btnStart").disabled = true;
    $("btnEnd").hidden = false;
    $("typeForm").hidden = true;
    state.inCall = true;
    state.busy = true;
    state.recording = false;
    state.startedAt = Date.now();
    clearInterval(state.timer);
    state.timer = setInterval(tick, 500);
    setStatus("connecting…", "one sec");

    try {
      const stream = await ensureMic();
      setupAudioGraph(stream);
      state.vadRaf = requestAnimationFrame(vadLoop);

      const res = await fetch("/api/session/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language_code: state.language }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Start failed");
      state.sessionId = data.session.id;
      state.busy = false;
      speakThenReady(data.assistant);
    } catch (err) {
      state.busy = false;
      toast(err.message || String(err));
      endCall(false);
    } finally {
      $("btnStart").disabled = false;
    }
  }

  function endCall(showThanks = true) {
    state.callGen += 1;
    state.inCall = false;
    state.busy = false;
    teardownAudioGraph();
    stopSpeak();
    if (state.mediaStream) {
      state.mediaStream.getTracks().forEach((t) => t.stop());
      state.mediaStream = null;
    }
    clearInterval(state.timer);
    $("langSelect").disabled = false;
    $("btnStart").hidden = false;
    $("btnEnd").hidden = true;
    $("typeForm").hidden = true;
    $("callTimer").textContent = "ready";
    setMode(null);
    setStatus("call ended", "start again anytime");
    if (showThanks) $("ended").hidden = false;
  }

  async function sendUserText(text) {
    const msg = (text || "").trim();
    if (!msg || !state.sessionId || !state.inCall || state.busy) return;

    state.busy = true;
    disarmListening();
    stopSpeak();
    $("typeForm").hidden = true;
    $("textInput").value = "";
    setMode(null);
    setStatus("one sec…", msg);

    let full = "";
    try {
      const res = await fetch("/api/session/voice_stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: state.sessionId,
          text: msg,
          source: "voice",
          language_code: currentLang(),
        }),
      });
      if (!res.ok) throw new Error(await res.text());

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      let softDone = false;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const chunks = buf.split("\n\n");
        buf = chunks.pop() || "";
        for (const chunk of chunks) {
          const line = chunk.trim();
          if (!line.startsWith("data:")) continue;
          const ev = JSON.parse(line.slice(5).trim());
          if (ev.type === "assistant_delta") {
            full += ev.delta;
            $("caption").textContent = full;
          } else if (ev.type === "final") {
            if (!full && ev.assistant) full = ev.assistant;
            softDone = !!ev.done;
          } else if (ev.type === "error") {
            throw new Error(ev.error || "Error");
          }
        }
      }

      state.busy = false;
      if (softDone) {
        const wrap = full || "Thanks for sharing — that helps.";
        setStatus("enough for now", wrap);
        speakThenReady(wrap);
      } else {
        speakThenReady(full || "thoda aur batao?");
      }
    } catch (err) {
      state.busy = false;
      toast(err.message || String(err));
      readyForUser("glitch — talk or type again");
    }
  }

  async function loadLanguages() {
    try {
      const res = await fetch("/api/voice/languages");
      const data = await res.json();
      const sel = $("langSelect");
      if (!sel || !data.languages) return;
      const keep = state.language;
      sel.innerHTML = "";
      for (const lang of data.languages) {
        const opt = document.createElement("option");
        opt.value = lang.code;
        opt.textContent = lang.code === "hi-IN"
          ? "Hinglish"
          : (lang.tts ? lang.name : `${lang.name} (STT)`);
        sel.appendChild(opt);
      }
      sel.value = keep;
      if (sel.value !== keep) sel.value = "hi-IN";
    } catch (_) {}
  }

  $("langSelect").value = state.language;
  $("langSelect").onchange = () => {
    state.language = $("langSelect").value;
    localStorage.setItem("karma_lang", state.language);
  };

  $("btnStart").onclick = startCall;
  $("btnEnd").onclick = () => endCall(true);
  $("btnAgain").onclick = () => {
    $("ended").hidden = true;
    startCall();
  };
  $("typeForm").onsubmit = (e) => {
    e.preventDefault();
    sendUserText($("textInput").value);
  };

  loadLanguages();
})();
