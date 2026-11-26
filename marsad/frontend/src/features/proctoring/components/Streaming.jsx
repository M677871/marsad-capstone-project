import { useState } from 'react';

import { ErrorMessage, SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import { useCameraStream } from '../../../shared/hooks/useCameraStream.js';

export function Streaming({ paired, code, onStop }) {
  const [frames, setFrames] = useState(0);
  const [people, setPeople] = useState(0);
  const [error, setError] = useState(null);
  const {
    videoRef,
    cameraError,
    streaming: status,
    startStreaming: begin,
    stopStreaming: stop,
  } = useCameraStream({
    cameraOptions: { width: 1280, height: 720 },
    connection: { cameraCode: code, sessionId: paired.exam_id, sessionKind: 'exam' },
    onAck: (ack) => {
      setFrames((count) => count + 1);
      setPeople(ack.people ?? 0);
    },
    onError: setError,
  });

  const live = status === 'streaming';
  return (
    <main className="content narrow">
      <div className="page-intro">
        <h1>Room camera</h1>
        <p className="meta">Paired as <strong>{paired.label}</strong>.</p>
      </div>
      <ErrorMessage error={error} />

      <div className="camera card">
        <video ref={videoRef} playsInline muted aria-label="Room camera" />
        <div className="row">
          {live ? (
            <button type="button" onClick={stop}>
              Stop
            </button>
          ) : (
            <button type="button" className="primary" onClick={begin}>
              Start streaming
            </button>
          )}
          <button type="button" onClick={onStop}>
            Unpair
          </button>
          <StatusPill tone={live ? 'success' : 'neutral'}>
            {live ? 'streaming' : status === 'closed' ? 'exam ended' : status}
          </StatusPill>
        </div>
        {cameraError && (
          <p role="alert" className="error">
            {cameraError}
          </p>
        )}
      </div>

      <section className="card" aria-label="This device">
        <SectionLabel>This device</SectionLabel>
        <p className="meta">
          {frames} frames sent · {people} people in the last frame. Frames are analysed and
          discarded, except a short clip around anything flagged, which is kept for the instructor to
          review.
        </p>
      </section>
    </main>
  );
}
