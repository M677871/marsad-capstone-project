import { useId, useRef } from 'react';

export default function Tabs({ tabs, current, onSelect, children }) {
  const id = useId();
  const refs = useRef({});

  const move = (event, index) => {
    const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
    if (!step && event.key !== 'Home' && event.key !== 'End') return;
    event.preventDefault();
    const nextIndex = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (index + step + tabs.length) % tabs.length;
    const next = tabs[nextIndex];
    onSelect(next.key);
    refs.current[next.key]?.focus();
  };

  return (
    <div className="ws-tabs-wrap">
      <div role="tablist" aria-label="Report views" className="ws-tabs">
        {tabs.map((tab, index) => {
          const selected = tab.key === current;
          return (
            <button
              key={tab.key}
              ref={(node) => {
                refs.current[tab.key] = node;
              }}
              type="button"
              role="tab"
              id={`${id}-${tab.key}`}
              aria-selected={selected}
              aria-controls={`${id}-panel`}
              tabIndex={selected ? 0 : -1}
              className={`ws-tab${selected ? ' active' : ''}`}
              onClick={() => onSelect(tab.key)}
              onKeyDown={(event) => move(event, index)}
            >
              {tab.label}
            </button>
          );
        })}
      </div>
      <div role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-${current}`} className="ws-panel" tabIndex={0}>
        {children}
      </div>
    </div>
  );
}
