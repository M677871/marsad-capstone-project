import { useId } from 'react';

import { HelpIcon } from './HelpIcon.jsx';

const KIND_WORD = { start: 'Start', key: 'The step that counts', end: 'Outcome', stop: 'Nothing changes' };

// A workflow diagram drawn with CSS: an ordered list, so it reads in order without the picture.
// A decision's branches sit side by side (stacked on a narrow screen) under it.
export function FlowDiagram({ diagram }) {
  const titleId = useId();
  return (
    <section className="hc-card hc-diagram" aria-labelledby={titleId}>
      <div className="hc-card-head">
        <span className="hc-card-icon">
          <HelpIcon name="flow" />
        </span>
        <h2 id={titleId}>{diagram.title}</h2>
      </div>
      <Flow steps={diagram.steps} />
    </section>
  );
}

function Flow({ steps }) {
  return (
    <ol className="hc-flow">
      {steps.map((step) => (
        <li key={step.label} className={`hc-flow-item ${step.kind ?? 'step'}`}>
          <Node step={step} />
          {step.branches && (
            <div className="hc-branches">
              {step.branches.map((branch) => (
                <div key={branch.label} className="hc-branch">
                  <p className="hc-branch-label">
                    <span className="visually-hidden">If </span>
                    {branch.label}
                  </p>
                  <Flow steps={branch.steps} />
                </div>
              ))}
            </div>
          )}
        </li>
      ))}
    </ol>
  );
}

function Node({ step }) {
  return (
    <div className="hc-node">
      {KIND_WORD[step.kind] && <span className="visually-hidden">{KIND_WORD[step.kind]}: </span>}
      <span className="hc-node-label">{step.label}</span>
      {step.note && <span className="hc-node-note">{step.note}</span>}
    </div>
  );
}
