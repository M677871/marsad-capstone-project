import { WS_URL } from '../../config/env.js';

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

export function openCameraStream({
  token,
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
      blob = null;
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
