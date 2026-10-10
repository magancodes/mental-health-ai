import Link from "next/link";
import { Fraunces } from "next/font/google";
import Mark from "@/components/Mark";
import PatientShell from "@/components/PatientShell";

const display = Fraunces({
  subsets: ["latin"],
  weight: ["500", "600"],
  display: "swap",
  variable: "--font-role-display",
});

function RoleAccent({ variant }) {
  if (variant === "patient") {
    return (
      <svg
        width="88"
        height="88"
        viewBox="0 0 88 88"
        className="absolute -right-2 -bottom-3 opacity-90"
        aria-hidden="true"
      >
        <circle cx="52" cy="52" r="30" fill="var(--color-action)" opacity="0.18" />
        <circle cx="64" cy="38" r="12" fill="var(--color-action)" opacity="0.35" />
      </svg>
    );
  }
  return (
    <svg
      width="80"
      height="80"
      viewBox="0 0 80 80"
      className="absolute -right-1 -bottom-2 opacity-90"
      aria-hidden="true"
    >
      <rect x="22" y="22" width="42" height="42" rx="10" fill="var(--color-brand)" opacity="0.55" />
      <rect x="34" y="34" width="18" height="18" rx="4" fill="var(--color-action)" opacity="0.45" />
    </svg>
  );
}

function RoleRow({ href, label, title, primary }) {
  return (
    <Link
      href={href}
      className={`role-row group relative overflow-hidden flex items-center gap-3 rounded-2xl px-5 py-5 min-h-[108px] transition-colors ${
        primary
          ? "bg-brand hover:brightness-[0.97]"
          : "bg-action hover:bg-[color:var(--color-action-hover)]"
      }`}
      style={{
        color: primary ? "var(--color-on-brand)" : "var(--color-action-text)",
      }}
    >
      <RoleAccent variant={primary ? "patient" : "clinician"} />
      <div className="min-w-0 flex-1 relative z-[1]">
        <p className="text-[11px] font-semibold uppercase tracking-[0.08em] leading-none mb-2 opacity-70">
          {label}
        </p>
        <p
          className="text-[22px] font-medium leading-[1.2] tracking-[-0.02em] max-w-[11ch]"
          style={{ fontFamily: "var(--font-role-display), Georgia, serif" }}
        >
          {title}
        </p>
      </div>
      <span
        className="relative z-[1] shrink-0 text-[22px] leading-none opacity-75 transition-transform duration-200 group-hover:translate-x-0.5"
        aria-hidden
      >
        →
      </span>
    </Link>
  );
}

export default function RoleSelect() {
  return (
    <PatientShell>
      <div
        className={`${display.variable} patient-atmosphere flex-1 flex flex-col min-h-[100dvh]`}
      >
        <div className="flex-1 flex flex-col justify-between px-5 pt-10 pb-8">
          <header className="role-enter role-enter-1 pr-12">
            <Mark size={36} />
            <p className="mt-4 text-[12px] font-semibold uppercase tracking-[0.14em] text-dim">
              Karma AI
            </p>
            <h1
              className="mt-4 text-[34px] font-medium leading-[1.12] tracking-[-0.03em] text-fg"
              style={{ fontFamily: "var(--font-role-display), Georgia, serif" }}
            >
              Who is
              <br />
              signing in?
            </h1>
            <p className="type-support text-dim leading-relaxed mt-4 max-w-[28ch]">
              Good Karma Mental Health, Kolkata. Your answers stay with your
              doctor.
            </p>
          </header>

          <div className="role-enter role-enter-2 mt-8 mb-6">
            <p className="text-[12px] font-medium text-faint mb-3 tracking-[0.02em]">
              Choose how you&apos;re joining this intake
            </p>
            <div className="flex flex-col gap-3">
              <RoleRow
                href="/patient/login"
                label="Patient"
                title="I am here for myself"
                primary
              />
              <RoleRow href="/doctor/login" label="Clinician" title="I am a doctor" />
            </div>
          </div>

          <p className="role-enter role-enter-3 type-meta text-center leading-relaxed text-faint">
            Karma AI prepares evidence for your doctor.
            <br />
            It does not diagnose or prescribe.
          </p>
          <p className="text-[11px] text-center mt-3">
            <Link href="/evaluation" className="text-lime underline-offset-2 hover:underline">
              Project evaluation →
            </Link>
          </p>
        </div>
      </div>
    </PatientShell>
  );
}
