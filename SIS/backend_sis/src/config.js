import { z } from 'zod';

const csvList = z
  .string()
  .default('')
  .transform((value) =>
    value
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean),
  );

// A browser sends its Origin exactly as scheme://host[:port]. An entry with a trailing slash or a
// path never matches it, and "*" would open the API to every site, so both are refused at start-up
// rather than discovered as a CORS failure in someone's browser.
const isExactOrigin = (value) => {
  try {
    const url = new URL(value);
    return ['http:', 'https:'].includes(url.protocol) && url.origin === value;
  } catch {
    return false;
  }
};

const originList = csvList.pipe(
  z.array(
    z.string().refine(isExactOrigin, {
      error: (issue) =>
        `"${issue.input}" is not an exact origin; use scheme://host[:port] with no path, no trailing slash and no "*"`,
    }),
  ),
);

const configSchema = z.object({
  NODE_ENV: z.enum(['development', 'test', 'production']).default('development'),
  PORT: z.coerce.number().int().positive().default(4000),
  DATABASE_URL: z.string().min(1, 'DATABASE_URL is required'),
  PUBLIC_BASE_URL: z.url().default('http://localhost:4000'),
  JWT_PRIVATE_KEY_PATH: z.string().default('keys/private.pem'),
  JWT_PUBLIC_KEY_PATH: z.string().default('keys/public.pem'),
  JWT_ISSUER: z.string().min(1).default('mrsad-mock-sis'),
  JWT_EXPIRES_IN_SECONDS: z.coerce.number().int().positive().default(8 * 60 * 60),
  SERVICE_KEY: z.string().min(32, 'SERVICE_KEY must be at least 32 characters'),
  ALLOWED_REDIRECT_URIS: csvList,
  CORS_ORIGINS: originList,
  BCRYPT_ROUNDS: z.coerce.number().int().min(4).max(15).default(12),
});

/**
 * Audiences embedded in every issued token: the SIS itself (its admin UI calls this API with
 * the token) and Marsad (which verifies the same token via the public key).
 */
export const TOKEN_AUDIENCES = ['mock-sis', 'mrsad'];
export const SIS_AUDIENCE = 'mock-sis';

/** Parses and validates configuration from an env-like object. Throws a readable error. */
export function loadConfig(env = process.env) {
  const result = configSchema.safeParse(env);
  if (!result.success) {
    const problems = result.error.issues
      .map((issue) => `  - ${issue.path.join('.')}: ${issue.message}`)
      .join('\n');
    throw new Error(`Invalid SIS configuration (see .env.example):\n${problems}`);
  }
  return result.data;
}
