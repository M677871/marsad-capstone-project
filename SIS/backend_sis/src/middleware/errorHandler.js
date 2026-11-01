import { Prisma } from '@prisma/client';
import pg from 'pg';

import { HttpError } from '../utils/errors.js';

const send = (res, status, code, message, details) =>
  res.status(status).json({ error: { code, message, ...(details ? { details } : {}) } });

// Errors whose message quotes the data they failed on. A Prisma validation error prints the
// whole invocation — a user's email and password hash included — and a Postgres error can carry
// the offending row values.
const DATA_BEARING_ERRORS = [
  Prisma.PrismaClientKnownRequestError,
  Prisma.PrismaClientUnknownRequestError,
  Prisma.PrismaClientValidationError,
  Prisma.PrismaClientRustPanicError,
  Prisma.PrismaClientInitializationError,
  pg.DatabaseError,
];

/**
 * What to log for an unhandled error. For a data-bearing error that is its kind, its code, the
 * model and field names, and the stack frames — where and what kind, never which values. Any
 * other error is a programming error in this code, and its message is what fixes it.
 */
export function describeForLog(err) {
  if (!DATA_BEARING_ERRORS.some((type) => err instanceof type)) return err;
  const parts = [err.name];
  const code = err.code ?? err.errorCode;
  if (code) parts.push(`code=${code}`);
  if (typeof err.meta?.modelName === 'string') parts.push(`model=${err.meta.modelName}`);
  if (Array.isArray(err.meta?.target)) parts.push(`fields=${err.meta.target.join(',')}`);
  if (typeof err.constraint === 'string') parts.push(`constraint=${err.constraint}`);
  // The first lines of `stack` repeat the message, so keep only the frames.
  const frames = (err.stack ?? '')
    .split('\n')
    .filter((line) => line.trimStart().startsWith('at '));
  return [`${parts.join(' ')} (message withheld)`, ...frames].join('\n');
}

// Express identifies error middleware by its 4-argument signature, so `_next` must stay.
export function errorHandler(err, _req, res, _next) {
  if (err instanceof HttpError) {
    return send(res, err.status, err.code, err.message, err.details);
  }

  if (err instanceof Prisma.PrismaClientKnownRequestError) {
    switch (err.code) {
      case 'P2002':
        return send(res, 409, 'conflict', 'A record with the same unique value already exists');
      case 'P2003':
        return send(res, 409, 'conflict', 'The operation conflicts with related records');
      case 'P2025':
        return send(res, 404, 'not_found', 'Resource not found');
      default:
        break;
    }
  }

  if (err?.type === 'entity.parse.failed') {
    return send(res, 400, 'invalid_json', 'Request body is not valid JSON');
  }
  if (err?.type === 'entity.too.large') {
    return send(res, 413, 'payload_too_large', 'Request body is too large');
  }

  console.error('Unhandled error:', describeForLog(err));
  return send(res, 500, 'internal_error', 'Internal server error');
}
