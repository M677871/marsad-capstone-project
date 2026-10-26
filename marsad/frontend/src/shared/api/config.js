export const API_URL = (import.meta.env.VITE_MRSAD_API_URL ?? 'http://localhost:8000').replace(
  /\/+$/,
  '',
);

export const WS_URL = (import.meta.env.VITE_MRSAD_API_URL ?? 'http://localhost:8000')
  .replace(/\/+$/, '')
  .replace(/^http/, 'ws');
