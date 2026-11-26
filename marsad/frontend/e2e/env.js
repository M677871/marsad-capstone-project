const sisUi = (process.env.E2E_SIS_UI_URL ?? 'http://localhost:5173').replace(/\/+$/, '');

export const env = {
  baseUrl: (process.env.E2E_BASE_URL ?? 'http://localhost:5174').replace(/\/+$/, ''),
  mrsadApi: (process.env.E2E_MRSAD_API_URL ?? 'http://localhost:8000').replace(/\/+$/, ''),
  sisApi: (process.env.E2E_SIS_API_URL ?? 'http://localhost:4000').replace(/\/+$/, ''),
  sisUi,
  sisLoginUrl: process.env.E2E_SIS_LOGIN_URL ?? `${sisUi}/login`,
  mailpit: (process.env.E2E_MAILPIT_URL ?? 'http://localhost:8025').replace(/\/+$/, ''),
  password: process.env.E2E_PASSWORD ?? '',
  instructorEmail: process.env.E2E_INSTRUCTOR_EMAIL ?? 'charbel.fakhri@demo-university.example',
  directorEmail: process.env.E2E_DIRECTOR_EMAIL ?? 'director@demo-university.example',
  adminEmail: process.env.E2E_ADMIN_EMAIL ?? '',
  adminPassword: process.env.E2E_ADMIN_PASSWORD ?? '',
  identity: process.env.E2E_CAMERA_IDENTITY ?? 'Abdullah_Gul',
  enrollY4m: process.env.E2E_ENROLL_Y4M ?? '',
  cameraY4m: process.env.E2E_CAMERA_Y4M ?? '',
  allowMutations: process.env.E2E_ALLOW_MUTATIONS === '1',
  allowSisMutations: process.env.E2E_ALLOW_SIS_MUTATIONS === '1',
  timezone: process.env.E2E_TIMEZONE ?? 'Asia/Beirut',
};

export function localTime(date, timezone = env.timezone) {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: timezone,
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
}

export function localDate(date, timezone = env.timezone) {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: timezone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date);
}

export const fakeCamera = (y4m) => [
  '--use-fake-ui-for-media-stream',
  '--use-fake-device-for-media-stream',
  `--use-file-for-fake-video-capture=${y4m}`,
];
