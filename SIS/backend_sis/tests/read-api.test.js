import request from 'supertest';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

import { SERVICE_KEY, bearer, buildContext, resetDatabase, seedFixture, tokenFor } from './helpers.js';

const ctx = buildContext();
let fx;
const service = { 'X-Service-Key': SERVICE_KEY };

beforeAll(async () => {
  await resetDatabase(ctx.prisma);
  fx = await seedFixture(ctx.prisma);
});
afterAll(() => ctx.prisma.$disconnect());

// Spec §3.5 — every endpoint Marsad syncs, called the way Marsad calls them (service key).
describe('roster/data API with the service key', () => {
  it('GET /universities/:id includes name and logo_url', async () => {
    const res = await request(ctx.app).get(`/universities/${fx.university.id}`).set(service);
    expect(res.status).toBe(200);
    expect(res.body).toMatchObject({ id: fx.university.id, name: 'Test University', logo_url: 'https://cdn.example/test-logo.png' });
  });

  it('GET /universities/:id/students returns only that university, with contact fields', async () => {
    const res = await request(ctx.app).get(`/universities/${fx.university.id}/students`).set(service);
    expect(res.status).toBe(200);
    expect(res.body).toHaveLength(4);
    expect(res.body[0]).toEqual(
      expect.objectContaining({ id: expect.any(String), user_id: expect.any(String), university_id: fx.university.id, name: expect.any(String), student_number: expect.any(String), status: expect.any(String), email: expect.any(String), phone: null }),
    );
  });

  it('GET /universities/:id/instructors', async () => {
    const res = await request(ctx.app).get(`/universities/${fx.university.id}/instructors`).set(service);
    expect(res.status).toBe(200);
    expect(res.body.map((i) => i.email).sort()).toEqual(['instructor@test.example', 'other.instructor@test.example']);
    expect(res.body.find((i) => i.email === 'instructor@test.example').phone).toBe('+96170000001');
  });

  it('GET /universities/:id/courses and GET /courses/:id/sections', async () => {
    const courses = await request(ctx.app).get(`/universities/${fx.university.id}/courses`).set(service);
    expect(courses.body).toEqual([{ id: fx.course.id, university_id: fx.university.id, course_code: 'CS401', course_name: 'Machine Learning' }]);

    const sections = await request(ctx.app).get(`/courses/${fx.course.id}/sections`).set(service);
    expect(sections.body).toEqual([
      { id: fx.section.id, course_id: fx.course.id, semester_id: fx.semester.id, section_name: 'A', instructor_id: fx.instructor.instructor.id, room: 'C105' },
    ]);
  });

  it('GET /sections/:id/roster lists only currently enrolled student_ids', async () => {
    const res = await request(ctx.app).get(`/sections/${fx.section.id}/roster`).set(service);
    expect(res.status).toBe(200);
    expect(res.body.sort()).toEqual([fx.student1.student.id, fx.student2.student.id].sort());
  });

  it('GET /sections/:id/enrollments includes dropped records', async () => {
    const res = await request(ctx.app).get(`/sections/${fx.section.id}/enrollments`).set(service);
    expect(res.body).toHaveLength(3);
    expect(res.body.find((e) => e.student_id === fx.droppedStudent.student.id)).toMatchObject({ status: 'dropped', dropped_at: expect.any(String) });
  });

  it('GET /sections/:id/schedule returns HH:MM wall-clock times', async () => {
    const res = await request(ctx.app).get(`/sections/${fx.section.id}/schedule`).set(service);
    expect(res.body).toEqual([{ id: expect.any(String), section_id: fx.section.id, day_of_week: 'Friday', start_time: '08:00', end_time: '09:30' }]);
  });

  it('GET /instructors/:id/assigned-sections', async () => {
    const res = await request(ctx.app).get(`/instructors/${fx.instructor.instructor.id}/assigned-sections`).set(service);
    expect(res.body).toEqual([
      expect.objectContaining({ id: fx.section.id, course_code: 'CS401', course_name: 'Machine Learning', semester_name: 'Fall 2026', section_name: 'A', room: 'C105' }),
    ]);
    const none = await request(ctx.app).get(`/instructors/${fx.otherInstructor.instructor.id}/assigned-sections`).set(service);
    expect(none.body).toEqual([]);
  });

  it('GET /semesters?university_id= returns YYYY-MM-DD dates', async () => {
    const res = await request(ctx.app).get(`/semesters?university_id=${fx.university.id}`).set(service);
    expect(res.body).toEqual([{ id: fx.semester.id, university_id: fx.university.id, name: 'Fall 2026', start_date: '2026-09-14', end_date: '2026-12-31' }]);
  });
});

describe('read API access control', () => {
  it('requires a credential', async () => {
    const res = await request(ctx.app).get(`/universities/${fx.university.id}/students`);
    expect(res.status).toBe(401);
  });

  it('rejects a wrong service key', async () => {
    const res = await request(ctx.app).get(`/universities/${fx.university.id}/students`).set({ 'X-Service-Key': 'wrong' });
    expect(res.status).toBe(401);
    expect(res.body.error.message).toBe('Invalid service key');
  });

  it('allows the university director, but not a director of another university', async () => {
    const own = await request(ctx.app).get(`/sections/${fx.section.id}/roster`).set(bearer(tokenFor(ctx, fx.director)));
    expect(own.status).toBe(200);
    const foreign = await request(ctx.app).get(`/sections/${fx.section.id}/roster`).set(bearer(tokenFor(ctx, fx.outsider)));
    expect(foreign.status).toBe(403);
  });

  it('does not let instructors or students read rosters directly from the SIS', async () => {
    for (const user of [fx.instructor, fx.student1]) {
      const res = await request(ctx.app).get(`/universities/${fx.university.id}/students`).set(bearer(tokenFor(ctx, user)));
      expect(res.status).toBe(403);
    }
  });

  it('lets any user of the university read its branding', async () => {
    const res = await request(ctx.app).get(`/universities/${fx.university.id}`).set(bearer(tokenFor(ctx, fx.student1)));
    expect(res.status).toBe(200);
  });

  it('reports malformed and unknown ids as 404', async () => {
    const malformed = await request(ctx.app).get('/sections/not-a-uuid/roster').set(service);
    expect(malformed.status).toBe(404);
    const unknown = await request(ctx.app).get('/sections/00000000-0000-4000-8000-000000000000/roster').set(service);
    expect(unknown.status).toBe(404);
  });
});
