import Link from "next/link";
import Mark from "./Mark";

export default function PatientBar({ left = "Journal", leftHref = "/patient/journal", muted = true, right = true }) {
  return (
    <header className="flex items-center justify-between px-5 pt-3 pb-3 shrink-0">
      <Link
        href={leftHref}
        className={`font-mono text-[10.5px] tracking-[0.1em] uppercase ${muted ? "text-dim" : "text-fg"}`}
      >
        {left}
      </Link>
      <Mark size={24} />
      {right ? (
        <button aria-label="Menu" className="flex flex-col gap-[3px] p-2 -mr-2">
          <span className="block w-[17px] h-[1.6px] bg-fg rounded" />
          <span className="block w-[17px] h-[1.6px] bg-fg rounded" />
        </button>
      ) : (
        <span className="w-8" />
      )}
    </header>
  );
}
