import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage, Loading, ScrollRegion, SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import { useNotificationChannels, useNotifications } from '../services/automation.service.js';

const LABEL = {
  absence_warning: 'Absence warning',
  drop_reminder: 'Drop reminder',
  exam_absence: 'Exam absence',
};

const when = (iso) => (iso ? new Date(iso).toLocaleString() : '—');

export default function Notifications() {
  const { me } = useAuth();
  const isTeaching = me?.role === 'instructor' || me?.role === 'director';

  const notifications = useNotifications(isTeaching);
  const channels = useNotificationChannels(isTeaching);

  if (me && !isTeaching) {
    return (
      <div className="feature-page">
        <h1>Notifications</h1>
        <p className="notice">Notices you receive are sent to your email and WhatsApp directly.</p>
      </div>
    );
  }

  const unconfigured = (channels.data ?? []).filter((channel) => !channel.configured);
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
