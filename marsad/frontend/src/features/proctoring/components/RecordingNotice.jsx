import { useClipPolicy } from '../services/clips.service.js';
import { recordingNotice } from '../../../shared/utils/clip-state.js';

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
