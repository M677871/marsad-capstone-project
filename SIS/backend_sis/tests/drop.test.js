import request from 'supertest';
import { afterAll, beforeEach, describe, expect, it } from 'vitest';

import { SERVICE_KEY, bearer, buildContext, resetDatabase, seedFixture, tokenFor } from './helpers.js';

const ctx = buildContext();
let fx;
const service = { 'X-Service-Key': SERVICE_KEY };

beforeEach(async () => {
  await resetDatabase(ctx.prisma);
  fx = await seedFixture(ctx.prisma);
});
afterAll(() => ctx.prisma.$disconnect());

const dropPath = () => `/sections/${fx.section.id}/roster/${fx.student1.student.id}`;
const enrollmentOf = (studentId) =>
  ctx.prisma.sectionEnrollment.findUnique({
    where: { student_id_section_id: { student_id: studentId, section_id: fx.section.id } },
  });

// Spec §3.5/§4.6 — the single write endpoint Marsad is permitted to call.
describe('DELETE /sections/:id/roster/:studentId', () => {
  it('drops the student when Marsad calls with the service key and the assigned instructor’s token', async () => {
    const res = await request(ctx.app)
      .delete(dropPath())
      .set({ ...service, ...bearer(tokenFor(ctx, fx.instructor)) });

    expect(res.status).toBe(200);
    expect(res.body).toEqual({ success: true });

    const enrollment = await enrollmentOf(fx.student1.student.id);
    expect(enrollment.status).toBe('dropped');
    expect(enrollment.dropped_at).toBeInstanceOf(Date);

    const roster = await request(ctx.app).get(`/sections/${fx.section.id}/roster`).set(service);
    expect(roster.body).toEqual([fx.student2.student.id]);
  });

  it('is idempotent: dropping an already-dropped student returns 200 and keeps the original timestamp', async () => {
    const headers = { ...service, ...bearer(tokenFor(ctx, fx.instructor)) };
    await request(ctx.app).delete(dropPath()).set(headers);
    const first = await enrollmentOf(fx.student1.student.id);

    const again = await request(ctx.app).delete(dropPath()).set(headers);
    expect(again.status).toBe(200);
    expect(again.body).toEqual({ success: true });
    const second = await enrollmentOf(fx.student1.student.id);
    expect(second.dropped_at).toEqual(first.dropped_at);
  });

  it('refuses an instructor calling without the service key (not via Marsad)', async () => {
    const res = await request(ctx.app).delete(dropPath()).set(bearer(tokenFor(ctx, fx.instructor)));
    expect(res.status).toBe(403);
    expect((await enrollmentOf(fx.student1.student.id)).status).toBe('enrolled');
  });

  it('refuses an instructor who is not assigned to the section, even via Marsad', async () => {
    const res = await request(ctx.app).delete(dropPath()).set({ ...service, ...bearer(tokenFor(ctx, fx.otherInstructor)) });
    expect(res.status).toBe(403);
    expect((await enrollmentOf(fx.student1.student.id)).status).toBe('enrolled');
  });

  it('requires an acting user — the service key alone is not enough', async () => {
    const res = await request(ctx.app).delete(dropPath()).set(service);
    expect(res.status).toBe(401);
    expect((await enrollmentOf(fx.student1.student.id)).status).toBe('enrolled');
  });

  it('allows the university director (SIS admin UI) but not a student or another university’s director', async () => {
    const student = await request(ctx.app).delete(dropPath()).set({ ...service, ...bearer(tokenFor(ctx, fx.student1)) });
    expect(student.status).toBe(403);
    const outsider = await request(ctx.app).delete(dropPath()).set({ ...service, ...bearer(tokenFor(ctx, fx.outsider)) });
    expect(outsider.status).toBe(403);
    expect((await enrollmentOf(fx.student1.student.id)).status).toBe('enrolled');

    const director = await request(ctx.app).delete(dropPath()).set(bearer(tokenFor(ctx, fx.director)));
    expect(director.status).toBe(200);
    expect((await enrollmentOf(fx.student1.student.id)).status).toBe('dropped');
  });

  it('returns 404 when the student has no enrollment in the section', async () => {
    const res = await request(ctx.app)
      .delete(`/sections/${fx.section.id}/roster/${fx.inactiveStudent.student.id}`)
      .set({ ...service, ...bearer(tokenFor(ctx, fx.instructor)) });
    expect(res.status).toBe(404);
  });
});
