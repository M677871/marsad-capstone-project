import { createElement } from 'react';
import { describe, expect, it } from 'vitest';

import { buildIndex, resolveView } from './content.js';
import { highlightParts, searchEntries, snippet, textOf, tokens } from './search.js';

describe('Help search helpers', () => {
  it('reads the words out of a JSX tree', () => {
    const tree = createElement('p', null, 'Click ', createElement('strong', null, 'Finalize attendance'), '.');
    expect(textOf(tree).replace(/\s+/g, ' ')).toBe('Click Finalize attendance .');
  });

  it('matches every word, ranks titles first, and treats curly and straight apostrophes alike', () => {
    const entries = [
      { key: 'a', id: 'a', kind: 'Topic', own: true, title: 'Reports', text: 'how to finalize a session' },
      { key: 'b', id: 'b', kind: 'Topic', own: true, title: 'Finalize attendance', text: 'the session that counts' },
      { key: 'c', id: 'c', kind: 'Topic', own: true, title: 'Signing in', text: 'the SIS’s pass expires' },
    ];
    expect(searchEntries(entries, 'finalize session').map((entry) => entry.id)).toEqual(['b', 'a']);
    expect(searchEntries(entries, "SIS's pass").map((entry) => entry.id)).toEqual(['c']);
    expect(searchEntries(entries, '   ')).toEqual([]);
    expect(tokens('“clip” a')).toEqual(['clip']);
  });

  it('cuts a snippet around the first match and marks every matching word', () => {
    const text = `${'x '.repeat(100)}the clip is kept ${'y '.repeat(100)}`;
    expect(snippet(text, ['clip'])).toMatch(/^….*the clip is kept.*…$/);
    expect(highlightParts('Watch clip, then Clip again', 'clip')).toEqual([
      { text: 'Watch ', match: false },
      { text: 'clip', match: true },
      { text: ', then ', match: false },
      { text: 'Clip', match: true },
      { text: ' again', match: false },
    ]);
  });

  it('keeps restricted topics, such as the contact details, out of other roles’ search and links', () => {
    expect(buildIndex('instructor').some((entry) => entry.id === 'contact')).toBe(false);
    expect(buildIndex('director').some((entry) => entry.id === 'contact')).toBe(true);
    expect(resolveView('#contact', 'instructor')).toEqual({ kind: 'home' });
    expect(resolveView('#contact', 'director')).toEqual({ kind: 'topic', id: 'contact' });
    expect(resolveView('#help-troubleshooting', 'student')).toEqual({ kind: 'troubleshooting' });
    expect(resolveView('#%E0%A4%A', 'student')).toEqual({ kind: 'home' });
  });
});
