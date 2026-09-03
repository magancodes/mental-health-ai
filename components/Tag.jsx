const tones = {
  green: "bg-green/[0.14] text-green",
  lime: "bg-lime/[0.15] text-lime",
  red: "bg-alarm/[0.16] text-[#FF8875]",
  amber: "bg-caution/[0.15] text-caution",
  grey: "bg-panel3 text-dim",
  purple: "bg-purple/[0.22] text-purples",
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
