import { Children, isValidElement } from 'react';

// The words a piece of Help content says, for searching: the text of a JSX tree, recursively.
export function textOf(node) {
  if (node === null || node === undefined || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(textOf).join(' ');
  if (isValidElement(node)) return Children.toArray(node.props.children).map(textOf).join(' ');
  return '';
}

const tidy = (text) => text.replace(/\s+/g, ' ').trim();
// Curly quotes and apostrophes are matched by the plain ones you type.
const fold = (text) => text.toLowerCase().replace(/[‘’]/g, "'").replace(/[“”]/g, '"');

export function tokens(query) {
  return fold(query)
    .split(/\s+/)
    .map((word) => word.replace(/^["']+|["'.,;:!?]+$/g, ''))
    .filter((word) => word.length > 1 || /\d/.test(word));
}

// entries: [{ id, kind, title, text, own }]. Every word must appear; titles, then the reader's
// own role, rank first.
export function searchEntries(entries, query, limit = 8) {
  const words = tokens(query);
  if (words.length === 0) return [];
  const scored = [];
  for (const entry of entries) {
    const title = fold(entry.title);
    const body = fold(entry.text);
    if (!words.every((word) => title.includes(word) || body.includes(word))) continue;
    const titleHits = words.filter((word) => title.includes(word)).length;
    scored.push({ entry, score: titleHits * 10 + (entry.own ? 5 : 0) + (entry.kind === 'Topic' ? 2 : 0) });
  }
  scored.sort((a, b) => b.score - a.score || a.entry.title.localeCompare(b.entry.title));
  return scored.slice(0, limit).map(({ entry }) => ({ ...entry, snippet: snippet(entry.text, words) }));
}

// About `size` characters of the text around the first matched word.
export function snippet(text, words, size = 150) {
  const plain = tidy(text);
  const folded = fold(plain);
  const at = Math.min(...words.map((word) => folded.indexOf(word)).filter((index) => index >= 0));
  if (!Number.isFinite(at)) return plain.slice(0, size) + (plain.length > size ? '…' : '');
  const start = Math.max(0, at - Math.floor(size / 3));
  const end = Math.min(plain.length, start + size);
  return `${start > 0 ? '…' : ''}${plain.slice(start, end).trim()}${end < plain.length ? '…' : ''}`;
}

// The text split into plain and matching parts, so the matches can be marked without HTML.
export function highlightParts(text, query) {
  const words = tokens(query).map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/'/g, "['’]"));
  if (words.length === 0) return [{ text, match: false }];
  // With one capturing group, split puts every match at an odd index.
  return text
    .split(new RegExp(`(${words.join('|')})`, 'i'))
    .map((part, index) => ({ text: part, match: index % 2 === 1 }))
    .filter((part) => part.text !== '');
}

export { tidy };
