import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

const securityHeaders = {
  'X-Frame-Options': 'DENY',
  'Content-Security-Policy': "frame-ancestors 'none'",
  'Referrer-Policy': 'no-referrer',
};

export default defineConfig({
  plugins: [react()],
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
