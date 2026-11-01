import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError } from '../../../shared/api/http.js';
import { AuthContext } from '../../../shared/auth/context.js';
import { ReportClip } from './ReportClip.jsx';

// A flag's clip in a report: asked for only when opened, through the same endpoint and access
// rules as the live page, with the decision beside the video.

afterEach(() => vi.restoreAllMocks());

const EVENT = { id: 'ev-1', review_status: 'unreviewed', event_type: 'phone_detected' };
const CLIP = {
  id: 'clip-1',
  event_id: 'ev-1',
  exam_id: 'exam-1',
  status: 'ready',
  can_watch: true,
  scope: 'full',
  started_at: '2026-09-21T09:29:55Z',
  ended_at: '2026-09-21T09:30:05Z',
  duration_seconds: 10,
  marker_seconds: 5,
  purge_after: '2026-12-20T09:30:00Z',
  purged_at: null,
  failure_reason: null,
  note: 'The camera stopped before the moment was over, so the clip ends early.',
  size_bytes: 8,
  stream_path: '/api/exams/exam-1/events/ev-1/clip/stream',
};

function renderClip({ metadata, canDecide = true, onDecide = vi.fn() }) {
  const request = vi.fn(async () => {
    if (metadata instanceof Error) throw metadata;
    return metadata;
  });
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response(new Uint8Array([0, 0, 0, 24, 102, 116, 121, 112]), {
      status: 206,
      headers: { 'Content-Range': 'bytes 0-7/8' },
    }),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <AuthContext.Provider value={{ token: 'tok', me: { role: 'instructor' }, request }}>
        <ReportClip examId="exam-1" event={EVENT} canDecide={canDecide} onDecide={onDecide} />
      </AuthContext.Provider>
    </QueryClientProvider>,
  );
  return { request, onDecide };
}

describe('a clip in a report', () => {
  it('asks for nothing until it is opened', () => {
    const { request } = renderClip({ metadata: CLIP });
    expect(request).not.toHaveBeenCalled();
    expect(globalThis.fetch).not.toHaveBeenCalled();
  });

  it('plays when opened, says how it was made, and decides beside the video', async () => {
    const { request, onDecide } = renderClip({ metadata: CLIP });
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Watch clip' }));

    expect(request).toHaveBeenCalledWith('/api/exams/exam-1/events/ev-1/clip');
    const panel = await screen.findByRole('group', { name: 'Clip of the flagged moment' });
    expect(await within(panel).findByLabelText('Clip of the flagged moment')).toHaveAttribute(
      'src',
      'blob:mock',
    );
    expect(panel).toHaveTextContent('so the clip ends early');
    expect(panel).toHaveTextContent('The whole camera view.');
    await user.click(within(panel).getByRole('button', { name: 'Dismiss' }));
    expect(onDecide).toHaveBeenCalledWith('dismissed');
  });

  it('offers no decision to someone who does not make it', async () => {
    renderClip({ metadata: CLIP, canDecide: false });
    await userEvent.setup().click(screen.getByRole('button', { name: 'Watch clip' }));
    const panel = await screen.findByRole('group', { name: 'Clip of the flagged moment' });
    expect(within(panel).queryByRole('button', { name: 'Confirm' })).not.toBeInTheDocument();
  });

  it('says plainly when there is no clip, or it is not this viewer’s to watch', async () => {
    renderClip({ metadata: new ApiError(404, 'clip_not_found', 'No clip was recorded for this flag.') });
    await userEvent.setup().click(screen.getByRole('button', { name: 'Watch clip' }));
    expect(await screen.findByText('No clip was recorded for this flag.')).toBeInTheDocument();
  });

  it('shows a withheld clip as withheld, and never fetches its video', async () => {
    renderClip({ metadata: { ...CLIP, can_watch: false } });
    await userEvent.setup().click(screen.getByRole('button', { name: 'Watch clip' }));
    expect(await screen.findByText(/own instructor and the university's directors/)).toBeInTheDocument();
    expect(globalThis.fetch).not.toHaveBeenCalled();
  });
});
