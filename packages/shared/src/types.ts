export type Language = 'en' | 'ar';

export type DeploymentMode = 'docker' | 'native' | 'cloud';

export interface OrganizationSettingsData {
  tenant_id: string;
  company_name: string;
  deployment_mode: DeploymentMode;
  cloud_notice?: string | null;
}

export type UserRole =
  | 'customer'
  | 'employee'
  | 'risk_officer'
  | 'admin'
  | 'hr'
  | 'marketing';

export interface BankAccount {
  id: string;
  customer_id: string;
  account_number_masked: string;
  account_type: string;
  currency: string;
  balance_minor: number;
  status: string;
  created_at: string;
}

export interface BankTransaction {
  id: string;
  account_id: string;
  customer_id: string;
  tx_type: string;
  amount_minor: number;
  currency: string;
  description: string;
  counterparty_masked?: string | null;
  occurred_at: string;
}

export interface BankTransfer {
  id: string;
  from_account_id: string;
  to_account_id: string;
  customer_id: string;
  requested_by_user_id: string;
  amount_minor: number;
  currency: string;
  reference?: string | null;
  status: string;
  risk_score: number;
  idempotency_key?: string | null;
  is_cross_border: boolean;
  created_at: string;
}

export interface BankCard {
  id: string;
  account_id: string;
  customer_id: string;
  card_last4: string;
  card_type: string;
  status: 'active' | 'blocked';
  created_at: string;
}

export interface CustomerMasked {
  id: string;
  name: string;
  email_masked?: string | null;
  national_id_masked: string;
  tier: string;
}

export interface RiskAlert {
  id: string;
  customer_id: string;
  account_id?: string | null;
  transfer_id?: string | null;
  severity: string;
  risk_score: number;
  summary: string;
  status: string;
  created_at: string;
}

export interface PolicyDocument {
  id: string;
  title: string;
  filename: string;
  status: 'pending' | 'approved' | 'rejected';
  uploaded_by_user_id: string;
  page_count: number;
  created_at: string;
}

export interface AuditEntry {
  id: string;
  actor_id: string;
  actor_role: string;
  event_type: string;
  target_resource: string;
  status: string;
  prev_hash?: string | null;
  event_hash: string;
  created_at: string;
}

export interface ChatResponse {
  reply: string;
  language: string;
  intent: string;
  citations: Array<{
    policy_id: string;
    title: string;
    page_number: number;
    snippet: string;
  }>;
  blocked: boolean;
  tool_used?: string | null;
}

export interface ApiEnvelope<T> {
  success: boolean;
  data?: T;
  error?: {
    code: string;
    message: string;
  } | null;
}

export interface PaginatedResult<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface AuditChainVerifyData {
  valid: boolean;
  checked_count: number;
  broken_at_id?: string | null;
}

export interface AdminAuditLogItem {
  id: string;
  tenant_id: string;
  actor_id: string;
  actor_role: string;
  event_type: string;
  target_resource: string;
  status: string;
  details?: Record<string, unknown> | null;
  prev_hash?: string | null;
  event_hash: string;
  chain_seq: number;
  created_at: string;
}

export interface TransferTrackingItem {
  id: string;
  from_account_masked: string;
  to_account_masked: string;
  amount_minor: number;
  currency: string;
  status: string;
  blocking_check?: string | null;
  risk_score: number;
  is_cross_border: boolean;
  reference_redacted?: string | null;
  created_at: string;
}

export interface AgentActivityItem {
  id: string;
  step_name: string;
  caller_agent: string;
  tool_name: string;
  actor_id: string;
  requested_by_role?: string | null;
  risk_level: string;
  status: string;
  duration_ms: number;
  error_summary?: string | null;
  created_at: string;
}

export interface LimitChangeItem {
  id: string;
  actor_id: string;
  actor_role: string;
  event_type: string;
  target_resource: string;
  status: string;
  details?: Record<string, unknown> | null;
  created_at: string;
}

export type AdminSettingsSectionId =
  | 'users'
  | 'database'
  | 'deployment'
  | 'backup'
  | 'logs'
  | 'chat_history'
  | 'reports';

export type AdminSettingValue = boolean | number | string;

