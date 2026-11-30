import { useId, useState } from 'react';

import { HelpIcon } from './HelpIcon.jsx';

// One accordion item: a heading whose button shows or hides the panel under it (the ARIA
// disclosure pattern). Controlled when `open` is given, otherwise it keeps its own state.
export function Disclosure({
  title,
  level = 3,
  defaultOpen = false,
  open: controlled,
  onToggle,
  id,
  className = '',
  children,
}) {
  const [own, setOwn] = useState(defaultOpen);
  const open = controlled ?? own;
  const panelId = useId();
  const Heading = `h${level}`;
  return (
    <div className={`hc-disclosure${open ? ' open' : ''} ${className}`.trim()} id={id}>
      <Heading className="hc-disclosure-heading">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => {
            setOwn(!open);
            onToggle?.(!open);
          }}
        >
          <span>{title}</span>
          <HelpIcon name="chevron" size={16} className="hc-disclosure-chevron" />
        </button>
      </Heading>
      <div id={panelId} className="hc-disclosure-panel" hidden={!open}>
        {children}
      </div>
    </div>
  );
}
