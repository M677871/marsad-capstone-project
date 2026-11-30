import { useId, useMemo, useState } from 'react';
import { useNavigate } from 'react-router';

import { helpLink, rolesLabel } from '../utils/content.js';
import { searchEntries } from '../utils/search.js';
import { Highlight } from './Highlight.jsx';
import { HelpIcon } from './HelpIcon.jsx';

// Instant search over every topic, tutorial step, question, guide and practice, with the
// matching words marked. A combobox: arrows move through the results, Enter opens one, Escape
// clears. "/" or Ctrl+K focuses it (HelpCenter listens for those).
export function HelpSearch({ index, inputRef, large = false }) {
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const id = useId();
  const listId = `${id}-results`;
  const results = useMemo(() => searchEntries(index, query), [index, query]);
  const showing = open && query.trim().length > 0;

  const go = (result) => {
    setQuery('');
    setOpen(false);
    navigate(helpLink(result.id));
  };

  const onKeyDown = (event) => {
    if (event.key === 'ArrowDown' && results.length) {
      event.preventDefault();
      setOpen(true);
      setActive((current) => (current + 1) % results.length);
    } else if (event.key === 'ArrowUp' && results.length) {
      event.preventDefault();
      setActive((current) => (current - 1 + results.length) % results.length);
    } else if (event.key === 'Enter' && showing && results[active]) {
      event.preventDefault();
      go(results[active]);
    } else if (event.key === 'Escape') {
      if (query) {
        event.preventDefault();
        event.stopPropagation();
        setQuery('');
      }
      setOpen(false);
    }
  };

  return (
    <div className={`hc-search${large ? ' large' : ''}`} role="search">
      <label htmlFor={`${id}-input`} className="visually-hidden">
        Search Help
      </label>
      <HelpIcon name="search" size={large ? 20 : 18} className="hc-search-icon" />
      <input
        id={`${id}-input`}
        ref={inputRef}
        type="search"
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        aria-autocomplete="list"
        aria-expanded={showing}
        aria-controls={listId}
        aria-describedby={`${id}-hint`}
        aria-activedescendant={showing && results[active] ? `${listId}-${active}` : undefined}
        placeholder={large ? 'Search Help, for example “finalize” or “clip”' : 'Search Help'}
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setActive(0);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      <span className="hc-search-keys" id={`${id}-hint`}>
        <span className="visually-hidden">Press slash or Control K to search.</span>
        <kbd aria-hidden="true">/</kbd>
        <kbd aria-hidden="true">Ctrl K</kbd>
      </span>
      <p className="visually-hidden" aria-live="polite">
        {showing ? `${results.length} ${results.length === 1 ? 'result' : 'results'}` : ''}
      </p>
      {showing && (
        <div className="hc-results">
          {results.length > 0 ? (
            <ul id={listId} role="listbox" aria-label="Search results">
              {results.map((result, position) => (
                <li
                  key={result.key}
                  id={`${listId}-${position}`}
                  role="option"
                  aria-selected={position === active}
                  className={position === active ? 'active' : ''}
                  onMouseDown={(event) => event.preventDefault()}
                  onMouseEnter={() => setActive(position)}
                  onClick={() => go(result)}
                >
                  <span className="hc-result-meta">
                    <span className="hc-result-kind">{result.kind}</span>
                    {!result.own && <span className="hc-result-role">{rolesLabel(result.roles)}</span>}
                  </span>
                  <span className="hc-result-title">
                    <Highlight text={result.title} query={query} />
                  </span>
                  <span className="hc-result-snippet">
                    <Highlight text={result.snippet} query={query} />
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="hc-results-empty">
              Nothing matches “{query.trim()}”. Try another word, or browse the categories.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
