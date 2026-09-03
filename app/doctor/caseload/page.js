import Link from "next/link";
import Mark from "@/components/Mark";
import Tag from "@/components/Tag";
import { patients, clinician } from "@/lib/data";

const filters = [
  { label: "Safety flagged", n: 2, color: "bg-alarm" },
  { label: "Rule out pending", n: 3, color: "bg-caution" },
  { label: "Bipolar pathway open", n: 4, color: "bg-purples" },
  { label: "Intake incomplete", n: 2, color: "bg-faint" },
];

export default function Caseload() {
  return (
    <div className="min-h-[100dvh] flex flex-col">
      <header className="h-14 border-b border-line flex items-center justify-between px-4 lg:px-5 shrink-0">
        <div className="flex items-center gap-3">
          <Mark size={20} />
          <span className="font-mono text-[11px] tracking-[0.14em] uppercase font-bold">Karma AI</span>
        </div>
        <div className="flex items-center gap-2.5">
          <span className="text-xs text-dim hidden sm:inline">{clinician.name}</span>
          <span className="w-7 h-7 rounded-full bg-greendeep text-green grid place-items-center font-mono text-[11px] font-bold">
            {clinician.initials}
          </span>
        </div>
      </header>

      <div className="flex-1 flex min-h-0">
        <aside className="hidden lg:block w-[250px] border-r border-line p-4 shrink-0">
          <div className="flex items-center gap-2.5 px-2.5 py-2 rounded-lg bg-panel2 text-[13.5px] font-medium mb-1">
            <span className="w-1.5 h-1.5 rounded-full bg-lime" /> Today
          </div>
          {["All patients", "Waiting for me", "Signed off"].map((l) => (
            <div key={l} className="flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[13.5px] text-dim">
              <span className="w-1.5 h-1.5 rounded-full bg-faint" /> {l}
            </div>
          ))}
          <p className="eyebrow px-2 mt-5 mb-2 text-[9.5px] tracking-[0.16em] text-faint">Filters</p>
          {filters.map((f) => (
            <div key={f.label} className="flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[13.5px] text-dim">
              <span className={`w-1.5 h-1.5 rounded-full ${f.color}`} />
              {f.label}
              <span className="ml-auto font-mono text-[11px] text-faint">{f.n}</span>
            </div>
          ))}
        </aside>

        <main className="flex-1 min-w-0 p-4 lg:p-6 overflow-y-auto">
          <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
            <div>
              <h1 className="font-serif text-[32px] lg:text-[38px] leading-none">Thursday, 3 September</h1>
              <p className="text-[13px] text-dim mt-1.5">
                11 completed intakes waiting for review. Two of them cannot wait.
              </p>
            </div>
            <div className="flex gap-2">
              <Tag tone="grey">Sorted by safety</Tag>
              <Tag tone="grey" className="hidden sm:inline-flex">Then by appointment time</Tag>
            </div>
          </div>

          <div className="panelc border-alarm/45 bg-gradient-to-b from-alarm/10 to-alarm/[0.02] flex flex-wrap items-center gap-4 mb-5">
            <span className="w-8 h-8 rounded-full bg-alarm grid place-items-center shrink-0">
              <svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true">
                <path d="M10 4v8M10 15.4v.6" stroke="#1A0F0D" strokeWidth="2.6" strokeLinecap="round" />
              </svg>
            </span>
            <div className="flex-1 min-w-[220px]">
              <p className="text-sm font-semibold">Two records opened a safety gate during intake</p>
              <p className="text-[12px] text-dim mt-0.5 leading-relaxed">
                Meera Sen reported active suicidal thinking with a plan. Priya Nath answered yes at the violence gate and
                the assessment is incomplete.
              </p>
            </div>
            <Link href="/doctor/patient/meera-sen">
              <button className="pill pill-danger pill-sm h-10">Open both</button>
            </Link>
          </div>

          <div className="hidden lg:block">
            <table className="w-full border-collapse text-[12.5px]">
              <thead>
                <tr>
                  {["Patient", "Safety", "Karma's leading direction", "Scales", "Intake", ""].map((h, i) => (
                    <th
                      key={h + i}
                      className="text-left font-mono text-[9.5px] tracking-[0.12em] uppercase text-faint font-medium px-2.5 pb-2.5"
                    >
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {patients.map((p) => (
                  <tr
                    key={p.id}
                    className={`border-t border-line align-top ${p.safety === "red" ? "bg-alarm/[0.05]" : ""} ${
                      p.signedOff ? "opacity-55" : ""
                    }`}
                  >
                    <td className="px-2.5 py-3 w-[190px]">
                      <b className="text-[13.5px] font-semibold">{p.name}</b>
                      <br />
                      <span className="font-mono text-[10px] text-faint">
                        {p.age} {p.sex} / {p.appointment}
                      </span>
                    </td>
                    <td className="px-2.5 py-3 w-[110px]">
                      <Tag tone={p.safety === "red" ? "red" : "grey"}>{p.safetyLabel}</Tag>
                    </td>
                    <td className="px-2.5 py-3 leading-relaxed">{p.direction}</td>
                    <td className="px-2.5 py-3 w-[145px]">
                      <div className="flex flex-wrap gap-1">
                        {p.scales.map((s) => (
                          <Tag key={s.label} tone={s.tone}>
                            {s.label}
                          </Tag>
                        ))}
                      </div>
                    </td>
                    <td className="px-2.5 py-3 w-[110px]">
                      <Tag tone={p.intake.tone}>{p.intake.label}</Tag>
                    </td>
                    <td className="px-2.5 py-3 w-[90px]">
                      {p.signedOff ? (
                        <span className="text-[11px] text-faint">Locked</span>
                      ) : (
                        <Link href={`/doctor/patient/${p.id}`} className="text-lime text-[12.5px] hover:underline">
                          Review
                        </Link>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="lg:hidden flex flex-col gap-2.5">
            {patients.map((p) => (
              <Link key={p.id} href={p.signedOff ? "/doctor/caseload" : `/doctor/patient/${p.id}`}>
                <div
                  className={`panelc ${p.safety === "red" ? "border-alarm/40 bg-alarm/[0.05]" : ""} ${
                    p.signedOff ? "opacity-55" : ""
                  }`}
                >
                  <div className="flex items-start justify-between gap-3 mb-2">
                    <div>
                      <p className="text-[15px] font-semibold">{p.name}</p>
                      <p className="font-mono text-[10px] text-faint mt-0.5">
                        {p.age} {p.sex} / {p.appointment}
                      </p>
                    </div>
                    <Tag tone={p.safety === "red" ? "red" : "grey"}>{p.safetyLabel}</Tag>
                  </div>
                  <p className="text-[12.5px] text-dim leading-relaxed mb-3">{p.direction}</p>
                  <div className="flex flex-wrap gap-1.5">
                    {p.scales.map((s) => (
                      <Tag key={s.label} tone={s.tone}>
                        {s.label}
                      </Tag>
                    ))}
                    <Tag tone={p.intake.tone}>{p.intake.label}</Tag>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        </main>
      </div>
    </div>
  );
}
