import { Link } from 'react-router';

import { isFor, isReachable } from '../data/categories.js';
import { DIAGRAMS } from '../data/diagrams.js';
import { FAQ } from '../data/faq.jsx';
import { PRACTICE } from '../data/practice.js';
import { TOPIC, TOPICS } from '../data/topics.jsx';
import { TUTORIALS } from '../data/tutorials.jsx';
import { categoryTitle, helpLink, rolesLabel } from '../utils/content.js';
import { Breadcrumb } from './Breadcrumb.jsx';
import { Disclosure } from './Disclosure.jsx';
import { FlowDiagram } from './FlowDiagram.jsx';
import { HelpIcon } from './HelpIcon.jsx';
import { Tutorial } from './Tutorial.jsx';

// One topic: what it is in a line, then the tutorial, the diagram and practice where there are
// any, and the full text under "Full details" (open by default when there is nothing else).
export function TopicView({ id, role, headingRef }) {
  const topic = TOPIC[id];
  const tutorial = topic.tutorial ? TUTORIALS[topic.tutorial] : null;
  const diagram = topic.diagram ? DIAGRAMS[topic.diagram] : null;
  const practice = PRACTICE.find((item) => item.topic === id);
  const questions = FAQ.filter((item) => item.topic === id && isReachable(item, role));
  const own = isFor(topic, role);
  const more = TOPICS.filter(
    (other) =>
      other.category === topic.category && other.id !== id && isReachable(other, role) && isFor(other, role) === own,
  );

  return (
    <article className="hc-topic" aria-labelledby="hc-view-title">
      <Breadcrumb trail={[categoryTitle(topic.category)]} current={topic.title} />
      <header className="hc-view-head">
        <h1 id="hc-view-title" ref={headingRef} tabIndex={-1}>
          {topic.title}
        </h1>
        {!own && <span className="hc-role-tag">{rolesLabel(topic.roles)}</span>}
        <p className="hc-lead">{topic.summary}</p>
      </header>

      {tutorial && <Tutorial key={id} tutorial={tutorial} />}
      {diagram && <FlowDiagram diagram={diagram} />}
      {practice && (
        <Link className="hc-callout" to={helpLink(practice.id)}>
          <span className="hc-card-icon">
            <HelpIcon name="practice" />
          </span>
          <span>
            <strong>{practice.title}</strong>
            <span className="meta">{practice.summary} No real data is changed.</span>
          </span>
          <HelpIcon name="arrow" size={16} className="hc-callout-arrow" />
        </Link>
      )}

      <Disclosure
        key={`details-${id}`}
        level={2}
        title="Full details"
        defaultOpen={!tutorial && !diagram}
        className="hc-details"
      >
        <div className="hc-prose">{topic.body}</div>
      </Disclosure>

      {questions.length > 0 && (
        <section className="hc-related" aria-labelledby="hc-related-title">
          <h2 id="hc-related-title">Questions about this</h2>
          {questions.map((item) => (
            <Disclosure key={item.id} title={item.question} className="hc-faq-item">
              <div className="hc-prose">{item.answer}</div>
            </Disclosure>
          ))}
        </section>
      )}

      {more.length > 0 && (
        <nav className="hc-more" aria-label={`More in ${categoryTitle(topic.category)}`}>
          <h2>More in {categoryTitle(topic.category)}</h2>
          <ul className="hc-link-list">
            {more.map((other) => (
              <li key={other.id}>
                <Link to={helpLink(other.id)}>
                  <span>{other.title}</span>
                  <HelpIcon name="arrow" size={14} />
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      )}
    </article>
  );
}
