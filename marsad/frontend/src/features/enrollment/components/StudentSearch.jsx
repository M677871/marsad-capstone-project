import { useState } from 'react';

import { SectionOptions } from './SectionOptions.jsx';

const MAX_SEARCH_LENGTH = 100;

export function StudentSearch({ text, onText, enrollment, onEnrollment, sectionId, onSection }) {
  const [wantSections, setWantSections] = useState(Boolean(sectionId));
  return (
    <div className="row student-search" role="search">
      <div className="search-box">
        <input
          type="search"
          aria-label="Search students"
          placeholder="Name, student number, email or course code"
          value={text}
          maxLength={MAX_SEARCH_LENGTH}
          onChange={(event) => onText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Escape') onText('');
          }}
        />
        {text && (
          <button
            type="button"
            className="clear-search"
            aria-label="Clear search"
            onClick={() => onText('')}
          >
            ×
          </button>
        )}
      </div>
      <select
        aria-label="Enrollment status"
        value={enrollment}
        onChange={(event) => onEnrollment(event.target.value)}
      >
        <option value="">Any status</option>
        <option value="not_enrolled">Not enrolled</option>
        <option value="enrolled">Enrolled</option>
        <option value="needs_review">Needs re-enrollment</option>
      </select>
      <select
        aria-label="Section"
        value={sectionId}
        onFocus={() => setWantSections(true)}
        onChange={(event) => onSection(event.target.value)}
      >
        <option value="">Any section</option>
        {wantSections && <SectionOptions />}
      </select>
    </div>
  );
}
