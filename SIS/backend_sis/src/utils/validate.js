import { z } from 'zod';

import { badRequest, notFound } from './errors.js';

/** Validates `data` against a zod schema, throwing a 400 with field-level details on failure. */
export function parse(schema, data) {
  const result = schema.safeParse(data ?? {});
  if (!result.success) {
    const details = result.error.issues.map((issue) => ({
      path: issue.path.join('.'),
      message: issue.message,
    }));
    throw badRequest('Request validation failed', details);
  }
  return result.data;
}

const uuid = z.uuid();

/** Reads a UUID path parameter; malformed ids are reported as "not found". */
export function idParam(req, name, what) {
  const result = uuid.safeParse(req.params[name]);
  if (!result.success) throw notFound(what);
  return result.data;
}

// Shared field schemas
export const e164Phone = z
  .string()
  .regex(/^\+[1-9]\d{7,14}$/, 'Phone must be in E.164 format, e.g. +96170123456');
export const timeOfDay = z
  .string()
  .regex(/^([01]\d|2[0-3]):[0-5]\d$/, 'Time must be HH:MM (24-hour)');
export const isoDate = z.iso.date();
export const password = z.string().min(8, 'Password must be at least 8 characters').max(128);
export const nonEmpty = (max = 200) => z.string().trim().min(1).max(max);
