import { useState } from 'react';
import { Link } from 'react-router';

import { isFor, isReachable } from '../data/categories.js';
import { GUIDE, GUIDES } from '../data/troubleshooting.jsx';
import { TOPIC } from '../data/topics.jsx';
import { helpLink, rolesLabel } from '../utils/content.js';
import { Breadcrumb } from './Breadcrumb.jsx';
import { HelpIcon } from './HelpIcon.jsx';

// Every "What's wrong?" guide: the reader's own first, then other roles'.
export function TroubleshootingList({ role, headingRef }) {
  const own = GUIDES.filter((guide) => isFor(guide, role));
  const other = GUIDES.filter((guide) => !isFor(guide, role) && isReachable(guide, role));
  return (
    <section className="hc-trouble" aria-labelledby="hc-view-title">
      <Breadcrumb current="Troubleshooting" />
      <header className="hc-view-head">
        <h1 id="hc-view-title" ref={headingRef} tabIndex={-1}>
          Troubleshooting
        </h1>
        <p className="hc-lead">Pick what is wrong and answer a question or two; each path ends in a fix.</p>
      </header>
      <GuideLinks guides={own} />
      <Link className="hc-callout" to={helpLink('faq')}>
        <span className="hc-card-icon">
          <HelpIcon name="question" />
        </span>
        <span>
          <strong>Frequently asked questions</strong>
          <span className="meta">Short answers about attendance, exams, clips and drops.</span>
        </span>
        <HelpIcon name="arrow" size={16} className="hc-callout-arrow" />
      </Link>
      {other.length > 0 && (
        <section className="hc-other" aria-labelledby="hc-trouble-other">
          <h2 id="hc-trouble-other">For other roles</h2>
          <p className="hc-group-label">{rolesLabel(other[0].roles)}</p>
          <GuideLinks guides={other} />
        </section>
      )}
    </section>
  );
}

function GuideLinks({ guides }) {
  return (
    <ul className="hc-link-list hc-guides">
      {guides.map((guide) => (
        <li key={guide.id}>
          <Link to={helpLink(guide.id)}>
            <HelpIcon name="troubleshooting" size={16} />
            <span>{guide.title}</span>
            <HelpIcon name="arrow" size={14} />
          </Link>
        </li>
      ))}
    </ul>
  );
}

// One guide: a question at a time; the answers so far stay visible and can be changed.
export function GuideView({ id, role, headingRef }) {
  const guide = GUIDE[id];
  const [path, setPath] = useState([guide.start]);
  const [choices, setChoices] = useState([]);
  const node = guide.nodes[path.at(-1)];
  const own = isFor(guide, role);

  const answer = (option) => {
    setChoices([...choices, option.label]);
    setPath([...path, option.next]);
  };
  const backTo = (index) => {
    setChoices(choices.slice(0, index));
    setPath(path.slice(0, index + 1));
  };

  return (
    <section className="hc-guide" aria-labelledby="hc-view-title">
      <Breadcrumb trail={[{ label: 'Troubleshooting', to: 'troubleshooting' }]} current={guide.title} />
      <header className="hc-view-head">
        <p className="hc-eyebrow">What&apos;s wrong?</p>
        <h1 id="hc-view-title" ref={headingRef} tabIndex={-1}>
          {guide.title}
        </h1>
        {!own && <span className="hc-role-tag">{rolesLabel(guide.roles)}</span>}
      </header>

      {choices.length > 0 && (
        <ol className="hc-answers" aria-label="Your answers so far">
          {choices.map((label, index) => (
            <li key={`${path[index]}-${label}`}>
              <span className="meta">{guide.nodes[path[index]].question}</span>
              <span className="hc-answer">
                {label}
                <button type="button" className="text-button" onClick={() => backTo(index)}>
                  Change
                </button>
              </span>
            </li>
          ))}
        </ol>
      )}

      <div className="hc-card hc-guide-step" aria-live="polite">
        {node.solution ? (
          <div className="hc-solution">
            <p className="hc-solution-title">
              <HelpIcon name="check" />
              What to do
            </p>
            <div className="hc-prose">{node.solution}</div>
            {node.topic && TOPIC[node.topic] && (
              <p className="hc-read-more">
                <Link to={helpLink(node.topic)}>Read more: {TOPIC[node.topic].title}</Link>
              </p>
            )}
            <div className="hc-row">
              {path.length > 1 && (
                <button type="button" onClick={() => backTo(0)}>
                  Start over
                </button>
              )}
              <Link className="button" to={helpLink('troubleshooting')}>
                Something else is wrong
              </Link>
            </div>
          </div>
        ) : (
          <fieldset className="hc-guide-question">
            <legend>{node.question}</legend>
            <div className="hc-options">
              {node.options.map((option) => (
                <button key={option.label} type="button" className="hc-option" onClick={() => answer(option)}>
                  <span>{option.label}</span>
                  <HelpIcon name="arrow" size={16} />
                </button>
              ))}
            </div>
          </fieldset>
        )}
      </div>
    </section>
  );
}
