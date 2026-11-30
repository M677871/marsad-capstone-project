import { highlightParts } from '../utils/search.js';

// The text with every word of the query marked. The unmarked parts stay plain text (not
// elements), so the spaces around a mark survive in an accessible name.
export function Highlight({ text, query }) {
  return (
    <>
      {highlightParts(text, query).map((part, index) =>
        part.match ? <mark key={index}>{part.text}</mark> : part.text,
      )}
    </>
  );
}
