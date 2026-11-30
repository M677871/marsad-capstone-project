// Where a student stands against a course's absence thresholds: the same three bands, labels and
// colours wherever the overview shows them (the absence standing bar, the absences chart and its
// table). The bands match the server's counts: at or above drop, else at or above warning.
export const STANDING = [
  { key: 'ok', label: 'Below warning', className: 'seg-good', tone: 'neutral' },
  { key: 'warning', label: 'At warning', className: 'seg-warning', tone: 'warning' },
  { key: 'drop', label: 'At or above drop', className: 'seg-critical', tone: 'danger' },
];

const BY_KEY = Object.fromEntries(STANDING.map((band) => [band.key, band]));

// null until the thresholds are known: nothing is coloured on a guess.
export function standingOf(absences, thresholds) {
  if (!thresholds) return null;
  if (absences >= thresholds.drop) return BY_KEY.drop;
  if (absences >= thresholds.warning) return BY_KEY.warning;
  return BY_KEY.ok;
}
