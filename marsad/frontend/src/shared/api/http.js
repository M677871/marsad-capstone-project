// Thin fetch wrapper for the Mrsad API. Errors always arrive as
// { error: { code, message, details? } } (see marsad/CLAUDE.md), surfaced here as ApiError.

import { API_URL } from '../../config/env.js';

export class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export async function apiRequest(path, { method = 'GET', body, form, token, signal } = {}) {
  const headers = {};
  // `form` is a FormData (enrollment photos). The browser sets its own multipart Content-Type
  // with the boundary, so we must not set one here.
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: form ?? (body === undefined ? undefined : JSON.stringify(body)),
      signal,
    });
  } catch (error) {
    if (error?.name === 'AbortError') throw error;
    throw new ApiError(0, 'network_error', `Cannot reach the Mrsad API at ${API_URL}.`);
  }

  const text = response.status === 204 ? '' : await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const error = data?.error;
    throw new ApiError(
      response.status,
      error?.code ?? 'http_error',
      error?.message ?? `Request failed with status ${response.status}`,
      error?.details,
    );
  }
  return data;
}
