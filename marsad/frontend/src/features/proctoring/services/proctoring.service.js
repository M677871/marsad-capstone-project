// Data access for proctoring: the exam lists, one exam with its register and flags, its extra
// room cameras, and the writes that move an exam along. Reads are query hooks; a write is a plain
// call the page makes with its own `request`, inside its own mutation. Evidence clips and the
// "Flag incident" button have their own module, clips/clipApi.js.

import { useQuery } from '@tanstack/react-query';

import { apiRequest } from '../../../shared/api/http.js';
import { useAuth } from '../../../shared/auth/context.js';

/** The running list's key, and the prefix of every exam list: invalidating it refreshes both. */
export const EXAMS_KEY = ['exams'];
export const EXAMS_AWAITING_REVIEW_KEY = ['exams', 'awaiting-review'];
export const examKey = (examId) => ['exam', examId];
export const cameraCodesKey = (examId) => ['camera-codes', examId];

export function useRunningExams(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: EXAMS_KEY,
    queryFn: () => request('/api/exams'),
    enabled,
    refetchInterval: 30_000,
  });
}

/** Ended exams whose flags still need a person. */
export function useExamsAwaitingReview(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: EXAMS_AWAITING_REVIEW_KEY,
    queryFn: () => request('/api/exams/awaiting-review'),
    enabled,
  });
}

/** One exam: its register, its flags and its camera feeds. */
export function useExam(examId) {
  const { request } = useAuth();
  return useQuery({
    queryKey: examKey(examId),
    queryFn: () => request(`/api/exams/${examId}`),
    refetchInterval: 15_000,
  });
}

export function useCameraCodes(examId) {
  const { request } = useAuth();
  return useQuery({
    queryKey: cameraCodesKey(examId),
    queryFn: () => request(`/api/exams/${examId}/camera-codes`),
  });
}

export const startExam = (request, body) => request('/api/exams', { method: 'POST', body });

/** Settle the register now instead of when the grace window ends. */
export const closeGraceWindow = (request, examId) =>
  request(`/api/exams/${examId}/close-grace`, { method: 'POST' });

export const endExam = (request, examId) =>
  request(`/api/exams/${examId}/end`, { method: 'POST' });

/** The instructor confirms or dismisses a flag. */
export const reviewEvent = (request, examId, eventId, decision) =>
  request(`/api/exams/${examId}/events/${eventId}`, {
    method: 'PATCH',
    body: { review_status: decision },
  });

export const issueCameraCode = (request, examId, label) =>
  request(`/api/exams/${examId}/camera-codes`, { method: 'POST', body: { label } });

/**
 * A room camera joins an exam with its pairing code. It has no session, so this is the one call
 * made without a token: the code itself is the credential.
 */
export const pairCamera = (code) =>
  apiRequest('/api/exams/pair', { method: 'POST', body: { code } });
