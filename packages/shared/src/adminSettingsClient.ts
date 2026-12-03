import { apiRequest, getAccessToken } from './apiClient';
import {
  AdminBackupItem,
  AdminDataCopyItem,
  AdminReportPreviewResponse,
  AdminReportRecordItem,
  AdminReportType,
  AdminSettingChangeItem,
  AdminSettingsOverview,
  AdminSettingsSectionId,
  AdminSettingsUserItem,
  AdminSettingValue,
  AdminUserChangeItem,
  BackupTargetInfo,
  ChatHistoryMetadataItem,
  ChatUnmaskedConversationResponse,
  ChatUnmaskStepUpResponse,
  CopyTargetInfo,
  MaskedLogLineItem,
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

export async function fetchAdminReportsHistory(
  reportType?: AdminReportType,
  page = 1,
  pageSize = 20
): Promise<PaginatedResult<AdminReportRecordItem>> {
  const params = new URLSearchParams();
  if (reportType) params.set('report_type', reportType);
  params.set('page', String(page));
  params.set('page_size', String(pageSize));
  const res = await apiRequest<PaginatedResult<AdminReportRecordItem> | AdminReportRecordItem[]>(
    `/api/v1/admin/settings/reports/history?${params.toString()}`
  );
  return normalizeUserPage(res, page, pageSize);
}

export async function generateAdminReportPreview(
  reportType: AdminReportType,
  filters: Record<string, string>,
  stepupToken: string
): Promise<AdminReportPreviewResponse> {
  return apiRequest<AdminReportPreviewResponse>('/api/v1/admin/settings/reports/generate', {
    method: 'POST',
    headers: { 'X-Logs-Stepup-Token': stepupToken },
    body: JSON.stringify({ report_type: reportType, filters }),
  });
}

export async function downloadAdminReportFile(
  reportType: AdminReportType,
  format: 'csv' | 'pdf',
  filters: Record<string, string>,
  stepupToken: string
): Promise<{ blob: Blob; filename: string }> {
  const baseUrl =
    (typeof import.meta !== 'undefined' &&
      (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE_URL) ||
    'http://127.0.0.1:8000';
  const params = new URLSearchParams();
  params.set('report_type', reportType);
  params.set('format', format);
  for (const [k, v] of Object.entries(filters)) {
    if (v && v.trim()) params.set(k, v.trim());
  }
  const headers = new Headers({ 'X-Logs-Stepup-Token': stepupToken });
  const tok = getAccessToken();
  if (tok) headers.set('Authorization', `Bearer ${tok}`);

  const res = await fetch(`${baseUrl}/api/v1/admin/settings/reports/export?${params.toString()}`, {
    method: 'GET',
    headers,
  });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const errJson = (await res.json()) as { error?: { message?: string } };
      if (errJson?.error?.message) message = errJson.error.message;
    } catch {
      // ignore JSON parse failure
    }
    throw new Error(message);
  }
  const cd = res.headers.get('Content-Disposition') || '';
  const match = /filename="([^"]+)"/.exec(cd);
  const filename = match ? match[1] : `masked-${reportType}.${format}`;
  return { blob: await res.blob(), filename };
}

export async function fetchBackupTargets(): Promise<BackupTargetInfo[]> {
  const res = await apiRequest<BackupTargetInfo[]>('/api/v1/admin/settings/backup/targets');
  return Array.isArray(res) ? res : [];
}

export async function fetchBackupHistory(
  page = 1,
  pageSize = 20
): Promise<PaginatedResult<AdminBackupItem>> {
  const res = await apiRequest<PaginatedResult<AdminBackupItem> | AdminBackupItem[]>(
    `/api/v1/admin/settings/backup/history?page=${page}&page_size=${pageSize}`
  );
  return normalizeUserPage(res, page, pageSize);
}

export async function runEncryptedBackup(
  targetName: string,
  notes: string | undefined,
  stepupToken: string
): Promise<AdminBackupItem> {
  return apiRequest<AdminBackupItem>('/api/v1/admin/settings/backup/run', {
    method: 'POST',
    headers: { 'X-Logs-Stepup-Token': stepupToken },
    body: JSON.stringify({ target_name: targetName, encrypt: true, notes: notes || undefined }),
  });
}

