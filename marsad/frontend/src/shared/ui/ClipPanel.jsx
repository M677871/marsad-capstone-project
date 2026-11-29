import { useRef, useState } from 'react';

import { ErrorMessage } from './Pieces.jsx';
import { keptUntil, markerPercent, secondsLabel } from '../utils/clip-state.js';
import '../styles/clips.css';
import { useClipVideo } from '../hooks/useClipVideo.js';

export function ClipPanel({ examId, eventId, clip, actions, label }) {
  const video = useClipVideo(examId, eventId);
  const player = useRef(null);
  const [position, setPosition] = useState(0);
  const marker = markerPercent(clip);
  const progress = clip.duration_seconds ? Math.min(100, (position / clip.duration_seconds) * 100) : 0;

  const jump = () => {
    if (player.current) player.current.currentTime = clip.marker_seconds ?? 0;
  };

  return (
    <div className="clip-panel" role="group" aria-label={label ?? 'Clip of the flagged moment'}>
      <div className="clip-media">
        {video.loading && <p className="meta">Loading the clip…</p>}
        <ErrorMessage error={video.error} />
        {video.url && (
          <>
            <video
              ref={player}
              className="clip-video"
              src={video.url}
              controls
              playsInline
              preload="auto"
              aria-label="Clip of the flagged moment"
              onTimeUpdate={(event) => setPosition(event.currentTarget.currentTime)}
            />
            <div className="clip-timeline" aria-hidden="true">
              <div className="clip-progress" style={{ width: `${progress}%` }} />
              {marker !== null && <div className="clip-marker" style={{ left: `${marker}%` }} />}
            </div>
            {clip.marker_seconds != null && (
              <button type="button" className="clip-jump" onClick={jump}>
                Jump to the flagged moment ({secondsLabel(clip.marker_seconds)})
              </button>
            )}
          </>
        )}
        {clip.note && <p className="meta clip-note">{clip.note}</p>}
        <p className="meta">
          {clip.scope === 'zone' ? "The student's seat, cropped. " : 'The whole camera view. '}
          {keptUntil(clip)}. Shown only inside Marsad.
        </p>
      </div>
      {actions && <div className="clip-actions">{actions}</div>}
    </div>
  );
}
