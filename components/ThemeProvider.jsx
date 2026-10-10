"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";

const STORAGE_KEY = "karma_color_mode";
const ThemeCtx = createContext(null);

export function readStoredMode() {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === "light" || stored === "dark") return stored;
  } catch {
    /* ignore */
  }
  if (typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches) {
    return "dark";
  }
  return "light";
}

export function applyMode(mode) {
  if (typeof document === "undefined") return;
  document.documentElement.setAttribute("data-mode", mode);
  try {
    localStorage.setItem(STORAGE_KEY, mode);
  } catch {
    /* ignore */
  }
}

/** Blocking boot script — keep in sync with readStoredMode / applyMode. */
export const THEME_BOOT_SCRIPT = `(function(){try{var k=${JSON.stringify(STORAGE_KEY)};var m=localStorage.getItem(k);if(m!=="light"&&m!=="dark"){m=window.matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"}document.documentElement.setAttribute("data-mode",m)}catch(e){document.documentElement.setAttribute("data-mode","light")}})();`;

export function useTheme() {
  const value = useContext(ThemeCtx);
  if (!value) throw new Error("useTheme must be used inside ThemeProvider");
  return value;
}

export function useThemeOptional() {
  return useContext(ThemeCtx);
}

export default function ThemeProvider({ children }) {
  const [mode, setModeState] = useState("light");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const initial = readStoredMode();
    applyMode(initial);
    setModeState(initial);
    setReady(true);
  }, []);

  const setMode = useCallback((next) => {
    const value = next === "dark" ? "dark" : "light";
    applyMode(value);
    setModeState(value);
  }, []);

  const toggle = useCallback(() => {
    setMode(mode === "dark" ? "light" : "dark");
  }, [mode, setMode]);

  return (
    <ThemeCtx.Provider value={{ mode, setMode, toggle, ready }}>{children}</ThemeCtx.Provider>
  );
}
