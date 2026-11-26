import { useQuery } from '@tanstack/react-query';

import { apiRequest } from '../../../shared/api/http.js';
import { useAuth } from '../../../shared/auth/context.js';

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

export function useExamsAwaitingReview(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: EXAMS_AWAITING_REVIEW_KEY,
    queryFn: () => request('/api/exams/awaiting-review'),
    enabled,
  });
}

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

export const closeGraceWindow = (request, examId) =>
  request(`/api/exams/${examId}/close-grace`, { method: 'POST' });

export const endExam = (request, examId) =>
  request(`/api/exams/${examId}/end`, { method: 'POST' });

export const reviewEvent = (request, examId, eventId, decision) =>
  request(`/api/exams/${examId}/events/${eventId}`, {
    method: 'PATCH',
    body: { review_status: decision },
  });

export const issueCameraCode = (request, examId, label) =>
  request(`/api/exams/${examId}/camera-codes`, { method: 'POST', body: { label } });

export const pairCamera = (code) =>
  apiRequest('/api/exams/pair', { method: 'POST', body: { code } });
