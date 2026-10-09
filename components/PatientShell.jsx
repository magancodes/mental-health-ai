"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import DarkModeToggle from "./DarkModeToggle";

const PatientChromeCtx = createContext(null);

/** PatientBar claims the theme control so the floating toggle stays hidden. */
export function usePatientChrome() {
  return useContext(PatientChromeCtx);
}

/** Phone-framed patient portal — narrow column on desktop, full bleed on small screens. */
export default function PatientShell({ children, className = "" }) {
  const [barOwnsToggle, setBarOwnsToggle] = useState(false);
  const claim = useCallback((owned) => setBarOwnsToggle(Boolean(owned)), []);
  const chrome = useMemo(() => ({ claim }), [claim]);

  return (
    <PatientChromeCtx.Provider value={chrome}>
      <div
        data-theme="patient"
        className="min-h-[100dvh] bg-[color:var(--color-raised)] text-fg flex justify-center"
      >
        <div
          className={`w-full max-w-[430px] min-h-[100dvh] flex flex-col relative bg-ink shadow-[0_0_0_1px_var(--color-border)] sm:shadow-lg ${className}`}
          style={{
            paddingTop: "env(safe-area-inset-top)",
            paddingBottom: "env(safe-area-inset-bottom)",
          }}
        >
          {!barOwnsToggle ? (
            <div className="absolute top-3 right-3 z-30">
              <DarkModeToggle variant="patient" />
            </div>
          ) : null}
          {children}
        </div>
      </div>
    </PatientChromeCtx.Provider>
  );
}

/** Call from PatientBar so the shell does not render a second toggle. */
export function PatientThemeClaim() {
  const chrome = usePatientChrome();
  useEffect(() => {
    if (!chrome?.claim) return undefined;
    chrome.claim(true);
    return () => chrome.claim(false);
  }, [chrome]);
  return null;
}
