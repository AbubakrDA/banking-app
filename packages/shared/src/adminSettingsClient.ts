import { apiRequest } from './apiClient';
import {
  AdminSettingChangeItem,
  AdminSettingsOverview,
  AdminSettingsSectionId,
  AdminSettingsUserItem,
  AdminSettingValue,
  AdminUserChangeItem,
  PaginatedResult,
} from './types';

export interface ProposeSettingChangeInput {
  section: AdminSettingsSectionId;
  setting_key: string;
  new_value: AdminSettingValue;
  reason?: string;
}

export async function fetchAdminSettingsOverview(
  section?: AdminSettingsSectionId
): Promise<AdminSettingsOverview> {
  const qs = section ? `?section=${encodeURIComponent(section)}` : '';
  return apiRequest<AdminSettingsOverview>(`/api/v1/admin/settings${qs}`);
}

export async function fetchAdminSettingChanges(
  filters: { status?: string; section?: AdminSettingsSectionId; page?: number; page_size?: number } = {}
): Promise<PaginatedResult<AdminSettingChangeItem>> {
  const params = new URLSearchParams();
  if (filters.status) params.set('status', filters.status);
  if (filters.section) params.set('section', filters.section);
  params.set('page', String(filters.page ?? 1));
  params.set('page_size', String(filters.page_size ?? 20));
  const res = await apiRequest<PaginatedResult<AdminSettingChangeItem> | AdminSettingChangeItem[]>(
    `/api/v1/admin/settings/changes?${params.toString()}`
  );
  if (Array.isArray(res)) {
    return { items: res, total: res.length, page: filters.page ?? 1, page_size: filters.page_size ?? 20 };
  }
  if (res && Array.isArray(res.items)) {
    return res;
  }
  return { items: [], total: 0, page: filters.page ?? 1, page_size: filters.page_size ?? 20 };
}

export async function proposeAdminSettingChange(
  payload: ProposeSettingChangeInput,
  stepupToken: string
): Promise<AdminSettingChangeItem> {
  return apiRequest<AdminSettingChangeItem>('/api/v1/admin/settings/changes', {
    method: 'POST',
    headers: { 'X-Logs-Stepup-Token': stepupToken },
    body: JSON.stringify(payload),
  });
}

export async function decideAdminSettingChange(
  changeId: string,
  decision: 'approve' | 'reject',
  stepupToken: string,
  reason?: string
): Promise<AdminSettingChangeItem> {
  return apiRequest<AdminSettingChangeItem>(`/api/v1/admin/settings/changes/${changeId}/${decision}`, {
    method: 'POST',
    headers: { 'X-Logs-Stepup-Token': stepupToken },
    body: JSON.stringify({ reason: reason || undefined }),
  });
}

function normalizeUserPage<T>(
  res: PaginatedResult<T> | T[] | null | undefined,
  page: number,
  pageSize: number
): PaginatedResult<T> {
  if (Array.isArray(res)) {
    return { items: res, total: res.length, page, page_size: pageSize };
  }
  if (res && Array.isArray(res.items)) {
    return res;
  }
  return { items: [], total: 0, page, page_size: pageSize };
}

export async function fetchAdminSettingsUsers(
  page = 1,
  pageSize = 20
): Promise<PaginatedResult<AdminSettingsUserItem>> {
  const res = await apiRequest<PaginatedResult<AdminSettingsUserItem> | AdminSettingsUserItem[]>(
    `/api/v1/admin/settings/users?page=${page}&page_size=${pageSize}`
  );
  return normalizeUserPage(res, page, pageSize);
}

export async function fetchAdminUserChanges(
  filters: { status?: string; page?: number; page_size?: number } = {}
): Promise<PaginatedResult<AdminUserChangeItem>> {
  const params = new URLSearchParams();
  if (filters.status) params.set('status', filters.status);
  const page = filters.page ?? 1;
  const pageSize = filters.page_size ?? 20;
  params.set('page', String(page));
  params.set('page_size', String(pageSize));
  const res = await apiRequest<PaginatedResult<AdminUserChangeItem> | AdminUserChangeItem[]>(
    `/api/v1/admin/settings/users/changes?${params.toString()}`
  );
  return normalizeUserPage(res, page, pageSize);
}

export async function proposeAdminUserChange(
  payload: {
    target_user_id: string;
    action_type: 'role_change' | 'disable' | 'enable';
    new_role?: string;
    reason?: string;
  },
  stepupToken: string
): Promise<AdminUserChangeItem> {
  return apiRequest<AdminUserChangeItem>('/api/v1/admin/settings/users/changes', {
    method: 'POST',
    headers: { 'X-Logs-Stepup-Token': stepupToken },
    body: JSON.stringify(payload),
  });
}

export async function decideAdminUserChange(
  changeId: string,
  decision: 'approve' | 'reject',
  stepupToken: string,
  reason?: string
): Promise<AdminUserChangeItem> {
  return apiRequest<AdminUserChangeItem>(`/api/v1/admin/settings/users/changes/${changeId}/${decision}`, {
    method: 'POST',
    headers: { 'X-Logs-Stepup-Token': stepupToken },
    body: JSON.stringify({ reason: reason || undefined }),
  });
}