export async function fetchCopyTargets(
  resourceType: 'database' | 'logs'
): Promise<CopyTargetInfo[]> {
  const res = await apiRequest<CopyTargetInfo[]>(
    `/api/v1/admin/settings/copy/targets?resource_type=${encodeURIComponent(resourceType)}`
  );
  return Array.isArray(res) ? res : [];
}

export async function fetchCopyHistory(
  resourceType: 'database' | 'logs',
  page = 1,
  pageSize = 20
): Promise<PaginatedResult<AdminDataCopyItem>> {
  const res = await apiRequest<PaginatedResult<AdminDataCopyItem> | AdminDataCopyItem[]>(
    `/api/v1/admin/settings/copy/history?resource_type=${encodeURIComponent(resourceType)}&page=${page}&page_size=${pageSize}`
  );
  return normalizeUserPage(res, page, pageSize);
}

export async function executeDataCopyOrMove(
  resourceType: 'database' | 'logs',
  action: 'copy' | 'move',
  targetName: string,
  stepupToken: string
): Promise<AdminDataCopyItem> {
  return apiRequest<AdminDataCopyItem>('/api/v1/admin/settings/copy/execute', {
    method: 'POST',
    headers: { 'X-Logs-Stepup-Token': stepupToken },
    body: JSON.stringify({ resource_type: resourceType, action, target_name: targetName }),
  });
}

export async function fetchMaskedLogView(
  filters: { level?: string; search?: string; page?: number; page_size?: number },
  stepupToken: string
): Promise<PaginatedResult<MaskedLogLineItem>> {
  const params = new URLSearchParams();
  if (filters.level) params.set('level', filters.level);
  if (filters.search) params.set('search', filters.search);
  const page = filters.page ?? 1;
  const pageSize = filters.page_size ?? 10;
  params.set('page', String(page));
  params.set('page_size', String(pageSize));
  const res = await apiRequest<PaginatedResult<MaskedLogLineItem> | MaskedLogLineItem[]>(
    `/api/v1/admin/settings/logs/view?${params.toString()}`,
    { headers: { 'X-Logs-Stepup-Token': stepupToken } }
  );
  return normalizeUserPage(res, page, pageSize);
}

export async function fetchChatHistoryMetadata(
  filters: { channel?: string; status?: string; page?: number; page_size?: number } = {}
): Promise<PaginatedResult<ChatHistoryMetadataItem>> {
  const params = new URLSearchParams();
  if (filters.channel) params.set('channel', filters.channel);
  if (filters.status) params.set('status', filters.status);
  const page = filters.page ?? 1;
  const pageSize = filters.page_size ?? 15;
  params.set('page', String(page));
  params.set('page_size', String(pageSize));
  const res = await apiRequest<PaginatedResult<ChatHistoryMetadataItem> | ChatHistoryMetadataItem[]>(
    `/api/v1/admin/settings/chat-history?${params.toString()}`
  );
  return normalizeUserPage(res, page, pageSize);
}

export async function stepUpChatHistoryUnmask(
  mfaCode: string,
  reason: string
): Promise<ChatUnmaskStepUpResponse> {
  return apiRequest<ChatUnmaskStepUpResponse>('/api/v1/admin/settings/chat-history/step-up', {
    method: 'POST',
    headers: { 'X-MFA-Code': mfaCode },
    body: JSON.stringify({ mfa_code: mfaCode, reason }),
  });
}

export async function viewUnmaskedChatHistory(
  conversationId: string,
  reason: string,
  chatUnmaskToken: string
): Promise<ChatUnmaskedConversationResponse> {
  return apiRequest<ChatUnmaskedConversationResponse>(
    `/api/v1/admin/settings/chat-history/${encodeURIComponent(conversationId)}/unmask`,
    {
      method: 'POST',
      headers: { 'X-Chat-Unmask-Token': chatUnmaskToken },
      body: JSON.stringify({ reason }),
    }
  );
}
