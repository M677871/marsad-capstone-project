// SVG path helpers for the report charts: marks with only their data end rounded.

/** A column with only its data end rounded, square at the baseline. */
export function columnPath(x, y, width, height, radius = 4) {
  if (height <= 0) return '';
  const r = Math.min(radius, width / 2, height);
  return `M${x} ${y + height}V${y + r}Q${x} ${y} ${x + r} ${y}H${x + width - r}Q${x + width} ${y} ${x + width} ${y + r}V${y + height}Z`;
}

/** A horizontal bar growing from the left, its right end rounded. */
export function barPath(x, y, width, height, radius = 4) {
  if (width <= 0) return '';
  const r = Math.min(radius, height / 2, width);
  return `M${x} ${y}H${x + width - r}Q${x + width} ${y} ${x + width} ${y + r}V${y + height - r}Q${x + width} ${y + height} ${x + width - r} ${y + height}H${x}Z`;
}
