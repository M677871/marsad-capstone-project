import { useCallback, useEffect, useRef, useState } from 'react';

/**
 * Browser camera access for the enrollment page (spec §4.3: photos are captured in Mrsad's own
 * UI). Phase 6 reuses this for the live attendance stream.
 *
 * getUserMedia only works on localhost or HTTPS, and the user can refuse permission, so every
 * failure is reported as a readable message rather than leaving a dead black rectangle.
 */
export function useCamera({ width = 1280, height = 720 } = {}) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [state, setState] = useState('idle'); // idle | starting | live | error
  const [error, setError] = useState(null);

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setState('idle');
  }, []);

  const start = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      setError(
        'This browser will not give the page a camera. Cameras need HTTPS, or localhost in development.',
      );
      setState('error');
      return;
    }
    setState('starting');
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: width }, height: { ideal: height }, facingMode: 'user' },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
      setState('live');
    } catch (cause) {
      setError(
        cause?.name === 'NotAllowedError'
          ? 'Camera permission was refused. Allow it in the browser, then start the camera again.'
          : `The camera could not be started: ${cause?.message ?? cause?.name ?? 'unknown error'}`,
      );
      setState('error');
    }
  }, [width, height]);

  /** Grab the current video frame as a JPEG Blob. Returns null if the camera is not running. */
  const capture = useCallback(async () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth) return null;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext('2d').drawImage(video, 0, 0);
    return new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.92));
  }, []);

  // Releases the camera light when the page unmounts.
  useEffect(() => stop, [stop]);

  return { videoRef, state, error, start, stop, capture };
}
