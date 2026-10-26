import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

// The hosted login page collects passwords: it must never be framed (clickjacking) and should
// not leak its URL (redirect_uri/state) via the Referer header. Production hosting must send the
// same headers.
const securityHeaders = {
  'X-Frame-Options': 'DENY',
  'Content-Security-Policy': "frame-ancestors 'none'",
  'Referrer-Policy': 'no-referrer',
};

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true, headers: securityHeaders },
  preview: { port: 5173, strictPort: true, headers: securityHeaders },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.js'],
    include: ['src/**/*.test.{js,jsx}'],
    restoreMocks: true,
  },
});
