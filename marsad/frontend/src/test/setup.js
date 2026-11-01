import '@testing-library/jest-dom/vitest';
import { cleanup, configure } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

// findBy* waits up to 1 s by default. With ten jsdom files running in parallel on this machine,
// a file's first render has been measured at 1.2 s, which failed a correct test about one run in
// three. Three seconds absorbs the contention; an element that never appears still fails.
configure({ asyncUtilTimeout: 3000 });

// The enrollment page previews captured photos as object URLs. jsdom's own createObjectURL
// reaches into a Blob internal that files built with Node's global File constructor do not
// have, so it is replaced outright rather than only when missing.
globalThis.URL.createObjectURL = vi.fn(() => 'blob:mock');
globalThis.URL.revokeObjectURL = vi.fn();

// Pages that watch a session open a WebSocket on mount. Left alone, Node's real WebSocket tries
// to reach localhost:8000 — so a unit test would quietly depend on whether a dev server happens
// to be running, and connect to it when one is. This stub keeps the suite off the network; the
// tests that care about live updates drive `openEventStream` directly instead.
class InertSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;

  constructor(url) {
    this.url = url;
    this.readyState = InertSocket.CONNECTING;
  }

  send() {}

  close() {
    this.readyState = InertSocket.CLOSED;
    this.onclose?.({ code: 1000, reason: '' });
  }

  addEventListener() {}
  removeEventListener() {}
}
globalThis.WebSocket = InertSocket;

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  localStorage.clear();
});
