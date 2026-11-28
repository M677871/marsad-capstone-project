export const API_URL = (import.meta.env.VITE_MRSAD_API_URL ?? 'http://localhost:8000').replace(
  /\/+$/,
  '',
);

export const WS_URL = (import.meta.env.VITE_MRSAD_API_URL ?? 'http://localhost:8000')
  .replace(/\/+$/, '')
  .replace(/^http/, 'ws');

// Mrsad's own logo (marsad/public/images), for surfaces that belong to no university.
export const MRSAD_LOGO_URL = `${import.meta.env.BASE_URL}images/logo.png`;
