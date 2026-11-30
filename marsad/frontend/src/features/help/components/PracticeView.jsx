import { Link } from 'react-router';

import { PRACTICE } from '../data/practice.js';
import { TOPIC } from '../data/topics.jsx';
import { categoryTitle, helpLink } from '../utils/content.js';
import { AttendancePractice } from './AttendancePractice.jsx';
import { Breadcrumb } from './Breadcrumb.jsx';
import { FlagPractice } from './FlagPractice.jsx';
import { HelpIcon } from './HelpIcon.jsx';

const STAGES = { 'practice-attendance': AttendancePractice, 'practice-flag': FlagPractice };

// A safe simulation, always under the same banner: it runs in the page and changes nothing.
export function PracticeView({ id, headingRef }) {
  const practice = PRACTICE.find((item) => item.id === id);
  const topic = TOPIC[practice.topic];
  const Stage = STAGES[id];
  return (
    <section className="hc-practice" aria-labelledby="hc-view-title">
      <Breadcrumb
        trail={[categoryTitle(topic.category), { label: topic.title, to: topic.id }]}
        current="Practice"
      />
      <header className="hc-view-head">
        <h1 id="hc-view-title" ref={headingRef} tabIndex={-1}>
          {practice.title}
        </h1>
        <p className="hc-lead">{practice.summary}</p>
      </header>
      <p className="hc-practice-banner">
        <HelpIcon name="practice" />
        <span>
          <strong>Practice: no real data is changed.</strong> The class, the students and the camera
          are pretend, and nothing you do here is sent anywhere.
        </span>
      </p>
      <Stage />
      <p className="hc-read-more">
        <Link to={helpLink(topic.id)}>
          <HelpIcon name="back" size={14} /> Back to {topic.title}
        </Link>
      </p>
    </section>
  );
}
