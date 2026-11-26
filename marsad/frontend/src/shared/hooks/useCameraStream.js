import { useCallback, useEffect, useRef, useState } from 'react';

import { openCameraStream } from '../api/ws.js';
import { useCamera } from './useCamera.js';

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
