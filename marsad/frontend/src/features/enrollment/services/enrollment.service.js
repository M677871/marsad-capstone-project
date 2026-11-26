import { keepPreviousData, useInfiniteQuery, useQuery } from '@tanstack/react-query';

import { useAuth } from '../../../shared/auth/context.js';

export const STUDENTS_KEY = ['enrollment', 'students'];
export const SECTIONS_KEY = ['enrollment', 'sections'];
export const SEARCH_PAGE = 50;

export function useEnrollmentStudents(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: STUDENTS_KEY,
    queryFn: () => request('/api/students'),
    enabled,
  });
}

export function searchPath({ q, enrollment, sectionId, offset = 0 }) {
  const params = new URLSearchParams();
  if (q) params.set('q', q);
  if (enrollment) params.set('enrollment', enrollment);
  if (sectionId) params.set('section_id', sectionId);
  params.set('limit', String(SEARCH_PAGE));
  if (offset) params.set('offset', String(offset));
  return `/api/students?${params}`;
}

export function useStudentSearch({ q, enrollment, sectionId }, enabled) {
  const { request } = useAuth();
  return useInfiniteQuery({
    queryKey: [...STUDENTS_KEY, 'search', q, enrollment, sectionId],
    queryFn: ({ pageParam, signal }) =>
      request(searchPath({ q, enrollment, sectionId, offset: pageParam }), { signal }),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((count, page) => count + page.students.length, 0);
      return loaded < last.total ? loaded : undefined;
    },
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useEnrollmentSections(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: SECTIONS_KEY,
    queryFn: () => request('/api/sections'),
    enabled,
    staleTime: 5 * 60 * 1000,
  });
}

export function enrollFaces(request, studentId, photos, answers = {}) {
  const form = new FormData();
  photos.forEach((photo, index) => form.append('photos', photo, `capture-${index}.jpg`));
  if (answers.confirmPossibleMatch) form.append('confirm_possible_match', 'true');
  (answers.confirmDistinctFrom ?? []).forEach((id) => form.append('confirm_distinct_from', id));
  if (answers.distinctReason) form.append('distinct_reason', answers.distinctReason);
  return request(`/api/students/${studentId}/face-enrollment`, { method: 'POST', form });
}

export function verifyFace(request, studentId, photo) {
  const form = new FormData();
  form.append('photo', photo, 'verify.jpg');
  return request(`/api/students/${studentId}/face-enrollment/verify`, { method: 'POST', form });
}

export const deleteFaces = (request, studentId) =>
  request(`/api/students/${studentId}/face-enrollment`, { method: 'DELETE' });
