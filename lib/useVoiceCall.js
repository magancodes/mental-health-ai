"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { activeSession, forceNewIntake, patientApi } from "@/lib/api";

/**
 * Hands-free voice call with barge-in.
 *
 * The microphone opens once for the whole call and never closes. An analyser
 * node drives a voice-activity detector on every animation frame, which decides
 * when the patient started talking and when they stopped — so there is no button
 * to hold. While Karma is speaking the detector stays live, so talking over her
 * cuts the playback mid-word and starts capturing instead.
 *
 * Two thresholds, not one: speech onset trips at SPEECH_RMS, but interrupting
 * playback needs the higher BARGE_RMS. That gap is what stops Karma hearing her
 * own voice through the speaker and cutting herself off.
 */

const TARGET_RATE = 16000;
const SPEECH_RMS = 0.018;
const BARGE_RMS = 0.03;
const MIN_SPEECH_MS = 220;
const END_SILENCE_MS = 750;
const MAX_UTTERANCE_MS = 20000;
const MIN_CAPTURE_S = 0.35;

function downsample(input, inRate, outRate) {
  if (outRate === inRate) return input;
  const ratio = inRate / outRate;
  const length = Math.floor(input.length / ratio);
  const out = new Float32Array(length);
  for (let i = 0; i < length; i++) out[i] = input[Math.floor(i * ratio)];
  return out;
}

