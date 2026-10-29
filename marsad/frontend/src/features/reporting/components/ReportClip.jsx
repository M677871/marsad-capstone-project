import { useState } from 'react';

import { useClip } from '../services/clips.service.js';
import { clipView } from '../../../shared/utils/clip-state.js';
import { Decision } from '../../../shared/ui/Decision.jsx';
import { ClipPanel } from '../../../shared/ui/ClipPanel.jsx';

/**
 * A flag in a report: its clip is asked for only when someone opens it, through the same
 * endpoint and the same access rules as the live page.
 */
export function ReportClip({ examId, event, canDecide, onDecide, pending }) {
  const [open, setOpen] = useState(false);
  const meta = useClip(examId, event.id, open);
  const view = meta.data ? clipView(meta.data) : null;
  const decision =
    canDecide && onDecide ? <Decision event={event} onDecide={onDecide} pending={pending} /> : null;

  return (
    <div className="report-clip">
      <button type="button" aria-expanded={open} onClick={() => setOpen((current) => !current)}>
        {open ? 'Hide clip' : 'Watch clip'}
      </button>
      {open && (
        <>
          {meta.isLoading && <span className="meta"> Loading…</span>}
          {meta.error && (
            <p className="meta clip-state">
              {meta.error.code === 'clip_not_found'
                ? 'No clip was recorded for this flag.'
                : meta.error.message}
            </p>
          )}
          {view && view.kind !== 'ready' && <p className="meta clip-state">{view.text}</p>}
          {view?.kind === 'ready' && (
            <ClipPanel examId={examId} eventId={event.id} clip={meta.data} actions={decision} />
          )}
        </>
      )}
    </div>
  );
}
