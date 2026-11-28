import { useQuery } from '@tanstack/react-query';

import { useAuth } from '../../../shared/auth/context.js';

export const UNIVERSITIES_KEY = ['admin', 'universities'];
export const MY_ACCOUNT_KEY = ['admin', 'account'];
export const ACCOUNTS_KEY = ['admin', 'accounts'];

export function useUniversities(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: UNIVERSITIES_KEY,
    queryFn: () => request('/api/admin/universities'),
    enabled,
  });
}

export const onboardUniversity = (request, body) =>
  request('/api/admin/universities', { method: 'POST', body });

export const syncUniversity = (request, id) =>
  request(`/api/admin/universities/${id}/sync`, { method: 'POST' });

export const setUniversityActive = (request, id, isActive) =>
  request(`/api/admin/universities/${id}`, { method: 'PATCH', body: { is_active: isActive } });

// Accounts (Settings). Every account may list them and add a partner; an account changes only
// itself, so there is no write here that names another account.

export function useMyAccount(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: MY_ACCOUNT_KEY,
    queryFn: () => request('/api/admin/account'),
    enabled,
  });
}

export function useAccounts(enabled) {
  const { request } = useAuth();
  return useQuery({
    queryKey: ACCOUNTS_KEY,
    queryFn: () => request('/api/admin/accounts'),
    enabled,
  });
}

export const addPartner = (request, body) =>
  request('/api/admin/accounts', { method: 'POST', body });

export const updateMyAccount = (request, body) =>
  request('/api/admin/account', { method: 'PATCH', body });

export const changeMyPassword = (request, body) =>
  request('/api/admin/account/password', { method: 'POST', body });
