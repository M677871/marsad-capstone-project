export function ChartTooltip({ tip }) {
  if (!tip) return null;
  return (
    <div
      className={`chart-tip${tip.y < 45 ? ' below' : ''}`}
      role="tooltip"
      style={{ '--tip-x': `${tip.x}%`, top: `${tip.y}%` }}
    >
      <strong>{tip.value}</strong>
      {tip.lines.map((line) => (
        <span key={line}>{line}</span>
      ))}
    </div>
  );
}
