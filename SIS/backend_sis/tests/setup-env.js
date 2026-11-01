import dotenv from 'dotenv';

// Point every test at the *_test database (overrides anything loaded from .env).
dotenv.config({ path: '.env.test', override: true, quiet: true });