export interface AdminSettingItem {
  section: AdminSettingsSectionId;
  setting_key: string;
  value: AdminSettingValue;
  default_value: AdminSettingValue;
  value_type: 'int' | 'bool' | 'enum';
  allowed_values?: string[] | null;
  min_value?: number | null;
  max_value?: number | null;
  description_en: string;
  description_ar: string;
  is_default: boolean;
  updated_by_user_id?: string | null;
  approved_by_user_id?: string | null;
  updated_at?: string | null;
}

export interface AdminSettingChangeItem {
  id: string;
  section: AdminSettingsSectionId;
  setting_key: string;
  old_value: AdminSettingValue;
  new_value: AdminSettingValue;
  status: 'pending_approval' | 'approved' | 'rejected' | string;
  reason?: string | null;
  requested_by_user_id: string;
  requested_by_role: string;
  approved_by_user_id?: string | null;
  decision_reason?: string | null;
  decided_at?: string | null;
  created_at: string;
}

export interface AdminSettingsOverview {
  sections: AdminSettingsSectionId[];
  items: AdminSettingItem[];
  deployment_mode: string;
  cloud_notice?: string | null;
}

export interface AdminSettingsUserItem {
  id: string;
  email_masked: string;
  role: UserRole | string;
  status: 'active' | 'disabled';
  is_active: boolean;
  last_login_at?: string | null;
  created_at: string;
}

export interface AdminUserChangeItem {
  id: string;
  target_user_id: string;
  target_email_masked: string;
  action_type: 'role_change' | 'disable' | 'enable' | string;
  old_role: string;
  new_role: string;
  old_is_active: boolean;
  new_is_active: boolean;
  status: 'pending_approval' | 'approved' | 'rejected' | string;
  reason?: string | null;
  requested_by_user_id: string;
  requested_by_role: string;
  approved_by_user_id?: string | null;
  decision_reason?: string | null;
  decided_at?: string | null;
  created_at: string;
}

export type AdminReportType = 'users' | 'transactions' | 'chat_history' | 'logs';

export interface AdminReportRecordItem {
  id: string;
  report_type: AdminReportType | string;
  export_format: 'json' | 'csv' | 'pdf' | string;
  generated_by_user_id: string;
  generated_by_role: string;
  filters: Record<string, unknown>;
  row_count: number;
  generated_at: string;
}

export interface AdminReportPreviewResponse {
  report: AdminReportRecordItem;
  columns: string[];
  rows: Array<Record<string, unknown>>;
}

export interface BackupTargetInfo {
  name: string;
  description: string;
  encryption_required: boolean;
}

export interface AdminBackupItem {
  id: string;
  target_name: string;
  status: string;
  restore_status: string;
  is_encrypted: boolean;
  encryption_algorithm: string;
  size_bytes: number;
  sha256_checksum: string;
  tables_validated: number;
  records_validated: number;
  checksum_verified: boolean;
  drill_notes?: string | null;
  created_by_user_id?: string | null;
  expires_at?: string | null;
  completed_at?: string | null;
  created_at: string;
}

export interface CopyTargetInfo {
  name: string;
  resource_type: 'database' | 'logs' | string;
  description: string;
  encrypted_required: boolean;
}

export interface AdminDataCopyItem {
  id: string;
  resource_type: 'database' | 'logs' | string;
  action: 'copy' | 'move' | string;
  target_name: string;
  status: string;
  is_encrypted: boolean;
  size_bytes: number;
  sha256_checksum: string;
  row_count: number;
  requested_by_user_id: string;
  created_at: string;
}

export interface MaskedLogLineItem {
  line_number: number;
  source: string;
  level: string;
  event: string;
  actor_id: string;
  actor_role: string;
  status: string;
  message_masked: string;
  timestamp: string;
}

export interface ChatHistoryMetadataItem {
  conversation_id: string;
  customer_id: string;
  channel: string;
  status: string;
  message_count: number;
  flagged_count: number;
  first_message_at?: string | null;
  last_message_at?: string | null;
  created_at: string;
}

export interface ChatUnmaskStepUpResponse {
  chat_stepup_token: string;
  stated_reason: string;
  expires_in_seconds: number;
}

export interface ChatUnmaskedConversationResponse {
  conversation_id: string;
  channel: string;
  status: string;
  stated_reason: string;
  viewed_by_user_id: string;
  viewed_at: string;
  messages: Array<{
    id: string;
    sender_type: string;
    content: string;
    is_flagged: boolean;
    created_at: string;
  }>;
}
