import { useState } from 'react';

import { ClipCell } from './ClipCell.jsx';
import { ClipPanel } from '../../../shared/ui/ClipPanel.jsx';
import { Decision } from '../../../shared/ui/Decision.jsx';

/**
 * One flag in the live review table, with its evidence clip.
 *
 * Closed, the row reads as before: what was seen, and Confirm / Dismiss. Opened, the clip plays
 * in a row of its own and the decision moves beside the video — still one pair of buttons per
 * flag, now where the evidence is.
 */
export default function FlagRow({ examId, event, cells, onDecide, pending }) {
  const [open, setOpen] = useState(false);
  const watchable = event.clip?.status === 'ready' && event.clip?.can_watch;
  const watching = open && watchable;
  const decision = <Decision event={event} onDecide={onDecide} pending={pending} />;

  return (
    <>
      <tr>
        {cells}
        <td>
          <ClipCell clip={event.clip} open={watching} onToggle={() => setOpen((current) => !current)} />
        </td>
        <td>{watching ? <span className="meta">Beside the clip</span> : decision}</td>
      </tr>
      {watching && (
        <tr className="clip-row">
          <td colSpan={cells.length + 2}>
            <ClipPanel
              examId={examId}
              eventId={event.id}
              clip={event.clip}
              actions={decision}
              label={`Clip of the flag at ${new Date(event.timestamp).toLocaleTimeString()}`}
            />
          </td>
        </tr>
      )}
    </>
  );
}
