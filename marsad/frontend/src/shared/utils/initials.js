// The avatar's letters: the first letters of the first and last words of a name.
export function initials(name) {
  const parts = (name ?? '').trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return '-';
  return (parts[0][0] + (parts.at(-1)?.[0] ?? '')).toUpperCase();
}
