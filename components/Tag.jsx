const tones = {
  green: "bg-green/[0.14] text-green",
  lime: "bg-lime/40 text-clay",
  red: "bg-alarm/[0.12] text-alarm",
  amber: "bg-caution/[0.18] text-[#9A6E2A]",
  grey: "bg-panel3 text-dim",
  purple: "bg-purple/[0.14] text-purple",
};

export default function Tag({ tone = "grey", children, className = "" }) {
  return <span className={`tag ${tones[tone] || tones.grey} ${className}`}>{children}</span>;
}

export function QRef({ children }) {
  return <span className="qref">{children}</span>;
}

export function RefRow({ refs = [] }) {
  if (!refs.length) return null;
  return (
    <div className="flex flex-wrap gap-1 mt-2">
      {refs.map((r) => (
        <QRef key={r}>{r}</QRef>
      ))}
    </div>
  );
}
