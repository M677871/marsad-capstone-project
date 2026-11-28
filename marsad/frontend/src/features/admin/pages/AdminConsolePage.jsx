import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Navigate } from 'react-router';

import { useAuth } from '../../../shared/auth/context.js';
import { Footer } from '../../../shared/layout/Footer.jsx';
import { ThemeToggle } from '../../../shared/layout/ThemeToggle.jsx';
import { ConfirmAction } from '../../../shared/ui/ConfirmAction.jsx';
import { ErrorMessage, Loading, ScrollRegion, SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import {
  UNIVERSITIES_KEY,
  onboardUniversity,
  setUniversityActive,
  syncUniversity,
  useUniversities,
} from '../services/admin.service.js';

const when = (iso) => (iso ? new Date(iso).toLocaleString() : '—');

const COMMON_TIMEZONES = [
  'Asia/Beirut',
  'Asia/Dubai',
  'Asia/Riyadh',
  'Africa/Cairo',
  'Europe/London',
  'Europe/Paris',
  'America/New_York',
  'UTC',
];

export default function AdminConsole() {
  const { status, request, signOut } = useAuth();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ sis_university_id: '', timezone: 'Asia/Beirut' });
  const [rowError, setRowError] = useState(null);
  const [formError, setFormError] = useState(null);
  const [onboarded, setOnboarded] = useState(null);
  const [pendingDeactivation, setPendingDeactivation] = useState(null);

  const universities = useUniversities(status === 'admin');

  const refresh = () => queryClient.invalidateQueries({ queryKey: UNIVERSITIES_KEY });
  const onboard = useMutation({
    mutationFn: (body) => onboardUniversity(request, body),
    onSuccess: (result) => {
      setForm({ sis_university_id: '', timezone: form.timezone });
      setFormError(null);
      setOnboarded(result?.university?.name ?? result?.university?.sis_university_id ?? null);
      refresh();
    },
    onError: (error) => {
      setOnboarded(null);
      setFormError(error);
    },
  });
  const sync = useMutation({
    mutationFn: (id) => syncUniversity(request, id),
    onSuccess: () => {
      setRowError(null);
      refresh();
    },
    onError: setRowError,
  });
  const setActive = useMutation({
    mutationFn: ({ id, is_active }) => setUniversityActive(request, id, is_active),
    onSuccess: () => {
      setRowError(null);
      refresh();
    },
    onError: setRowError,
  });

  if (status !== 'admin') return <Navigate to="/" replace />;

  const rows = universities.data ?? [];
  const syncingId = sync.isPending ? sync.variables : null;
  const togglingId = setActive.isPending ? setActive.variables?.id : null;

  return (
    <div className="shell admin">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <header className="site-header">
        <div className="site-header-inner">
          <div className="brand">Mrsad · Platform administration</div>
          <div className="header-actions">
            <ThemeToggle />
            <button type="button" className="text-button" onClick={signOut}>
              Sign out
            </button>
          </div>
        </div>
      </header>
      <main id="main-content" className="content" tabIndex={-1}>
        <div className="page-intro">
          <h1>Universities</h1>
          <p className="meta">
            Universities that use Mrsad. Their people, courses and schedules are synced from each
            university&apos;s SIS.
          </p>
        </div>

        <section className="admin-section" aria-labelledby="universities-label">
          <SectionLabel>
            <span id="universities-label">
              Onboarded{rows.length > 0 ? ` · ${rows.length}` : ''}
            </span>
          </SectionLabel>
          <ErrorMessage error={universities.error} />
          <ErrorMessage error={rowError} />

          {universities.isLoading && <Loading shape="table">Loading universities…</Loading>}
          {!universities.isLoading && !universities.error && rows.length === 0 && (
            <p className="notice">No universities yet. Onboard the first one below.</p>
          )}

          {rows.length > 0 && (
            <ScrollRegion label="Onboarded universities">
              <table className="data">
                <thead>
                  <tr>
                    <th scope="col">Name</th>
                    <th scope="col">SIS id</th>
                    <th scope="col">Timezone</th>
                    <th scope="col">Status</th>
                    <th scope="col">Last sync</th>
                    <th scope="col">
                      <span className="visually-hidden">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((university) => {
                    const syncing = syncingId === university.id;
                    const toggling = togglingId === university.id;
                    return (
                      <tr key={university.id}>
                        <td>{university.name ?? <em className="meta">not synced yet</em>}</td>
                        <td className="mono">{university.sis_university_id}</td>
                        <td>{university.timezone}</td>
                        <td>
                          <StatusPill tone={university.is_active ? 'success' : 'neutral'}>
                            {university.is_active ? 'active' : 'inactive'}
                          </StatusPill>
                        </td>
                        <td>
                          {university.last_sync_status === 'failed' ? (
                            <div className="sync-failed">
                              <StatusPill tone="danger">failed</StatusPill>
                              <span className="meta">{university.last_sync_error}</span>
                            </div>
                          ) : (
                            when(university.last_synced_at)
                          )}
                        </td>
                        <td>
                          <div className="row-actions">
                            <button
                              type="button"
                              onClick={() => sync.mutate(university.id)}
                              disabled={syncing}
                              aria-busy={syncing}
                            >
                              {syncing ? 'Syncing…' : 'Sync now'}
                            </button>
                            <button
                              type="button"
                              className={university.is_active ? 'danger-outline' : undefined}
                              onClick={() => {
                                if (university.is_active) setPendingDeactivation(university);
                                else setActive.mutate({ id: university.id, is_active: true });
                              }}
                              disabled={toggling}
                            >
                              {university.is_active ? 'Deactivate' : 'Activate'}
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </ScrollRegion>
          )}
        </section>
        {pendingDeactivation && (
          <ConfirmAction
            title={`Deactivate ${pendingDeactivation.name ?? pendingDeactivation.sis_university_id}?`}
            action="Deactivate"
            onCancel={() => setPendingDeactivation(null)}
            onConfirm={() => {
              setActive.mutate({ id: pendingDeactivation.id, is_active: false });
              setPendingDeactivation(null);
            }}
          >
            Its users will lose access to Mrsad until the university is activated again.
          </ConfirmAction>
        )}

        <section className="admin-section card" aria-labelledby="onboard-label">
          <SectionLabel>
            <span id="onboard-label">Onboard a university</span>
          </SectionLabel>
          <p className="meta">
            The university&apos;s name and logo always come from the SIS; the timezone decides how
            its schedules are read.
          </p>
          <form
            className="stack onboard-form"
            aria-label="Onboard university"
            onSubmit={(event) => {
              event.preventDefault();
              setOnboarded(null);
              onboard.mutate({
                sis_university_id: form.sis_university_id.trim(),
                timezone: form.timezone.trim(),
              });
            }}
          >
            <div className="field field-wide">
              <label>
                SIS university id
                <input
                  required
                  className="mono"
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="e.g. 52bd6972-183b-4b3f-a7de-014a9e4375d8"
                  aria-describedby="sis-id-hint"
                  value={form.sis_university_id}
                  onChange={(e) => setForm({ ...form, sis_university_id: e.target.value })}
                />
              </label>
              <span id="sis-id-hint" className="field-hint">
                The id the SIS prints when the university is created.
              </span>
            </div>
            <div className="field">
              <label>
                Timezone (IANA)
                <input
                  required
                  list="timezone-options"
                  autoComplete="off"
                  aria-describedby="timezone-hint"
                  value={form.timezone}
                  onChange={(e) => setForm({ ...form, timezone: e.target.value })}
                />
              </label>
              <span id="timezone-hint" className="field-hint">
                For example Asia/Beirut.
              </span>
            </div>
            <datalist id="timezone-options">
              {COMMON_TIMEZONES.map((zone) => (
                <option key={zone} value={zone} />
              ))}
            </datalist>
            <button
              type="submit"
              className="primary"
              disabled={onboard.isPending}
              aria-busy={onboard.isPending}
            >
              {onboard.isPending ? 'Onboarding…' : 'Onboard and sync'}
            </button>
          </form>
          <ErrorMessage error={formError} />
          {onboarded && (
            <p role="status" className="success">
              {onboarded} is onboarded and synced.
            </p>
          )}
        </section>
      </main>
      <Footer plain />
    </div>
  );
}
