// Data access for face enrollment (director only): the students with their enrollment state, and
// enrolling, checking and deleting one student's face. Photos go up as multipart form data.
// Reads are query hooks; a write is a plain call the page makes with its own `request`, inside
// its own mutation.

import { keepPreviousData, useInfiniteQuery, useQuery } from '@tanstack/react-query';

import { useAuth } from '../../../shared/auth/context.js';

export const STUDENTS_KEY = ['enrollment', 'students'];
export const SECTIONS_KEY = ['enrollment', 'sections'];
/** Students per page of search results. */
export const SEARCH_PAGE = 50;

export function useEnrollmentStudents(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: STUDENTS_KEY,
    queryFn: () => request('/api/students'),
    enabled,
  });
}

/** `GET /api/students` with the search words and filters, a page at a time. */
export function searchPath({ q, enrollment, sectionId, offset = 0 }) {
  const params = new URLSearchParams();
  if (q) params.set('q', q);
  if (enrollment) params.set('enrollment', enrollment);
  if (sectionId) params.set('section_id', sectionId);
  params.set('limit', String(SEARCH_PAGE));
  if (offset) params.set('offset', String(offset));
  return `/api/students?${params}`;
}

/**
 * The students matching a search, a page at a time. Its key sits under STUDENTS_KEY, so an
 * enrollment refreshes it with the whole list; a search that is replaced before it answers is
 * aborted (the request carries React Query's signal).
 */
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

/** The director's sections, for the section filter: fetched the first time it is opened. */
export function useEnrollmentSections(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: SECTIONS_KEY,
    queryFn: () => request('/api/sections'),
    enabled,
    staleTime: 5 * 60 * 1000,
  });
}

/**
 * Enroll a student from these photos, sent as capture-0.jpg, capture-1.jpg, …
 *
 * `answers` are the director's replies to a duplicate question, sent with the second attempt:
 * `confirmPossibleMatch` (a different person from a possible match), or `confirmDistinctFrom`
 * (student ids) with `distinctReason` (different people, e.g. twins). Only the ones given are sent.
 */
export function enrollFaces(request, studentId, photos, answers = {}) {
  const form = new FormData();
  photos.forEach((photo, index) => form.append('photos', photo, `capture-${index}.jpg`));
  if (answers.confirmPossibleMatch) form.append('confirm_possible_match', 'true');
  (answers.confirmDistinctFrom ?? []).forEach((id) => form.append('confirm_distinct_from', id));
  if (answers.distinctReason) form.append('distinct_reason', answers.distinctReason);
  return request(`/api/students/${studentId}/face-enrollment`, { method: 'POST', form });
}

/** Match one photo against every enrolled student. */
export function verifyFace(request, studentId, photo) {
  const form = new FormData();
  form.append('photo', photo, 'verify.jpg');
  return request(`/api/students/${studentId}/face-enrollment/verify`, { method: 'POST', form });
}

export const deleteFaces = (request, studentId) =>
  request(`/api/students/${studentId}/face-enrollment`, { method: 'DELETE' });
