/** One tooltip, positioned over the chart in percent of its width so it follows any size. */
export function ChartTooltip({ tip }) {
  if (!tip) return null;
  return (
    <div className="chart-tip" role="tooltip" style={{ left: `${tip.x}%`, top: `${tip.y}%` }}>
      <strong>{tip.value}</strong>
      {tip.lines.map((line) => (
        <span key={line}>{line}</span>
      ))}
    </div>
  );
}
