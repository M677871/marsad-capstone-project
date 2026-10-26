import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage, SectionLabel, StatusPill } from '../../../shared/components/Pieces.jsx';
import { useNotificationChannels, useNotifications } from '../services/automation.service.js';

const LABEL = {
  absence_warning: 'Absence warning',
  drop_reminder: 'Drop reminder',
  exam_absence: 'Exam absence',
};

const when = (iso) => (iso ? new Date(iso).toLocaleString() : '—');

/**
 * Every notification attempt, including the ones that failed (plan §9.5).
 *
 * The failures are the reason this page exists. A warning letter that was never delivered looks
 * exactly like one that was, unless somewhere says so plainly — so an unconfigured channel and a
 * refused message both appear here with the reason, and nothing is ever shown as sent when it
 * was not.
 */
export default function Notifications() {
  const { me } = useAuth();
  const isTeaching = me?.role === 'instructor' || me?.role === 'director';

  const notifications = useNotifications(isTeaching);
  const channels = useNotificationChannels(isTeaching);

  if (me && !isTeaching) {
    return (
      <main className="content">
        <h1>Notifications</h1>
        <p>Notices you receive are sent to your email and WhatsApp directly.</p>
      </main>
    );
  }

  const unconfigured = (channels.data ?? []).filter((channel) => !channel.configured);
  const rows = notifications.data ?? [];

  return (
    <main className="content">
      <h1>Notifications</h1>
      <ErrorMessage error={notifications.error} />

      {unconfigured.length > 0 && (
        <p role="alert" className="error">
          {unconfigured.map((channel) => `${channel.name} (${channel.missing})`).join(' and ')}{' '}
          {unconfigured.length === 1 ? 'is' : 'are'} not set up, so those messages are recorded as
          failed instead of being sent. Nothing is silently dropped, but nothing is delivered
          either.
        </p>
      )}

      <SectionLabel>Recent attempts</SectionLabel>
      {rows.length === 0 ? (
        <p className="meta">Nothing has been sent yet.</p>
      ) : (
        <table className="data" aria-label="Notification attempts">
          <thead>
            <tr>
              <th>When</th>
              <th>Type</th>
              <th>Channel</th>
              <th>To</th>
              <th>Result</th>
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
      )}
    </main>
  );
}
