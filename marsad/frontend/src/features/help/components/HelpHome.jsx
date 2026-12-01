import { Link } from 'react-router';

import { CATEGORIES, ROLE_NAME, isFor } from '../data/categories.js';
import { GETTING_STARTED } from '../data/getting-started.js';
import { PRACTICE } from '../data/practice.js';
import { GUIDES } from '../data/troubleshooting.jsx';
import { TOPIC } from '../data/topics.jsx';
import { categoryTitle, helpLink, rolesLabel, topicsFor } from '../utils/content.js';
import { Disclosure } from './Disclosure.jsx';
import { HelpIcon } from './HelpIcon.jsx';

// The Help Center's front page: search, a short path for a first visit, and the categories with
// the reader's own topics; other roles' topics wait, collapsed, at the end.
export function HelpHome({ role, search, headingRef }) {
  const { own, other } = topicsFor(role);
  const path = GETTING_STARTED[role] ?? [];
  const guides = GUIDES.filter((guide) => isFor(guide, role));
  const practice = PRACTICE.filter((item) => isFor(TOPIC[item.topic], role));
  const tiles = CATEGORIES.map((category) => ({
    ...category,
    topics: own.filter((topic) => topic.category === category.id),
  })).filter((category) => category.id === 'troubleshooting' || category.topics.length > 0);

  return (
    <>
      <header className="hc-hero">
        <h1 ref={headingRef} tabIndex={-1}>
          Help
        </h1>
        <p className="hc-lead">
          {role ? `Help for ${ROLE_NAME[role]}. ` : ''}Search, follow a short tutorial, or try things
          safely in practice mode.
        </p>
        {search}
      </header>

      {path.length > 0 && (
        <section className="hc-section" aria-labelledby="hc-start-title">
          <h2 id="hc-start-title">Getting started</h2>
          <ol className="hc-path">
            {path.map((step, index) => (
              <li key={step.topic}>
                <Link to={helpLink(step.topic)}>
                  <span className="hc-path-number" aria-hidden="true">
                    {index + 1}
                  </span>
                  <span className="hc-path-label">{step.label}</span>
                </Link>
              </li>
            ))}
          </ol>
        </section>
      )}

      <section className="hc-section" aria-labelledby="hc-browse-title">
        <h2 id="hc-browse-title">Browse by category</h2>
        <div className="hc-categories">
          {tiles.map((category) => (
            <article key={category.id} className="hc-category" aria-labelledby={`hc-cat-${category.id}`}>
              <div className="hc-category-head">
                <span className="hc-card-icon">
                  <HelpIcon name={category.icon} />
                </span>
                <h3 id={`hc-cat-${category.id}`}>{category.title}</h3>
              </div>
              <p className="meta">{category.description}</p>
              <ul className="hc-link-list compact">
                {category.id === 'troubleshooting' ? (
                  <>
                    {guides.slice(0, 4).map((guide) => (
                      <TopicLink key={guide.id} id={guide.id} title={guide.title} />
                    ))}
                    <TopicLink id="troubleshooting" title={`All guides (${guides.length})`} />
                    <TopicLink id="faq" title="Frequently asked questions" />
                  </>
                ) : (
                  category.topics.map((topic) => <TopicLink key={topic.id} id={topic.id} title={topic.title} />)
                )}
              </ul>
            </article>
          ))}
        </div>
      </section>

      {practice.length > 0 && (
        <section className="hc-section" aria-labelledby="hc-practice-title">
          <h2 id="hc-practice-title">Practice safely</h2>
          <div className="hc-practice-links">
            {practice.map((item) => (
              <Link key={item.id} className="hc-callout" to={helpLink(item.id)}>
                <span className="hc-card-icon">
                  <HelpIcon name="practice" />
                </span>
                <span>
                  <strong>{item.title}</strong>
                  <span className="meta">{item.summary} No real data is changed.</span>
                </span>
                <HelpIcon name="arrow" size={16} className="hc-callout-arrow" />
              </Link>
            ))}
          </div>
        </section>
      )}

      {other.length > 0 && (
        <Disclosure level={2} title="Topics for other roles" className="hc-other-roles">
          <p className="meta">What other people see in Marsad, in case you are helping them.</p>
          {[...new Set(other.map((topic) => rolesLabel(topic.roles)))].map((label) => (
            <div key={label} className="hc-other-group">
              <p className="hc-group-label">{label}</p>
              <ul className="hc-link-list compact">
                {other
                  .filter((topic) => rolesLabel(topic.roles) === label)
                  .map((topic) => (
                    <TopicLink
                      key={topic.id}
                      id={topic.id}
                      title={topic.title}
                      meta={categoryTitle(topic.category)}
                    />
                  ))}
              </ul>
            </div>
          ))}
        </Disclosure>
      )}
    </>
  );
}

function TopicLink({ id, title, meta }) {
  return (
    <li>
      <Link to={helpLink(id)}>
        <span>
          {title}
          {meta && <span className="meta"> · {meta}</span>}
        </span>
        <HelpIcon name="arrow" size={14} />
      </Link>
    </li>
  );
}
