import { useClipPolicy } from '../services/clips.service.js';
import { recordingNotice } from '../../../shared/utils/clip-state.js';

/**
 * On the exam start screen: the exam is recorded for integrity review, what that means, and for
 * how long — read from the server's settings, never written into the page. It claims nothing
 * beyond what the platform does (no legal compliance, no guarantees it cannot keep).
 */
export default function RecordingNotice() {
  const policy = useClipPolicy();
  return (
    <aside className="notice recording-notice" aria-label="Recording notice">
      {recordingNotice(policy.data).map((line) => (
        <p key={line}>{line}</p>
      ))}
    </aside>
  );
}
