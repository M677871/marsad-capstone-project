import '@testing-library/jest-dom/vitest';
import { cleanup, configure } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

configure({ asyncUtilTimeout: 3000 });

globalThis.URL.createObjectURL = vi.fn(() => 'blob:mock');
globalThis.URL.revokeObjectURL = vi.fn();

// jsdom renders dialog elements but does not implement their native methods.
if (!HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
    this.querySelector('button')?.focus();
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
}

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
