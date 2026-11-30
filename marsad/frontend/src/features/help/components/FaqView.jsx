import { useId, useMemo, useState } from 'react';
import { Link } from 'react-router';

import { isFor, isReachable } from '../data/categories.js';
import { FAQ } from '../data/faq.jsx';
import { TOPIC } from '../data/topics.jsx';
import { helpLink, rolesLabel } from '../utils/content.js';
import { searchEntries, textOf } from '../utils/search.js';
import { Breadcrumb } from './Breadcrumb.jsx';
import { Disclosure } from './Disclosure.jsx';
import { Highlight } from './Highlight.jsx';

// Frequently asked questions: an accordion with its own filter. A link to #faq-… opens that one.
export function FaqView({ role, item, headingRef }) {
  const [filter, setFilter] = useState('');
  const [openIds, setOpenIds] = useState(() => new Set(item ? [item] : []));
  const [opened, setOpened] = useState(item);
  const filterId = useId();
  // A new deep link (#faq-…) while already on this page opens that question too.
  if (item !== opened) {
    setOpened(item);
    if (item) setOpenIds((current) => new Set(current).add(item));
  }

  const reachable = useMemo(() => FAQ.filter((entry) => isReachable(entry, role)), [role]);
  const shown = useMemo(() => {
    if (!filter.trim()) return reachable;
    const entries = reachable.map((entry) => ({
      key: entry.id,
      id: entry.id,
      kind: 'Question',
      own: isFor(entry, role),
      title: entry.question,
      text: textOf(entry.answer),
    }));
    const ids = new Set(searchEntries(entries, filter, entries.length).map((entry) => entry.id));
    return reachable.filter((entry) => ids.has(entry.id));
  }, [filter, reachable, role]);
  const own = shown.filter((entry) => isFor(entry, role));
  const other = shown.filter((entry) => !isFor(entry, role));

  const toggle = (id, open) =>
    setOpenIds((current) => {
      const next = new Set(current);
      if (open) next.add(id);
      else next.delete(id);
      return next;
    });

  const list = (entries) =>
    entries.map((entry) => (
      <Disclosure
        key={entry.id}
        id={entry.id}
        title={filter ? <Highlight text={entry.question} query={filter} /> : entry.question}
        open={openIds.has(entry.id)}
        onToggle={(open) => toggle(entry.id, open)}
        className="hc-faq-item"
      >
        <div className="hc-prose">{entry.answer}</div>
        {entry.topic && TOPIC[entry.topic] && (
          <p className="hc-read-more">
            <Link to={helpLink(entry.topic)}>Read more: {TOPIC[entry.topic].title}</Link>
          </p>
        )}
      </Disclosure>
    ));

  return (
    <section className="hc-faq" aria-labelledby="hc-view-title">
      <Breadcrumb trail={[{ label: 'Troubleshooting', to: 'troubleshooting' }]} current="Questions" />
      <header className="hc-view-head">
        <h1 id="hc-view-title" ref={headingRef} tabIndex={-1}>
          Frequently asked questions
        </h1>
        <p className="hc-lead">Short answers, each with a link to the full explanation.</p>
      </header>
      <div className="hc-filter">
        <label htmlFor={filterId}>Filter the questions</label>
        <input
          id={filterId}
          type="search"
          value={filter}
          placeholder="For example “clip” or “drop”"
          onChange={(event) => setFilter(event.target.value)}
        />
        <p className="meta" aria-live="polite">
          {filter.trim() ? `${shown.length} of ${reachable.length} questions` : ''}
        </p>
      </div>
      {shown.length === 0 && <p className="hc-empty">No question matches “{filter.trim()}”.</p>}
      {own.length > 0 && <div className="hc-accordion">{list(own)}</div>}
      {other.length > 0 && (
        <section className="hc-other" aria-labelledby="hc-faq-other">
          <h2 id="hc-faq-other">For other roles</h2>
          {[...new Set(other.map((entry) => rolesLabel(entry.roles)))].map((label) => (
            <div key={label} className="hc-accordion">
              <p className="hc-group-label">{label}</p>
              {list(other.filter((entry) => rolesLabel(entry.roles) === label))}
            </div>
          ))}
        </section>
      )}
    </section>
  );
}
