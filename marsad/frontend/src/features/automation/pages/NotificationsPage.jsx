import { useMutation, useMutationState, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { NOTIFICATIONS_KEY } from '../../../shared/api/query-keys.js';
import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage, Loading, ScrollRegion, SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import {
  retryNotification,
  useNotificationChannels,
  useNotifications,
} from '../services/automation.service.js';

const RETRY_KEY = [...NOTIFICATIONS_KEY, 'retry'];

const LABEL = {
  absence_warning: 'Absence warning',
  drop_reminder: 'Drop reminder',
  exam_absence: 'Exam absence',
};

const when = (iso) => (iso ? new Date(iso).toLocaleString() : '—');

export default function Notifications() {
  const { me, request } = useAuth();
  const queryClient = useQueryClient();
  const [retryError, setRetryError] = useState(null);
  const [outcome, setOutcome] = useState('');
  const isTeaching = me?.role === 'instructor' || me?.role === 'director';

  const notifications = useNotifications(isTeaching);
  const channels = useNotificationChannels(isTeaching);

  const retrying = useMutationState({
    filters: { mutationKey: RETRY_KEY, status: 'pending' },
    select: (mutation) => mutation.state.variables,
  });
  const retry = useMutation({
    mutationKey: RETRY_KEY,
    mutationFn: (id) => retryNotification(request, id),
    onSuccess: (row) => {
      setRetryError(null);
      setOutcome(
        row.status === 'sent'
          ? `Sent again to ${row.recipient_address}.`
          : `Still not delivered: ${row.error}`,
      );
    },
    onError: (cause) => {
      setOutcome('');
      setRetryError(cause);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: NOTIFICATIONS_KEY }),
  });

  if (me && !isTeaching) {
    return (
      <div className="feature-page">
        <h1>Notifications</h1>
        <p className="notice">Notices you receive are sent to your email and WhatsApp directly.</p>
      </div>
    );
  }

  const unconfigured = (channels.data ?? []).filter((channel) => !channel.configured);
  const ready = new Set((channels.data ?? []).filter((c) => c.configured).map((c) => c.name));
  const rows = notifications.data ?? [];

  return (
    <div className="feature-page">
      <h1>Notifications</h1>
      <ErrorMessage error={notifications.error ?? channels.error} />

      {unconfigured.length > 0 && (
        <p role="alert" className="error">
          {unconfigured.map((channel) => `${channel.name} (${channel.missing})`).join(' and ')}{' '}
          {unconfigured.length === 1 ? 'is' : 'are'} not set up, so those messages are recorded as
          failed instead of being sent. Nothing is silently dropped, but nothing is delivered
          either.
        </p>
      )}

      <SectionLabel>Recent attempts</SectionLabel>
      <ErrorMessage error={retryError} />
      <p role="status" className="meta">
        {outcome}
      </p>
      {notifications.isLoading ? (
        <Loading shape="table">Loading notification attempts…</Loading>
      ) : rows.length === 0 ? (
        !notifications.error && <p className="notice">Nothing has been sent yet.</p>
      ) : (
        <ScrollRegion label="Notification attempts">
          <table className="data" aria-label="Notification attempts">
            <thead>
              <tr>
                <th scope="col">When</th>
                <th scope="col">Type</th>
                <th scope="col">Channel</th>
                <th scope="col">To</th>
                <th scope="col">Result</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td>{when(row.created_at)}</td>
                  <td>{LABEL[row.type] ?? row.type}</td>
                  <td>{row.channel}</td>
                  <td>{row.recipient_address ?? <em>no address on file</em>}</td>
                  <td>
                    <StatusPill
                      tone={
                        row.status === 'sent'
                          ? 'success'
                          : row.status === 'failed'
                            ? 'danger'
                            : 'warning'
                      }
                    >
                      {row.status}
                    </StatusPill>
                    {row.error && <div className="meta">{row.error}</div>}
                    {row.retryable && ready.has(row.channel) && (
                      <button
                        type="button"
                        disabled={retrying.includes(row.id)}
                        aria-label={`Retry ${LABEL[row.type] ?? row.type} by ${row.channel}${
                          row.recipient_address ? ` to ${row.recipient_address}` : ''
                        }`}
                        onClick={() => retry.mutate(row.id)}
                      >
                        {retrying.includes(row.id) ? 'Retrying…' : 'Retry'}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}
    </div>
  );
}
