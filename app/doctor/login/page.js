import Link from "next/link";
import Mark from "@/components/Mark";
import { clinician } from "@/lib/data";

export default function LoginPage() {
  return (
    <div className="min-h-[100dvh] flex">
      <div className="flex-1 grid place-items-center px-6 py-12">
        <div className="w-full max-w-[380px]">
          <Mark size={30} />
          <h1 className="font-serif text-[44px] leading-none mt-6 mb-2">Clinician sign in</h1>
          <p className="text-[13px] text-dim mb-7">{clinician.clinic}</p>

          <label className="eyebrow block mb-2">Medical council registration</label>
          <div className="rounded-xl border border-line px-4 py-3.5 mb-3.5 text-sm">{clinician.reg}</div>

          <label className="eyebrow block mb-2">Password</label>
          <div className="rounded-xl border border-line px-4 py-3.5 mb-3.5 text-sm tracking-[0.2em] text-faint">
            ••••••••••
          </div>

          <div className="flex items-center gap-2.5 mb-6">
            <span className="w-[17px] h-[17px] rounded-[5px] bg-lime grid place-items-center shrink-0">
              <svg width="10" height="10" viewBox="0 0 12 12" aria-hidden="true">
                <path d="M2.5 6.3l2.3 2.3L9.5 4" stroke="#0A0A0B" strokeWidth="2.2" fill="none" strokeLinecap="round" />
              </svg>
            </span>
            <span className="text-[13px] text-dim">Trust this device for 12 hours</span>
          </div>

          <Link href="/doctor/caseload" className="block">
            <button className="pill pill-lime w-full h-[52px]">Sign in</button>
          </Link>

          <p className="text-[11px] text-faint leading-relaxed mt-5">
            Every record you open is logged with your registration number. Karma AI never finalises a diagnosis, and no
            output leaves this console without your sign off.
          </p>

          <Link href="/" className="inline-block mt-6 text-[12px] text-dim hover:text-fg">
            Not a clinician? Go back
          </Link>
        </div>
      </div>

      <div
        className="hidden lg:grid w-[440px] place-items-center border-l border-line shrink-0"
        style={{ background: "linear-gradient(160deg,#0E3A31,#0A0A0B)" }}
      >
        <svg viewBox="0 0 300 300" className="w-[300px]" aria-hidden="true">
          <circle cx="150" cy="150" r="120" fill="none" stroke="rgba(46,215,162,.16)" />
          <circle cx="150" cy="150" r="86" fill="none" stroke="rgba(46,215,162,.16)" />
          <path d="M150 30a120 120 0 0 1 0 240z" fill="rgba(46,215,162,.10)" />
          <g fill="#2ED7A2">
            {[
              [110, 150], [110, 172],
              [132, 128], [132, 150], [132, 172],
              [154, 106], [154, 128], [154, 150], [154, 172],
              [176, 128], [176, 150], [176, 172],
              [198, 150], [198, 172],
            ].map(([cx, cy]) => (
              <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r="5" />
            ))}
          </g>
        </svg>
      </div>
    </div>
  );
}