function encodeWav(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const str = (offset, s) => {
    for (let i = 0; i < s.length; i++) view.setUint8(offset + i, s.charCodeAt(i));
  };
  str(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  str(8, "WAVE");
  str(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  str(36, "data");
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    offset += 2;
  }
  return new Blob([buffer], { type: "audio/wav" });
}

function rms(frame) {
  let sum = 0;
  for (let i = 0; i < frame.length; i++) sum += frame[i] * frame[i];
  return Math.sqrt(sum / frame.length);
}

export default function useVoiceCall({
  language = "en-IN",
  onTurn,
  onOpening,
  onResume,
  onSafetyGate,
  onComplete,
  onAlreadyComplete,
} = {}) {
  const [phase, setPhase] = useState("idle"); // idle | connecting | listening | capturing | thinking | speaking | ended
  const [reply, setReply] = useState("");
  const [heard, setHeard] = useState("");
  const [error, setError] = useState(null);
  const [sessionId, setSessionId] = useState(null);
  const [coverage, setCoverage] = useState(0);
  const [answered, setAnswered] = useState(0);
  const [elapsed, setElapsed] = useState(0);

  // Everything the rAF loop touches lives in refs — the loop must never depend
  // on a re-render to see current values.
  const gen = useRef(0);
  const phaseRef = useRef("idle");
  const streamRef = useRef(null);
  const ctxRef = useRef(null);
  const sourceRef = useRef(null);
  const analyserRef = useRef(null);
  const processorRef = useRef(null);
  const rafRef = useRef(null);
  const chunksRef = useRef([]);
  const audioRef = useRef(null);
  const sessionRef = useRef(null);
  const langRef = useRef("en-IN");

  // Callbacks live in a ref so the detector loop and the turn runner keep stable
  // identities. Without this, every parent re-render would rebuild the loop's
  // closure chain and the already-scheduled frame would hold stale handlers.
  const cb = useRef({ onTurn, onOpening, onResume, onSafetyGate, onComplete, onAlreadyComplete });
  useEffect(() => {
    cb.current = { onTurn, onOpening, onResume, onSafetyGate, onComplete, onAlreadyComplete };
  }, [onTurn, onOpening, onResume, onSafetyGate, onComplete, onAlreadyComplete]);

  const armedRef = useRef(false);
  const capturingRef = useRef(false);
  const speakingRef = useRef(false);
  const voiceMsRef = useRef(0);
  const silenceMsRef = useRef(0);
  const lastFrameRef = useRef(0);
  const captureStartRef = useRef(0);
  const levelRef = useRef(0);

  useEffect(() => {
    langRef.current = "en-IN";
  }, [language]);

  const setPhaseBoth = useCallback((next) => {
    phaseRef.current = next;
    setPhase(next);
  }, []);

  /* ---------- playback ---------- */

  const stopSpeaking = useCallback(() => {
    const el = audioRef.current;
    if (el) {
      try {
        el.pause();
        el.removeAttribute("src");
        el.load();
      } catch {
        /* already torn down */
      }
      audioRef.current = null;
    }
    speakingRef.current = false;
  }, []);

  const arm = useCallback(() => {
    armedRef.current = true;
    voiceMsRef.current = 0;
    silenceMsRef.current = 0;
    lastFrameRef.current = performance.now();
    if (!capturingRef.current) setPhaseBoth("listening");
  }, [setPhaseBoth]);

  const speak = useCallback(
    async (text) => {
      const line = (text || "").trim();
      if (!line) return;
      const mine = gen.current;
      stopSpeaking();
      speakingRef.current = true;
      setPhaseBoth("speaking");
      try {
        const blob = await patientApi.tts(line, langRef.current);
        if (mine !== gen.current) return;
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audioRef.current = audio;
        const finish = () => {
          URL.revokeObjectURL(url);
          speakingRef.current = false;
          if (mine !== gen.current) return;
          if (!capturingRef.current) arm();
        };
        audio.onended = finish;
        audio.onerror = finish;
        await audio.play();
      } catch {
        // No voice is survivable — the reply is on screen. Keep listening.
        speakingRef.current = false;
        if (mine === gen.current) arm();
      }
    },
    [arm, setPhaseBoth, stopSpeaking]
  );

  /* ---------- one turn ---------- */

  const runTurn = useCallback(
    async (text, source, { withVoice = true } = {}) => {
      const mine = gen.current;
      const said = (text || "").trim();
      if (!said || !sessionRef.current) return null;

      armedRef.current = false;
      capturingRef.current = false;
      setHeard(said);
      setReply("");
      setPhaseBoth("thinking");

      try {
        const result = withVoice
          ? await patientApi.stream(sessionRef.current, said, {
              source,
              languageCode: langRef.current,
              wantChips: source === "text",
              onDelta: (full) => {
                if (mine === gen.current) setReply(full);
              },
            })
          : await patientApi.send(sessionRef.current, said, {
              source,
              wantChips: true,
            });
        if (mine !== gen.current) return null;

        setReply(result.assistant);
        if (result.session?.coverage_pct != null) setCoverage(result.session.coverage_pct);
        if (result.session?.answered_count != null) setAnswered(result.session.answered_count);
        cb.current.onTurn?.({ patient: said, assistant: result.assistant, ...result });

        // The gate fires before playback so the UI can leave immediately.
        if (result.safetyGate || result.safety_gate) cb.current.onSafetyGate?.(result);

        if (withVoice) {
          await speak(result.assistant);
          if (mine !== gen.current) return result;
        }

        if (result.done) {
          setPhaseBoth(withVoice ? "ended" : "idle");
          cb.current.onComplete?.(result);
        } else if (!withVoice) {
          setPhaseBoth("idle");
        }
        return result;
      } catch (err) {
        if (mine !== gen.current) return null;
        setError(err.message || "Something went wrong on that turn");
        if (withVoice) arm();
        else setPhaseBoth("idle");
        return null;
      }
    },
    [arm, setPhaseBoth, speak]
  );

  /* ---------- capture ---------- */

  const beginCapture = useCallback(() => {
    if (capturingRef.current) return;
    capturingRef.current = true;
    chunksRef.current = [];
    captureStartRef.current = performance.now();
    setPhaseBoth("capturing");
  }, [setPhaseBoth]);

  const endCapture = useCallback(async () => {
    if (!capturingRef.current) return;
    capturingRef.current = false;

    const chunks = chunksRef.current;
    chunksRef.current = [];
    const rate = ctxRef.current?.sampleRate || 48000;

    let total = 0;
    for (const c of chunks) total += c.length;

    // A cough should never become a turn.
    if (total / rate < MIN_CAPTURE_S) {
      arm();
      return;
    }

    const merged = new Float32Array(total);
    let offset = 0;
    for (const c of chunks) {
      merged.set(c, offset);
      offset += c.length;
    }
    const wav = encodeWav(downsample(merged, rate, TARGET_RATE), TARGET_RATE);

    const mine = gen.current;
    armedRef.current = false;
    setPhaseBoth("thinking");
    try {
      const stt = await patientApi.stt(wav, langRef.current);
      if (mine !== gen.current) return;
      const said = (stt.transcript || "").trim();
      if (!said) {
        arm();
        return;
      }
      await runTurn(said, "voice");
    } catch (err) {
      if (mine !== gen.current) return;
      setError(err.message || "Could not catch that");
      arm();
    }
  }, [arm, runTurn, setPhaseBoth]);

  /* ---------- the detector ---------- */

  const tick = useCallback(() => {
    rafRef.current = requestAnimationFrame(tick);
    const analyser = analyserRef.current;
    if (!analyser) return;

    const now = performance.now();
    const dt = now - (lastFrameRef.current || now);
    lastFrameRef.current = now;

    const frame = new Float32Array(analyser.fftSize);
    analyser.getFloatTimeDomainData(frame);
    const level = rms(frame);
    levelRef.current = level;

    // Barge-in: Karma is mid-sentence and the patient starts talking.
    if (speakingRef.current) {
      if (level > BARGE_RMS) {
        stopSpeaking();
        beginCapture();
        voiceMsRef.current = MIN_SPEECH_MS; // already past the debounce
      }
      return;
    }

    if (!armedRef.current && !capturingRef.current) return;

    if (level > SPEECH_RMS) {
      voiceMsRef.current += dt;
      silenceMsRef.current = 0;
      if (!capturingRef.current && voiceMsRef.current >= MIN_SPEECH_MS) beginCapture();
    } else if (capturingRef.current) {
      silenceMsRef.current += dt;
      if (silenceMsRef.current >= END_SILENCE_MS) {
        endCapture();
        return;
      }
    } else {
      voiceMsRef.current = 0;
    }

    if (capturingRef.current && now - captureStartRef.current > MAX_UTTERANCE_MS) {
      endCapture();
    }
  }, [beginCapture, endCapture, stopSpeaking]);

  /* ---------- lifecycle ---------- */

  const teardown = useCallback(() => {
    gen.current += 1;
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    rafRef.current = null;
    stopSpeaking();
    try {
      processorRef.current?.disconnect();
    } catch {}
    try {
      analyserRef.current?.disconnect();
    } catch {}
    try {
      sourceRef.current?.disconnect();
    } catch {}
    try {
      ctxRef.current?.close();
    } catch {}
    processorRef.current = null;
    analyserRef.current = null;
    sourceRef.current = null;
    ctxRef.current = null;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    chunksRef.current = [];
    armedRef.current = false;
    capturingRef.current = false;
    speakingRef.current = false;
    levelRef.current = 0;
  }, [stopSpeaking]);

  const start = useCallback(
    async (meta) => {
      teardown();
      gen.current += 1;
      const mine = gen.current;
      setError(null);
      setReply("");
      setHeard("");
      setElapsed(0);
      setPhaseBoth("connecting");

      try {
        const media = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
        });
        if (mine !== gen.current) {
          media.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = media;

        const Ctx = window.AudioContext || window.webkitAudioContext;
        const ctx = new Ctx();
        if (ctx.state === "suspended") await ctx.resume();
        const source = ctx.createMediaStreamSource(media);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 1024;
        analyser.smoothingTimeConstant = 0.15;
        const processor = ctx.createScriptProcessor(4096, 1, 1);
        processor.onaudioprocess = (e) => {
          if (!capturingRef.current) return;
          chunksRef.current.push(new Float32Array(e.inputBuffer.getChannelData(0)));
        };
        const mute = ctx.createGain();
        mute.gain.value = 0;
        source.connect(analyser);
        source.connect(processor);
        processor.connect(mute);
        mute.connect(ctx.destination);

        ctxRef.current = ctx;
        sourceRef.current = source;
        analyserRef.current = analyser;
        processorRef.current = processor;
        lastFrameRef.current = performance.now();
        rafRef.current = requestAnimationFrame(tick);

        const wantFresh = forceNewIntake.consume();
        const data = await patientApi.start({
          language_code: "en-IN",
          ...(wantFresh ? { force_new: true } : {}),
          ...(meta || {}),
        });
        if (mine !== gen.current) return;
        if (!data?.session?.id) throw new Error("Could not start a session");

        sessionRef.current = data.session.id;
        setSessionId(data.session.id);
        setReply(data.assistant);
        cb.current.onOpening?.(data.assistant, data.session.id);
        await speak(data.assistant);
      } catch (err) {
        if (mine !== gen.current) return;
        const denied = err?.name === "NotAllowedError" || err?.name === "NotFoundError";
        setError(denied ? "Karma needs your microphone for a call. You can type instead." : err.message);
        setPhaseBoth("idle");
        teardown();
      }
    },
    [setPhaseBoth, speak, teardown, tick]
  );

  const end = useCallback(() => {
    teardown();
    setPhaseBoth("ended");
  }, [setPhaseBoth, teardown]);

  /**
   * Typed input. Works with or without a mic call running — in chat mode there
   * is no session yet, so this opens one. Only speaks the reply if a voice call
   * is actually live; nobody wants a chat window talking at them.
   */
  const sendText = useCallback(
    async (text) => {
      const said = (text || "").trim();
      if (!said) return null;
      const voiceLive = !!ctxRef.current;
      stopSpeaking();

      if (!sessionRef.current) {
        gen.current += 1;
        try {
          const wantFresh = forceNewIntake.consume();
          const data = await patientApi.start({
            language_code: "en-IN",
            ...(wantFresh ? { force_new: true } : {}),
          });
          if (!data?.session?.id) throw new Error("Could not start a session");
          sessionRef.current = data.session.id;
          setSessionId(data.session.id);
          cb.current.onOpening?.(data.assistant, data.session.id, data.chips || [], data.session);
        } catch (err) {
          setError(err.message || "Cannot reach Karma");
          return null;
        }
      }
      return runTurn(said, "text", { withVoice: voiceLive });
    },
    [runTurn, stopSpeaking]
  );

  const startChat = useCallback(async () => {
    if (sessionRef.current) return;
    gen.current += 1;
    try {
      const wantFresh = forceNewIntake.consume();
      const data = await patientApi.start({
        language_code: "en-IN",
        ...(wantFresh ? { force_new: true } : {}),
      });
      if (!data?.session?.id) throw new Error("Could not start a session");
      sessionRef.current = data.session.id;
      setSessionId(data.session.id);
      activeSession.set(data.session.id);
      setReply(data.assistant);
      if (data.session?.coverage_pct != null) setCoverage(data.session.coverage_pct);
      if (data.session?.answered_count != null) setAnswered(data.session.answered_count);
      if (data.already_complete && !wantFresh) {
        cb.current.onAlreadyComplete?.(data);
        return;
      }
      if (!wantFresh && data.resumed && data.turns?.length) {
        cb.current.onResume?.(data.turns, data.session, data.chips || []);
      } else {
        cb.current.onOpening?.(data.assistant, data.session.id, data.chips || [], data.session);
      }
    } catch (err) {
      setError(err.message || "Cannot reach Karma");
    }
  }, []);

  // Call timer.
  useEffect(() => {
    const live = phase !== "idle" && phase !== "ended";
    if (!live) return;
    const id = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [phase]);

  useEffect(() => teardown, [teardown]);

  const live = phase !== "idle" && phase !== "ended";

  return {
    phase,
    live,
    reply,
    heard,
    error,
    sessionId,
    coverage,
    answered,
    elapsed,
    start,
    startChat,
    end,
    sendText,
    /** Read the live mic level without re-rendering — for the waveform. */
    levelRef,
    analyserRef,
    clearError: () => setError(null),
  };
}
