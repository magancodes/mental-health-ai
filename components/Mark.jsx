export default function Mark({ size = 26, color, className = "" }) {
  const fill = color || "var(--color-action)";
  const dots = [
    [3, 13], [3, 18],
    [8, 8], [8, 13], [8, 18],
    [13, 3], [13, 8], [13, 13], [13, 18],
    [18, 8], [18, 13], [18, 18],
    [23, 13], [23, 18],
  ];
  return (
    <svg width={size} height={size} viewBox="0 0 26 26" className={`shrink-0 ${className}`} aria-hidden="true">
      <g fill={fill}>
        {dots.map(([cx, cy]) => (
          <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={1.5} />
        ))}
      </g>
    </svg>
  );
}
