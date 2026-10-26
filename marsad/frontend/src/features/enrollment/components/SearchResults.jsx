import { ErrorMessage } from '../../../shared/components/Pieces.jsx';
import { useStudentSearch } from '../services/enrollment.service.js';
import { StudentSelect } from './StudentSelect.jsx';

/** What the search found: how many, the picker over them, and more pages on request. */
export function SearchResults({ filters, selected, pinned, onChoose }) {
  const found = useStudentSearch(filters, true);
  const rows = found.data?.pages.flatMap((page) => page.students) ?? [];
  const total = found.data?.pages[0]?.total ?? 0;
  const what = filters.q ? `“${filters.q}”` : 'these filters';

  let status;
  // While a new search is on its way the previous results stay listed (no flicker), but their
  // count is not reported against the new words.
  if (!found.data || found.isPlaceholderData) status = 'Searching…';
  else if (total === 0) status = `No students match ${what}.`;
  else
    status = `${total} student${total === 1 ? '' : 's'} match ${what}${
      rows.length < total ? ` — showing ${rows.length}` : ''
    }.`;

  return (
    <>
      <p className="meta" role="status" aria-live="polite">
        {status}
      </p>
      <ErrorMessage error={found.error} />
      <StudentSelect rows={rows} selected={selected} pinned={pinned} onChoose={onChoose} />
      {found.hasNextPage && (
        <button
          type="button"
          onClick={() => found.fetchNextPage()}
          disabled={found.isFetchingNextPage}
        >
          {found.isFetchingNextPage ? 'Loading…' : 'Show more'}
        </button>
      )}
    </>
  );
}
