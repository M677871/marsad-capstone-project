import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

// The auth callback handles a session token, and the admin page collects a password: this app
// must never be framed and must not leak its URL. Production hosting must send the same headers.
const securityHeaders = {
  'X-Frame-Options': 'DENY',
  'Content-Security-Policy': "frame-ancestors 'none'",
  'Referrer-Policy': 'no-referrer',
};

export default defineConfig({
  plugins: [react()],
  // Static assets (the Mrsad logo) live in marsad/public, shared with nothing else in the repo.
  // Vite would otherwise look for frontend/public, which does not exist.
  publicDir: '../public',
  server: { port: 5174, strictPort: true, headers: securityHeaders },
  preview: { port: 5174, strictPort: true, headers: securityHeaders },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.js'],
    include: ['src/**/*.test.{js,jsx}'],
    restoreMocks: true,
  },
});
