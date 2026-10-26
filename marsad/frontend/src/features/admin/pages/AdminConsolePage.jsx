import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Navigate } from 'react-router';

import { useAuth } from '../../../shared/auth/context.js';
import { Footer } from '../../../shared/components/Footer.jsx';
import { ThemeToggle } from '../../../shared/components/ThemeToggle.jsx';
import { ErrorMessage, SectionLabel, StatusPill } from '../../../shared/components/Pieces.jsx';
import {
  UNIVERSITIES_KEY,
  onboardUniversity,
  setUniversityActive,
  syncUniversity,
  useUniversities,
} from '../services/admin.service.js';

const when = (iso) => (iso ? new Date(iso).toLocaleString() : '—');

/**
 * Onboarding a university (spec §4.1): the admin registers a university that exists in the SIS
 * and sets the timezone its schedules are read in. Branding stays in the SIS.
 */
export default function AdminConsole() {
  const { status, request, signOut } = useAuth();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ sis_university_id: '', timezone: 'Asia/Beirut' });
  const [error, setError] = useState(null);

  const universities = useUniversities(status === 'admin');

  const refresh = () => queryClient.invalidateQueries({ queryKey: UNIVERSITIES_KEY });
  const onboard = useMutation({
    mutationFn: (body) => onboardUniversity(request, body),
    onSuccess: () => {
      setForm({ sis_university_id: '', timezone: form.timezone });
      setError(null);
      refresh();
    },
    onError: setError,
  });
  const sync = useMutation({
    mutationFn: (id) => syncUniversity(request, id),
    onSuccess: () => {
      setError(null);
      refresh();
    },
    onError: setError,
  });
  const setActive = useMutation({
    mutationFn: ({ id, is_active }) => setUniversityActive(request, id, is_active),
    onSuccess: refresh,
    onError: setError,
  });

  // Signing out (or arriving without a session) lands on the home page, which offers both logins.
  if (status !== 'admin') return <Navigate to="/" replace />;

  return (
    <div className="shell admin">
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
      <main className="content">
        <h1>Universities</h1>
        <ErrorMessage error={error} />
        <ErrorMessage error={universities.error} />

        {universities.data?.length > 0 && (
          <table className="data">
            <thead>
              <tr>
                <th>Name</th>
                <th>SIS id</th>
                <th>Timezone</th>
                <th>Status</th>
                <th>Last sync</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {universities.data.map((university) => (
                <tr key={university.id}>
                  <td>{university.name ?? <em>not synced yet</em>}</td>
                  <td>{university.sis_university_id}</td>
                  <td>{university.timezone}</td>
                  <td>
                    <StatusPill tone={university.is_active ? 'success' : 'neutral'}>
                      {university.is_active ? 'active' : 'inactive'}
                    </StatusPill>
                  </td>
                  <td>
                    {university.last_sync_status === 'failed' ? (
                      <span className="error">Failed: {university.last_sync_error}</span>
                    ) : (
                      when(university.last_synced_at)
                    )}
                  </td>
                  <td>
                    <button
                      type="button"
                      onClick={() => sync.mutate(university.id)}
                      disabled={sync.isPending}
                    >
                      Sync now
                    </button>{' '}
                    <button
                      type="button"
                      onClick={() =>
                        setActive.mutate({ id: university.id, is_active: !university.is_active })
                      }
                    >
                      {university.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        <SectionLabel>Onboard a university</SectionLabel>
        <form
          className="stack"
          aria-label="Onboard university"
          onSubmit={(event) => {
            event.preventDefault();
            onboard.mutate(form);
          }}
        >
          <label>
            SIS university id
            <input
              required
              value={form.sis_university_id}
              onChange={(e) => setForm({ ...form, sis_university_id: e.target.value })}
            />
          </label>
          <label>
            Timezone (IANA)
            <input
              required
              value={form.timezone}
              onChange={(e) => setForm({ ...form, timezone: e.target.value })}
            />
          </label>
          <button type="submit" className="primary" disabled={onboard.isPending}>
            Onboard and sync
          </button>
        </form>
        <p className="meta">
          The university&apos;s name and logo always come from the SIS; the timezone decides how
          its schedules are read.
        </p>
      </main>
      <Footer plain />
    </div>
  );
}
