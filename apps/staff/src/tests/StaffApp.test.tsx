import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import { App } from '../App';

describe('Staff Operations App', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    document.documentElement.dir = 'ltr';
  });

  it('refuses customer login on staff portal', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ success: true, data: { access_token: 'tok-cust', role: 'customer' } }),
      })
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'layla@bank.local' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'password123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Staff portal refuses customer credentials.')
    );
  });

  it('renders restricted policy-only view for HR role and never shows accounts or balances', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) => {
        if (url.endsWith('/api/v1/auth/login')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { access_token: 'tok-hr', role: 'hr' } }),
          });
        }
        if (url.endsWith('/api/v1/policies')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: [
                {
                  id: 'p1',
                  title: 'HR Conduct Policy',
                  filename: 'hr.pdf',
                  status: 'approved',
                  uploaded_by_user_id: 'admin_1',
                  page_count: 1,
                  created_at: '2026-01-01T00:00:00Z',
                },
              ],
            }),
          });
        }
        return Promise.resolve({ ok: false, status: 403, json: async () => ({ success: false }) });
      })
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'hr@bank.local' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'password123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() => expect(screen.getByLabelText('department-restricted-view')).toBeInTheDocument());
    expect(screen.getByText(/HR Conduct Policy/)).toBeInTheDocument();
    expect(screen.queryByLabelText('risk-alerts-section')).not.toBeInTheDocument();
  });

  it('renders risk officer alerts and requires written reason for customer search', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) => {
        if (url.endsWith('/api/v1/auth/login')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { access_token: 'tok-risk', role: 'risk_officer' } }),
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ success: true, data: [] }),
        });
      })
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'risk@bank.local' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'password123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() => expect(screen.getByText('No active risk alerts.')).toBeInTheDocument());
    expect(screen.getByText('How is this deployed?')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('radio', { name: /Cloud/i }));
    expect(screen.getByRole('status')).toHaveTextContent('Cloud deployment is not configured yet.');
    fireEvent.click(screen.getByRole('button', { name: 'Search Customers' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Written access reason is required.');
  });

  it('never calls GET /api/v1/audit and renders all four redacted admin tabs plus broken-chain alert and Arabic RTL', async () => {
    const calledUrls: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) => {
        calledUrls.push(url);
        if (url.endsWith('/api/v1/auth/login')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { access_token: 'tok-adm', role: 'admin' } }),
          });
        }
        if (url.endsWith('/api/v1/audit/verify')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { valid: false, checked_count: 14, broken_at_id: 'aud-broken-7' },
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/logs/step-up')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { stepup_token: 'stepup-tok-1', idle_timeout_minutes: 5, expires_in_seconds: 300 },
            }),
          });
        }
        if (url.includes('/api/v1/admin/logs')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    id: 'log-1',
                    tenant_id: 'tenant_enterprise_01',
                    actor_id: 'admin_1',
                    actor_role: 'admin',
                    event_type: 'TRANSFER_BLOCKED',
                    target_resource: 'account:[PII_ACCT_1]',
                    status: 'DENIED',
                    details: { masked: '****1042' },
                    prev_hash: '0000',
                    event_hash: 'abcd1234',
                    chain_seq: 1,
                    created_at: '2026-12-03T04:00:00Z',
                  },
                ],
                total: 1,
                page: 1,
                page_size: 10,
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/transfers/tracking')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    id: 'xfer-1',
                    from_account_masked: '****1042',
                    to_account_masked: '****2088',
                    amount_minor: 50000,
                    currency: 'EUR',
                    status: 'checks_failed',
                    blocking_check: 'daily_limit_exceeded',
                    risk_score: 70,
                    is_cross_border: false,
                    reference_redacted: 'Invoice [PII_ACCT_1]',
                    created_at: '2026-12-03T04:01:00Z',
                  },
                ],
                total: 1,
                page: 1,
                page_size: 10,
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/agent-activity')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    id: 'act-1',
                    step_name: 'tool_call',
                    caller_agent: 'accounts_agent',
                    tool_name: 'get_balances',
                    actor_id: 'cust_1',
                    requested_by_role: 'customer',
                    risk_level: 'LOW',
                    status: 'success',
                    duration_ms: 14.2,
                    error_summary: null,
                    created_at: '2026-12-03T04:02:00Z',
                  },
                ],
                total: 1,
                page: 1,
                page_size: 10,
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/limit-changes')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    id: 'lim-1',
                    actor_id: 'admin_1',
                    actor_role: 'admin',
                    event_type: 'LIMIT_REQUEST',
                    target_resource: 'limit:tenant',
                    status: 'SUCCESS',
                    details: { amount_minor: 250000, currency: 'USD' },
                    created_at: '2026-12-03T04:03:00Z',
                  },
                ],
                total: 1,
                page: 1,
                page_size: 10,
              },
            }),
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ success: true, data: [] }),
        });
      })
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'admin@bank.local' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'password123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() => expect(screen.getByText('Showing masked data')).toBeInTheDocument());
    expect(screen.getByLabelText('audit-chain-status-banner')).toHaveTextContent('Audit hash chain: Broken');
    expect(screen.getByLabelText('audit-chain-status-banner')).toHaveTextContent('Checked entries: 14');
    expect(screen.getByLabelText('audit-chain-status-banner')).toHaveTextContent('Broken at ID: aud-broken-7');
    expect(screen.getByLabelText('audit-chain-status-banner')).toHaveTextContent('Last verified:');

    // Complete MFA step-up before loading logs
    fireEvent.change(screen.getByLabelText(/MFA Verification Code/i), { target: { value: '123456' } });
    fireEvent.click(screen.getByRole('button', { name: 'Unlock Logs' }));

    await waitFor(() => expect(screen.getByText('TRANSFER_BLOCKED')).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: 'Show details' }));
    expect(screen.getByText(/abcd1234/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Transfers' }));
    await waitFor(() => expect(screen.getByText('daily_limit_exceeded')).toBeInTheDocument());
    expect(screen.getByText(/50000 EUR/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Agent activity' }));
    await waitFor(() => expect(screen.getByText('get_balances')).toBeInTheDocument());

    fireEvent.click(screen.getByRole('tab', { name: 'Limit changes' }));
    await waitFor(() => expect(screen.getByText('LIMIT_REQUEST')).toBeInTheDocument());

    // Switch to Arabic RTL and verify translated header & masked-data badge
    fireEvent.click(screen.getByRole('button', { name: 'العربية' }));
    expect(document.documentElement.dir).toBe('rtl');
    expect(screen.getByText('عرض البيانات المقنّعة')).toBeInTheDocument();
    expect(screen.getByText('السجلات والتتبع')).toBeInTheDocument();

    // Critical check: never call GET /api/v1/audit (only /api/v1/audit/verify is permitted)
    const forbiddenAuditCalls = calledUrls.filter(
      (u) => /\/api\/v1\/audit(\?|$)/.test(u)
    );
    expect(forbiddenAuditCalls).toEqual([]);
  });

    it('restricts risk officer to Transfers tab only', async () => {
    const calledUrls: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) => {
        calledUrls.push(url);
        if (url.endsWith('/api/v1/auth/login')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { access_token: 'tok-risk', role: 'risk_officer' } }),
          });
        }
        if (url.endsWith('/api/v1/audit/verify')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { valid: true, checked_count: 5, broken_at_id: null } }),
          });
        }
        if (url.includes('/api/v1/admin/')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { items: [], total: 0, page: 1, page_size: 10 } }),
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ success: true, data: [] }),
        });
      })
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'risk@bank.local' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'password123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() => expect(screen.getByRole('tab', { name: 'Transfers' })).toBeInTheDocument());
    expect(screen.queryByRole('tab', { name: 'Audit log' })).not.toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: 'Agent activity' })).not.toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: 'Limit changes' })).not.toBeInTheDocument();
    expect(calledUrls.some((u) => u.includes('/api/v1/admin/logs'))).toBe(false);
    expect(calledUrls.some((u) => u.includes('/api/v1/admin/agent-activity'))).toBe(false);
    expect(calledUrls.some((u) => u.includes('/api/v1/admin/limit-changes'))).toBe(false);
    expect(calledUrls.some((u) => /\/api\/v1\/audit(\?|$)/.test(u))).toBe(false);
    expect(screen.queryByLabelText('admin-settings-console')).not.toBeInTheDocument();
  });

  it('renders admin settings console with 7 sections, step-up unlock, maker-checker proposal, and Arabic RTL', async () => {
    const calledUrls: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        calledUrls.push(url);
        if (url.endsWith('/api/v1/auth/login')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { access_token: 'tok-adm', role: 'admin' } }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                sections: ['users', 'database', 'deployment', 'backup', 'logs', 'chat_history', 'reports'],
                deployment_mode: 'native',
                cloud_notice: null,
                items: [
                  {
                    section: 'deployment',
                    setting_key: 'deployment_mode',
                    value: 'native',
                    default_value: 'native',
                    value_type: 'enum',
                    allowed_values: ['cloud', 'docker', 'native'],
                    description_en: 'Active deployment topology',
                    description_ar: 'وضع التشغيل النشط',
                    is_default: true,
                  },
                ],
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/settings/changes') && init?.method === 'POST') {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                id: 'chg-1',
                section: 'deployment',
                setting_key: 'deployment_mode',
                old_value: 'native',
                new_value: 'cloud',
                status: 'pending_approval',
                requested_by_user_id: 'admin_user_01',
                requested_by_role: 'admin',
                created_at: '2026-12-03T07:00:00Z',
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/settings/changes')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { items: [], total: 0, page: 1, page_size: 20 },
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/logs/step-up')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { stepup_token: 'stepup-settings-tok', idle_timeout_minutes: 5, expires_in_seconds: 300 },
            }),
          });
        }
        if (url.endsWith('/api/v1/audit/verify')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { valid: true, checked_count: 1, broken_at_id: null } }),
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ success: true, data: [] }),
        });
      })
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'admin@bank.local' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'password123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() => expect(screen.getByLabelText('admin-settings-console')).toBeInTheDocument());
    for (const label of ['Users', 'Database', 'Deployment', 'Backup', 'Logs', 'Chat history', 'Reports']) {
      expect(screen.getByRole('tab', { name: label })).toBeInTheDocument();
    }

    // Step-up unlock for settings changes
    fireEvent.change(screen.getByLabelText(/Settings Step-Up Code/i), { target: { value: '654321' } });
    fireEvent.click(screen.getByRole('button', { name: 'Unlock Settings Changes' }));

    await waitFor(() =>
      expect(screen.getByText('Step-up session active for configuration changes.')).toBeInTheDocument()
    );

    fireEvent.change(screen.getByLabelText('deployment_mode-value'), { target: { value: 'cloud' } });
    fireEvent.click(screen.getByRole('button', { name: 'Propose change' }));

    await waitFor(() =>
      expect(calledUrls.some((u) => u.endsWith('/api/v1/admin/settings/changes'))).toBe(true)
    );

    fireEvent.click(screen.getByRole('button', { name: 'العربية' }));
    expect(document.documentElement.dir).toBe('rtl');
    expect(screen.getByText('لوحة إعدادات المسؤول')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'المستخدمون' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'سجل المحادثات' })).toBeInTheDocument();
  });

  it('renders Phase 2 Users directory with masked emails, role change, disable action, and Arabic RTL', async () => {
    const calledUrls: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        calledUrls.push(url);
        if (url.endsWith('/api/v1/auth/login')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { access_token: 'tok-adm', role: 'admin' } }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                sections: ['users', 'database', 'deployment', 'backup', 'logs', 'chat_history', 'reports'],
                deployment_mode: 'native',
                cloud_notice: null,
                items: [],
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/settings/users/changes') && init?.method === 'POST') {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                id: 'uchg-1',
                target_user_id: 'emp_1',
                target_email_masked: 'em***@example.com',
                action_type: 'role_change',
                old_role: 'employee',
                new_role: 'risk_officer',
                old_is_active: true,
                new_is_active: true,
                status: 'pending_approval',
                requested_by_user_id: 'admin_1',
                requested_by_role: 'admin',
                created_at: '2026-12-03T07:50:00Z',
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/settings/users/changes')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { items: [], total: 0, page: 1, page_size: 20 },
            }),
          });
        }
        if (url.includes('/api/v1/admin/settings/users')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    id: 'emp_1',
                    email_masked: 'em***@example.com',
                    role: 'employee',
                    status: 'active',
                    is_active: true,
                    last_login_at: '2026-12-03T06:15:00Z',
                    created_at: '2026-12-01T00:00:00Z',
                  },
                ],
                total: 1,
                page: 1,
                page_size: 50,
              },
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/logs/step-up')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { stepup_token: 'stepup-users-tok', idle_timeout_minutes: 5, expires_in_seconds: 300 },
            }),
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ success: true, data: [] }),
        });
      })
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'admin@example.com' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'password123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() => expect(screen.getByLabelText('admin-settings-console')).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Settings Step-Up Code/i), { target: { value: '654321' } });
    fireEvent.click(screen.getByRole('button', { name: 'Unlock Settings Changes' }));
    await waitFor(() =>
      expect(screen.getByText('Step-up session active for configuration changes.')).toBeInTheDocument()
    );

    fireEvent.click(screen.getByRole('tab', { name: 'Users' }));
    await waitFor(() => expect(screen.getByText('em***@example.com')).toBeInTheDocument());
    expect(screen.getByText('2026-12-03T06:15:00Z')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('user-role-emp_1'), { target: { value: 'risk_officer' } });
    fireEvent.click(screen.getByRole('button', { name: 'Propose role change' }));

    await waitFor(() =>
      expect(calledUrls.some((u) => u.endsWith('/api/v1/admin/settings/users/changes'))).toBe(true)
    );

    fireEvent.click(screen.getByRole('button', { name: 'العربية' }));
    expect(document.documentElement.dir).toBe('rtl');
    expect(screen.getByText('دليل المستخدمين (مقنّع)')).toBeInTheDocument();
  });

  it('renders Phase 3 Masked Reports tab with preview generation, CSV/PDF export actions, and Arabic RTL', async () => {
    const calledUrls: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        calledUrls.push(url);
        if (url.endsWith('/api/v1/auth/login')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { access_token: 'tok-adm', role: 'admin' } }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                sections: ['users', 'database', 'deployment', 'backup', 'logs', 'chat_history', 'reports'],
                deployment_mode: 'native',
                cloud_notice: null,
                items: [],
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/settings/reports/history')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { items: [], total: 0, page: 1, page_size: 15 },
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings/reports/generate') && init?.method === 'POST') {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                report: {
                  id: 'rep-1',
                  report_type: 'transactions',
                  export_format: 'json',
                  generated_by_user_id: 'admin_1',
                  generated_by_role: 'admin',
                  filters: { currency: 'USD' },
                  row_count: 1,
                  generated_at: '2026-12-03T08:00:00Z',
                },
                columns: ['transaction_id', 'account_masked', 'amount_minor', 'currency'],
                rows: [
                  {
                    transaction_id: 'tx_1',
                    account_masked: '****1042',
                    amount_minor: 12500,
                    currency: 'USD',
                  },
                ],
              },
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/logs/step-up')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { stepup_token: 'stepup-rep-tok', idle_timeout_minutes: 5, expires_in_seconds: 300 },
            }),
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ success: true, data: [] }),
        });
      })
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'admin@example.com' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'password123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() => expect(screen.getByLabelText('admin-settings-console')).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Settings Step-Up Code/i), { target: { value: '654321' } });
    fireEvent.click(screen.getByRole('button', { name: 'Unlock Settings Changes' }));
    await waitFor(() =>
      expect(screen.getByText('Step-up session active for configuration changes.')).toBeInTheDocument()
    );

    fireEvent.click(screen.getByRole('tab', { name: 'Reports' }));
    await waitFor(() => expect(screen.getByLabelText('admin-settings-reports-section')).toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Export CSV' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Export PDF' })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Report type'), { target: { value: 'transactions' } });
    fireEvent.change(screen.getByLabelText('Currency'), { target: { value: 'USD' } });
    fireEvent.click(screen.getByRole('button', { name: 'Generate Preview' }));

    await waitFor(() => expect(screen.getByText('****1042')).toBeInTheDocument());
    expect(calledUrls.some((u) => u.endsWith('/api/v1/admin/settings/reports/generate'))).toBe(true);

    fireEvent.click(screen.getByRole('button', { name: 'العربية' }));
    expect(document.documentElement.dir).toBe('rtl');
    expect(screen.getByText('التقارير المقنّعة من الخادم (CSV / PDF)')).toBeInTheDocument();
  });

  it('renders Phase 4 Backup and Restore section with configured targets, restore status, and Arabic RTL', async () => {
    const calledUrls: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        calledUrls.push(url);
        if (url.endsWith('/api/v1/auth/login')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { access_token: 'tok-adm', role: 'admin' } }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                sections: ['users', 'database', 'deployment', 'backup', 'logs', 'chat_history', 'reports'],
                deployment_mode: 'native',
                cloud_notice: null,
                items: [],
              },
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings/backup/targets')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: [{ name: 'local_primary', description: 'Configured target', encryption_required: true }],
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings/backup/run') && init?.method === 'POST') {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                id: 'bkp-1',
                target_name: 'local_primary',
                status: 'COMPLETED',
                restore_status: 'SUCCESS',
                is_encrypted: true,
                encryption_algorithm: 'FERNET-AES128-CBC-HMAC',
                size_bytes: 2048,
                sha256_checksum: 'abcdef1234567890',
                tables_validated: 18,
                records_validated: 42,
                checksum_verified: true,
                created_at: '2026-12-03T08:45:00Z',
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/settings/backup/history')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { items: [], total: 0, page: 1, page_size: 15 },
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/logs/step-up')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { stepup_token: 'stepup-bkp-tok', idle_timeout_minutes: 5, expires_in_seconds: 300 },
            }),
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ success: true, data: [] }),
        });
      })
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'admin@example.com' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'password123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() => expect(screen.getByLabelText('admin-settings-console')).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Settings Step-Up Code/i), { target: { value: '654321' } });
    fireEvent.click(screen.getByRole('button', { name: 'Unlock Settings Changes' }));
    await waitFor(() =>
      expect(screen.getByText('Step-up session active for configuration changes.')).toBeInTheDocument()
    );

    fireEvent.click(screen.getByRole('tab', { name: 'Backup' }));
    await waitFor(() => expect(screen.getByLabelText('admin-settings-backup-section')).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: 'Run Encrypted Backup & Restore Test' }));
    await waitFor(() =>
      expect(calledUrls.some((u) => u.endsWith('/api/v1/admin/settings/backup/run'))).toBe(true)
    );
    expect(screen.getByRole('status')).toHaveTextContent('COMPLETED (restore: SUCCESS)');

    fireEvent.click(screen.getByRole('button', { name: 'العربية' }));
    expect(document.documentElement.dir).toBe('rtl');
    expect(screen.getByText('النسخ الاحتياطي المشفر واختبار الاستعادة المؤقت')).toBeInTheDocument();
  });

  it('renders Phase 5 Copy Database and Copy Logs allow-listed targets, move guard, and Arabic RTL', async () => {
    const calledUrls: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        calledUrls.push(url);
        if (url.endsWith('/api/v1/auth/login')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { access_token: 'tok-adm', role: 'admin' } }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                sections: ['users', 'database', 'deployment', 'backup', 'logs', 'chat_history', 'reports'],
                deployment_mode: 'native',
                cloud_notice: null,
                items: [],
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/settings/copy/targets')) {
          const isDb = url.includes('resource_type=database');
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: [
                {
                  name: isDb ? 'dr_replica_staging' : 'siem_archive',
                  resource_type: isDb ? 'database' : 'logs',
                  description: 'Configured target',
                  encryption_required: true,
                },
              ],
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings/copy/execute') && init?.method === 'POST') {
          const body = JSON.parse(String(init.body || '{}')) as { resource_type: string; action: string; target_name: string };
          if (body.action === 'move') {
            return Promise.resolve({
              ok: false,
              status: 409,
              json: async () => ({
                success: false,
                error: { code: 'CONFLICT', message: 'Moving the live database is refused. See docs/RUNBOOK.md.' },
              }),
            });
          }
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                id: 'cp-1',
                resource_type: body.resource_type,
                action: 'copy',
                target_name: body.target_name,
                status: 'COMPLETED',
                is_encrypted: true,
                size_bytes: 1024,
                sha256_checksum: 'deadbeef123456',
                row_count: 15,
                requested_by_user_id: 'admin_1',
                created_at: '2026-12-03T09:10:00Z',
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/settings/copy/history')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { items: [], total: 0, page: 1, page_size: 15 },
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/logs/step-up')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { stepup_token: 'stepup-copy-tok', idle_timeout_minutes: 5, expires_in_seconds: 300 },
            }),
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ success: true, data: [] }),
        });
      })
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'admin@example.com' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'password123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() => expect(screen.getByLabelText('admin-settings-console')).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Settings Step-Up Code/i), { target: { value: '654321' } });
    fireEvent.click(screen.getByRole('button', { name: 'Unlock Settings Changes' }));
    await waitFor(() =>
      expect(screen.getByText('Step-up session active for configuration changes.')).toBeInTheDocument()
    );

    fireEvent.click(screen.getByRole('tab', { name: 'Database' }));
    await waitFor(() => expect(screen.getByLabelText('admin-settings-copy-database-section')).toBeInTheDocument());
    expect(screen.getByText(/docs\/RUNBOOK\.md/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Copy Database (Encrypted)' }));
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('database copy -> dr_replica_staging: COMPLETED')
    );

    fireEvent.click(screen.getByRole('tab', { name: 'Logs' }));
    await waitFor(() => expect(screen.getByLabelText('admin-settings-copy-logs-section')).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: 'Copy Logs (Encrypted)' }));
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('logs copy -> siem_archive: COMPLETED')
    );

    fireEvent.click(screen.getByRole('button', { name: 'العربية' }));
    expect(document.documentElement.dir).toBe('rtl');
    expect(screen.getByText('نسخ السجلات المشفر (الأهداف المعتمدة فقط)')).toBeInTheDocument();
  });

  it('renders Phase 6 Masked Log File View and Chat History metadata vs separate step-up + stated reason unmask', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string, init?: RequestInit) => {
        if (url.endsWith('/api/v1/auth/login')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({ success: true, data: { access_token: 'tok-adm', role: 'admin' } }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                sections: ['users', 'database', 'deployment', 'backup', 'logs', 'chat_history', 'reports'],
                deployment_mode: 'native',
                cloud_notice: null,
                items: [],
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/settings/logs/view')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    line_number: 1,
                    source: 'audit_log',
                    level: 'INFO',
                    event: 'TRANSFER_REVIEWED',
                    actor_id: 'admin_1',
                    actor_role: 'admin',
                    status: 'SUCCESS',
                    message_masked: 'event=TRANSFER_REVIEWED target=acct:[PII_ACCT_1]',
                    timestamp: '2026-12-03T09:30:00Z',
                  },
                ],
                total: 1,
                page: 1,
                page_size: 10,
              },
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings/chat-history/step-up') && init?.method === 'POST') {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                chat_stepup_token: 'chat-unmask-tok',
                stated_reason: 'Escalated fraud investigation case #99',
                expires_in_seconds: 180,
              },
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/settings/chat-history/conv_1/unmask') && init?.method === 'POST') {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                conversation_id: 'conv_1',
                channel: 'web',
                status: 'escalated',
                stated_reason: 'Escalated fraud investigation case #99',
                viewed_by_user_id: 'admin_1',
                viewed_at: '2026-12-03T09:31:00Z',
                messages: [
                  {
                    id: 'm1',
                    sender_type: 'customer',
                    content: 'Disputed wire transaction details',
                    is_flagged: true,
                    created_at: '2026-12-03T09:00:00Z',
                  },
                ],
              },
            }),
          });
        }
        if (url.includes('/api/v1/admin/settings/chat-history')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    conversation_id: 'conv_1',
                    customer_id: 'cust_1',
                    channel: 'web',
                    status: 'escalated',
                    message_count: 1,
                    flagged_count: 1,
                    first_message_at: '2026-12-03T09:00:00Z',
                    last_message_at: '2026-12-03T09:00:00Z',
                    created_at: '2026-12-03T09:00:00Z',
                  },
                ],
                total: 1,
                page: 1,
                page_size: 15,
              },
            }),
          });
        }
        if (url.endsWith('/api/v1/admin/logs/step-up')) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              success: true,
              data: { stepup_token: 'stepup-p6-tok', idle_timeout_minutes: 5, expires_in_seconds: 300 },
            }),
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ success: true, data: [] }),
        });
      })
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email/i), { target: { value: 'admin@example.com' } });
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: 'password123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));

    await waitFor(() => expect(screen.getByLabelText('admin-settings-console')).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Settings Step-Up Code/i), { target: { value: '654321' } });
    fireEvent.click(screen.getByRole('button', { name: 'Unlock Settings Changes' }));
    await waitFor(() =>
      expect(screen.getByText('Step-up session active for configuration changes.')).toBeInTheDocument()
    );

    // 1. Logs tab: masked paginated log stream, no raw download
    fireEvent.click(screen.getByRole('tab', { name: 'Logs' }));
    await waitFor(() => expect(screen.getByText(/TRANSFER_REVIEWED/)).toBeInTheDocument());

    // 2. Chat history tab: metadata only initially
    fireEvent.click(screen.getByRole('tab', { name: 'Chat history' }));
    await waitFor(() => expect(screen.getByText('conv_1')).toBeInTheDocument());
    expect(screen.queryByText('Disputed wire transaction details')).not.toBeInTheDocument();

    // 3. Separate chat unmask step-up + stated reason unlocks message transcript
    fireEvent.change(screen.getByLabelText(/Stated Investigation Reason/i), {
      target: { value: 'Escalated fraud investigation case #99' },
    });
    fireEvent.change(screen.getByLabelText(/Separate Chat Unmask MFA Code/i), {
      target: { value: '654321' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Authorize Chat Text View' }));

    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'View Text' })).not.toBeDisabled()
    );
    fireEvent.click(screen.getByRole('button', { name: 'View Text' }));
    await waitFor(() => expect(screen.getByText('Disputed wire transaction details')).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: 'العربية' }));
    expect(document.documentElement.dir).toBe('rtl');
    expect(screen.getByText('بيانات سجل المحادثات الوصفية')).toBeInTheDocument();
  });
});
