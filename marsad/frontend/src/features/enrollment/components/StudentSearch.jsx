import { useState } from 'react';

import { SectionOptions } from './SectionOptions.jsx';

/** The API's limit on search text (enrollment/search.py, MAX_QUERY_LENGTH). */
const MAX_SEARCH_LENGTH = 100;

/** The search box and the two filters. Nothing here fetches until it is used. */
export function StudentSearch({ text, onText, enrollment, onEnrollment, sectionId, onSection }) {
  // The section list is only asked for once somebody opens the filter.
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
