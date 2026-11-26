import '@testing-library/jest-dom/vitest';
import { cleanup, configure } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

configure({ asyncUtilTimeout: 3000 });

globalThis.URL.createObjectURL = vi.fn(() => 'blob:mock');
globalThis.URL.revokeObjectURL = vi.fn();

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
