// WebSocket clients for live attendance (plan §7.3).
//
// The token goes in the FIRST MESSAGE, never the URL: a query string ends up in server logs and
// in document.referrer, which is the same reason the SIS login uses a fragment (§6.2).

import { WS_URL } from '../../config/env.js';

/**
 * Live attendance events for the sections this user can see.
 * Reconnects with a backoff, because a lecture outlasts a flaky wifi connection.
 */
export function openEventStream({ token, onEvent, onStatus }) {
  let socket = null;
  let attempt = 0;
  let closed = false;
  let timer = null;

  const connect = () => {
    if (closed) return;
    socket = new WebSocket(`${WS_URL}/ws/events`);
    socket.onopen = () => {
      attempt = 0;
      socket.send(JSON.stringify({ type: 'auth', token }));
    };
    socket.onmessage = (message) => {
      const event = JSON.parse(message.data);
      if (event.type === 'ready') onStatus?.('live');
      else if (event.type === 'error') onStatus?.('error', event.message);
      else onEvent?.(event);
    };
    socket.onclose = () => {
      if (closed) return;
      onStatus?.('reconnecting');
      // 1s, 2s, 4s… capped: a classroom should recover on its own without hammering the API.
      timer = setTimeout(connect, Math.min(1000 * 2 ** attempt++, 15000));
    };
  };

  connect();
  return () => {
    closed = true;
    clearTimeout(timer);
    socket?.close();
  };
}

/**
 * Streams JPEG frames for one attendance session.
 *
 * Sends the next frame only after the server acknowledges the previous one, so a slow CPU slows
 * the capture rate instead of building a queue of stale frames. Attendance gains nothing from a
 * frame that is ten seconds old.
 */
export function openCameraStream({
  token,
  // A paired room camera has no SIS account; its exam code is the whole credential.
  cameraCode,
  sessionId,
  sessionKind = 'attendance',
  grabFrame,
  onAck,
  onStatus,
  intervalMs = 400,
}) {
  const socket = new WebSocket(`${WS_URL}/ws/camera`);
  let stopped = false;
  let timer = null;

  const sendNext = async () => {
    if (stopped || socket.readyState !== WebSocket.OPEN) return;
    let blob;
    try {
      blob = await grabFrame();
    } catch {
      blob = null; // a camera that stopped mid-session: skip this tick and try the next
    }
    if (stopped) return;
    if (!blob) {
      timer = setTimeout(sendNext, intervalMs);
      return;
    }
    socket.send(await blob.arrayBuffer());
  };

  socket.onopen = () => {
    if (cameraCode) {
      // One message, and the server already knows which exam it belongs to.
      socket.send(JSON.stringify({ type: 'camera_code', code: cameraCode }));
      return;
    }
    socket.send(JSON.stringify({ type: 'auth', token }));
    socket.send(JSON.stringify({ type: 'bind', session_id: sessionId, session_kind: sessionKind }));
  };

  socket.onmessage = (message) => {
    const event = JSON.parse(message.data);
    if (event.type === 'bound') {
      onStatus?.('streaming');
      sendNext();
    } else if (event.type === 'ack') {
      onAck?.(event);
      timer = setTimeout(sendNext, intervalMs);
    } else if (event.type === 'session_closed') {
      onStatus?.('closed');
      stopped = true;
    } else if (event.type === 'error') {
      onStatus?.('error', event.message);
      stopped = true;
    }
  };

  socket.onclose = () => {
    if (!stopped) onStatus?.('closed');
  };

  return () => {
    stopped = true;
    clearTimeout(timer);
    socket.close();
  };
}
