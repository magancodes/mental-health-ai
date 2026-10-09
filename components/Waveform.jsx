"use client";

import { useEffect, useRef } from "react";

/**
 * Sixteen bars driven by the live microphone spectrum.
 *
 * Heights are written straight to the DOM inside one animation frame loop
 * rather than held in state — at 60fps, state would re-render the whole session
 * screen on every frame. When there is no analyser (before the call connects)
 * the bars drift gently so the screen is never dead.
 */

const BARS = 16;
const MIN_H = 10;
const MAX_H = 132;

export default function Waveform({ analyserRef, active = false, className = "" }) {
  const barsRef = useRef([]);

  useEffect(() => {
    const reduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

    const smoothed = new Float32Array(BARS);
    let frame;

    // Resting pose for reduced motion — shaped, but still.
    if (reduced) {
      barsRef.current.forEach((el, i) => {
        if (el) el.style.height = `${MIN_H + (0.18 + 0.1 * Math.sin(i * 0.6)) * MAX_H}px`;
      });
      return undefined;
    }

    const draw = () => {
      frame = requestAnimationFrame(draw);
      const els = barsRef.current;
      if (!els[0]) return;

      const analyser = analyserRef?.current;

      if (!analyser || !active) {
        const t = performance.now() / 640;
        for (let i = 0; i < BARS; i++) {
          const target = 0.1 + 0.06 * Math.sin(t + i * 0.55);
          smoothed[i] += (target - smoothed[i]) * 0.08;
          if (els[i]) els[i].style.height = `${MIN_H + smoothed[i] * MAX_H}px`;
        }
        return;
      }

      const bins = new Uint8Array(analyser.frequencyBinCount);
      analyser.getByteFrequencyData(bins);

      // Speech energy sits in the lower part of the spectrum; the top 40% is
      // mostly empty and would flatten every bar on the right.
      const usable = Math.floor(bins.length * 0.6);
      const per = Math.max(1, Math.floor(usable / BARS));

      for (let i = 0; i < BARS; i++) {
        let sum = 0;
        for (let j = 0; j < per; j++) sum += bins[i * per + j] || 0;
        const target = Math.min(1, (sum / per / 255) * 1.9);
        // Rise fast, fall slow — reads as a voice rather than a flicker.
        smoothed[i] += (target - smoothed[i]) * (target > smoothed[i] ? 0.45 : 0.13);
        if (els[i]) els[i].style.height = `${MIN_H + smoothed[i] * MAX_H}px`;
      }
    };

    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [analyserRef, active]);

  return (
    <div
      className={`flex items-center justify-center gap-[7px] h-[170px] ${className}`}
      aria-hidden="true"
    >
      {Array.from({ length: BARS }).map((_, i) => (
        <span
          key={i}
          ref={(el) => {
            barsRef.current[i] = el;
          }}
          style={{ height: `${MIN_H}px` }}
          className={`w-[7px] rounded-full transition-colors ${
            i < 6 ? "bg-action" : i < 10 ? "bg-brand" : "bg-accent"
          }`}
        />
      ))}
    </div>
  );
}
