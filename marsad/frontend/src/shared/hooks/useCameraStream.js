import { useCallback, useEffect, useRef, useState } from 'react';

import { openCameraStream } from '../api/ws.js';
import { useCamera } from './useCamera.js';

/**
 * A webcam streaming into `/ws/camera`: it starts the camera, opens the socket, sends a frame for
 * each acknowledgement, and stops both together, on pause, when the session closes, and when the
 * page goes away. Live attendance, the live exam view and the paired room camera use it; each used
 * to carry its own copy of this.
 *
 * - `cameraOptions`: passed to `useCamera` (the room camera asks for 1280×720).
 * - `connection`: what `openCameraStream` needs to sign in and bind: `token` or `cameraCode`,
 *   `sessionId` and `sessionKind`.
 * - `onAck`: called with every acknowledgement, for the page to show or act on.
 * - `onError`: the page's own error state; it gets null when a new start clears it.
 */
export function useCameraStream({ cameraOptions, connection, onAck, onError }) {
  const {
    videoRef,
    error: cameraError,
    start: startCamera,
    stop: stopCamera,
    capture,
  } = useCamera(cameraOptions);
  const [streaming, setStreaming] = useState('idle');
  const stopStreamRef = useRef(null);

  const stopStreaming = useCallback(() => {
    stopStreamRef.current?.();
    stopStreamRef.current = null;
    stopCamera();
    setStreaming('idle');
  }, [stopCamera]);

  useEffect(() => stopStreaming, [stopStreaming]);

  const startStreaming = async () => {
    await startCamera();
    onError(null);
    setStreaming('connecting');
    stopStreamRef.current = openCameraStream({
      ...connection,
      grabFrame: capture,
      onAck,
      onStatus: (status, message) => {
        setStreaming(status);
        if (status === 'error') onError(new Error(message));
        if (status === 'closed') stopCamera();
      },
    });
  };

  return { videoRef, cameraError, streaming, startStreaming, stopStreaming };
}
