"use client";

import { useEffect, useId, useRef } from "react";
import Button from "./Button";

export default function AlertModal({
  open,
  title,
  children,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  confirmVariant = "danger",
  busy = false,
  error = "",
  onConfirm,
  onCancel,
}) {
  const titleId = useId();
  const panelRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement;
    panelRef.current?.querySelector("button")?.focus();
    function onKey(e) {
      if (e.key === "Escape" && !busy) onCancel?.();
    }
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      if (prev && typeof prev.focus === "function") prev.focus();
    };
  }, [open, busy, onCancel]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-center items-end sm:items-center p-0 sm:p-4">
      <button
        type="button"
        className="absolute inset-0"
        style={{ background: "var(--color-overlay)" }}
        onClick={() => !busy && onCancel?.()}
        aria-label="Close dialog"
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="relative w-full max-w-[420px] rounded-t-xl sm:rounded-xl bg-panel border border-line px-5 pt-5 pb-6 shadow-lg"
      >
        <h2 id={titleId} className="type-section mb-2">
          {title}
        </h2>
        <div className="type-body text-dim mb-5">{children}</div>
        {error ? (
          <p role="alert" className="type-meta text-[color:var(--color-danger)] mb-3">
            {error}
          </p>
        ) : null}
        <div className="flex flex-col gap-2">
          <Button variant={confirmVariant} loading={busy} onClick={onConfirm} className="w-full">
            {confirmLabel}
          </Button>
          <Button variant="secondary" disabled={busy} onClick={onCancel} className="w-full">
            {cancelLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
