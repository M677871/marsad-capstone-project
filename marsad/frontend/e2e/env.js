// Environment for the cross-system end-to-end suite (Phase 10). Everything it needs is running
// for real: both APIs, both UIs, a Mailpit to receive the email, and the real face model.
//
//   E2E_BASE_URL             Mrsad UI                 (default http://localhost:5174)
//   E2E_MRSAD_API_URL        Mrsad API                (default http://localhost:8000)
//   E2E_SIS_API_URL          SIS API                  (default http://localhost:4000)
//   E2E_SIS_UI_URL           SIS UI                   (default http://localhost:5173)
//   E2E_SIS_LOGIN_URL        SIS hosted login page    (default <SIS UI>/login)
//   E2E_MAILPIT_URL          Mailpit web/API          (default http://localhost:8025)
//   E2E_PASSWORD             the SIS SEED_PASSWORD (every seeded account shares it)
//   E2E_INSTRUCTOR_EMAIL     seeded instructor        (default ahmad.khalil@demo-university.example)
//   E2E_DIRECTOR_EMAIL       seeded director          (default director@demo-university.example)
//   E2E_ADMIN_EMAIL          Mrsad Platform Admin
//   E2E_ADMIN_PASSWORD       its password
//   E2E_CAMERA_IDENTITY      the LFW identity both videos show (default Abdullah_Gul)
//   E2E_ENROLL_Y4M           video of that identity's FIRST photos  (make_y4m.py --limit 3)
//   E2E_CAMERA_Y4M           video of its LATER photos, never enrolled (make_y4m.py --skip 3)
//   E2E_ALLOW_MUTATIONS=1    required: onboards a university, enrolls a face, takes attendance,
//                            runs an exam. Point the Mrsad API at a DISPOSABLE database.
//   E2E_ALLOW_SIS_MUTATIONS=1  also required for the one SIS write: a drop decision answered Yes
//                            removes a student from a section in the SIS. Point the SIS API at a
//                            DISPOSABLE database too.
//   E2E_TIMEZONE             the university's timezone for onboarding (default Asia/Beirut)
const sisUi = (process.env.E2E_SIS_UI_URL ?? 'http://localhost:5173').replace(/\/+$/, '');

export const env = {
  baseUrl: (process.env.E2E_BASE_URL ?? 'http://localhost:5174').replace(/\/+$/, ''),
  mrsadApi: (process.env.E2E_MRSAD_API_URL ?? 'http://localhost:8000').replace(/\/+$/, ''),
  sisApi: (process.env.E2E_SIS_API_URL ?? 'http://localhost:4000').replace(/\/+$/, ''),
  sisUi,
  sisLoginUrl: process.env.E2E_SIS_LOGIN_URL ?? `${sisUi}/login`,
  mailpit: (process.env.E2E_MAILPIT_URL ?? 'http://localhost:8025').replace(/\/+$/, ''),
  password: process.env.E2E_PASSWORD ?? '',
  instructorEmail: process.env.E2E_INSTRUCTOR_EMAIL ?? 'ahmad.khalil@demo-university.example',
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

/** "HH:MM" for an instant in the university's timezone. */
export function localTime(date, timezone = env.timezone) {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: timezone,
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
}

/** "YYYY-MM-DD" for an instant in the university's timezone. */
export function localDate(date, timezone = env.timezone) {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: timezone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date);
}

/** Chromium flags that replace the webcam with a Y4M file. Everything after the sensor is real. */
export const fakeCamera = (y4m) => [
  '--use-fake-ui-for-media-stream',
  '--use-fake-device-for-media-stream',
  `--use-file-for-fake-video-capture=${y4m}`,
];
