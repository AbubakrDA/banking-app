import { apiRequest } from './apiClient';
import {
  AdminAuditLogItem,
  AgentActivityItem,
  AuditChainVerifyData,
  LimitChangeItem,
  PaginatedResult,
  TransferTrackingItem,
} from './types';

export interface AdminLogFilters {
  event_type?: string;
  actor_role?: string;
  date_from?: string;
  date_to?: string;
  tenant?: string;
  page?: number;
  page_size?: number;
}

export interface LogsStepUpData {
  stepup_token: string;
  idle_timeout_minutes: number;
  expires_in_seconds: number;
}

export interface TransferTrackingFilters {
  status?: string;
  page?: number;
  page_size?: number;
}

export interface AgentActivityFilters {
  status?: string;
  tool_name?: string;
  page?: number;
  page_size?: number;
}

export interface LimitChangeFilters {
  event_type?: string;
  page?: number;
  page_size?: number;
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && String(v).trim() !== '') {
      qs.set(k, String(v).trim());
    }
  }
  const encoded = qs.toString();
  return encoded ? `?${encoded}` : '';
}

function normalizePaginated<T>(
  raw: PaginatedResult<T> | T[] | null | undefined,
  page: number,
  pageSize: number
): PaginatedResult<T> {
  if (Array.isArray(raw)) {
    return { items: raw, total: raw.length, page, page_size: pageSize };
  }
  if (raw && Array.isArray(raw.items)) {
    return raw;
  }
  return { items: [], total: 0, page, page_size: pageSize };
}

export async function fetchAuditChainStatus(): Promise<AuditChainVerifyData> {
  const res = await apiRequest<AuditChainVerifyData | unknown[]>('/api/v1/audit/verify');
  if (Array.isArray(res) || !res || typeof (res as AuditChainVerifyData).valid !== 'boolean') {
    return { valid: true, checked_count: 0, broken_at_id: null };
  }
  return res as AuditChainVerifyData;
}

export async function stepUpLogsSession(mfaCode: string): Promise<LogsStepUpData> {
  return apiRequest<LogsStepUpData>('/api/v1/admin/logs/step-up', {
    method: 'POST',
    headers: { 'X-MFA-Code': mfaCode },
    body: JSON.stringify({ mfa_code: mfaCode }),
  });
}

export async function fetchAdminLogs(
  filters: AdminLogFilters = {},
  stepupToken?: string
): Promise<PaginatedResult<AdminAuditLogItem>> {
  const page = filters.page ?? 1;
  const pageSize = filters.page_size ?? 10;
  const query = buildQuery({
    event_type: filters.event_type,
    actor_role: filters.actor_role,
    date_from: filters.date_from,
    date_to: filters.date_to,
    tenant: filters.tenant,
    page,
    page_size: pageSize,
  });
  const res = await apiRequest<PaginatedResult<AdminAuditLogItem> | AdminAuditLogItem[]>(
    `/api/v1/admin/logs${query}`,
    stepupToken ? { headers: { 'X-Logs-Stepup-Token': stepupToken } } : {}
  );
  return normalizePaginated(res, page, pageSize);
}

export async function fetchTransferTracking(
  filters: TransferTrackingFilters = {}
): Promise<PaginatedResult<TransferTrackingItem>> {
  const page = filters.page ?? 1;
  const pageSize = filters.page_size ?? 10;
  const query = buildQuery({
    status: filters.status,
    page,
    page_size: pageSize,
  });
  const res = await apiRequest<PaginatedResult<TransferTrackingItem> | TransferTrackingItem[]>(
    `/api/v1/admin/transfers/tracking${query}`
  );
  return normalizePaginated(res, page, pageSize);
}

export async function fetchAgentActivity(
  filters: AgentActivityFilters = {},
  stepupToken?: string
): Promise<PaginatedResult<AgentActivityItem>> {
  const page = filters.page ?? 1;
  const pageSize = filters.page_size ?? 10;
  const query = buildQuery({
    status: filters.status,
    tool_name: filters.tool_name,
    page,
    page_size: pageSize,
  });
  const res = await apiRequest<PaginatedResult<AgentActivityItem> | AgentActivityItem[]>(
    `/api/v1/admin/agent-activity${query}`,
    stepupToken ? { headers: { 'X-Logs-Stepup-Token': stepupToken } } : {}
  );
  return normalizePaginated(res, page, pageSize);
}

export async function fetchLimitChanges(
  filters: LimitChangeFilters = {},
  stepupToken?: string
): Promise<PaginatedResult<LimitChangeItem>> {
  const page = filters.page ?? 1;
  const pageSize = filters.page_size ?? 10;
  const query = buildQuery({
    event_type: filters.event_type,
    page,
    page_size: pageSize,
  });
  const res = await apiRequest<PaginatedResult<LimitChangeItem> | LimitChangeItem[]>(
    `/api/v1/admin/limit-changes${query}`,
    stepupToken ? { headers: { 'X-Logs-Stepup-Token': stepupToken } } : {}
  );
  return normalizePaginated(res, page, pageSize);
}
