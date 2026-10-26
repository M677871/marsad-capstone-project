// Environment for the end-to-end tests (all optional except E2E_PASSWORD):
//   E2E_BASE_URL          SIS UI under test               (default http://localhost:5173)
//   E2E_SIS_API_URL       SIS API the UI talks to          (default http://localhost:4000)
//   E2E_PASSWORD          password of the seeded accounts (the SIS SEED_PASSWORD)
//   E2E_DIRECTOR_EMAIL    seeded director                 (default director@demo-university.example)
//   E2E_STUDENT_EMAIL     seeded student                  (default sara.nassar@demo-university.example)
//   E2E_REDIRECT_URI      an ALLOWED_REDIRECT_URIS entry  (default http://localhost:5174/auth/callback)
//   E2E_ALLOW_MUTATIONS=1 required by specs that create data — point them at a disposable database.
export const env = {
  apiUrl: (process.env.E2E_SIS_API_URL ?? 'http://localhost:4000').replace(/\/+$/, ''),
  password: process.env.E2E_PASSWORD ?? '',
  directorEmail: process.env.E2E_DIRECTOR_EMAIL ?? 'director@demo-university.example',
  studentEmail: process.env.E2E_STUDENT_EMAIL ?? 'sara.nassar@demo-university.example',
  redirectUri: process.env.E2E_REDIRECT_URI ?? 'http://localhost:5174/auth/callback',
  allowMutations: process.env.E2E_ALLOW_MUTATIONS === '1',
};
