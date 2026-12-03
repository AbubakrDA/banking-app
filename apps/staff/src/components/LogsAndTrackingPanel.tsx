import React, { useCallback, useEffect, useState } from 'react';
import {
  AdminAuditLogItem,
  AgentActivityItem,
  AuditChainVerifyData,
  fetchAdminLogs,
  fetchAgentActivity,
  fetchAuditChainStatus,
  fetchLimitChanges,
  fetchTransferTracking,
  formatMinorCurrency,
  Language,
  LimitChangeItem,
  stepUpLogsSession,
  TransferTrackingItem,
  translations,
  UserRole,
} from '@shared/index';

type TabKey = 'audit' | 'transfers' | 'agent' | 'limits';

interface LogsAndTrackingPanelProps {
  lang: Language;
  role: UserRole;
}

const PAGE_SIZE = 10;

export const LogsAndTrackingPanel: React.FC<LogsAndTrackingPanelProps> = ({ lang, role }) => {
  const t = translations[lang];
  const isAdmin = role === 'admin';
  const isAuthorized = role === 'admin' || role === 'risk_officer';

  const [activeTab, setActiveTab] = useState<TabKey>(isAdmin ? 'audit' : 'transfers');
  const [stepupToken, setStepupToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState('');
  const [idleTimeoutMinutes, setIdleTimeoutMinutes] = useState(5);
  const [lastActivityMs, setLastActivityMs] = useState<number>(Date.now());
  const [verifyData, setVerifyData] = useState<AuditChainVerifyData | null>(null);
  const [lastVerifiedAt, setLastVerifiedAt] = useState<string>('');
  const [panelError, setPanelError] = useState<string | null>(null);
  const [expandedRowId, setExpandedRowId] = useState<string | null>(null);

  // Audit log filters & state
  const [logEventType, setLogEventType] = useState('');
  const [logActorRole, setLogActorRole] = useState('');
  const [logTenant, setLogTenant] = useState('');
  const [logDateFrom, setLogDateFrom] = useState('');
  const [logDateTo, setLogDateTo] = useState('');
  const [logPage, setLogPage] = useState(1);
  const [logTotal, setLogTotal] = useState(0);
  const [logItems, setLogItems] = useState<AdminAuditLogItem[]>([]);

  // Transfer tracking filters & state
  const [xferStatus, setXferStatus] = useState('');
  const [xferPage, setXferPage] = useState(1);
  const [xferTotal, setXferTotal] = useState(0);
  const [xferItems, setXferItems] = useState<TransferTrackingItem[]>([]);

  // Agent activity filters & state (admin only)
  const [agentStatus, setAgentStatus] = useState('');
  const [agentToolName, setAgentToolName] = useState('');
  const [agentPage, setAgentPage] = useState(1);
  const [agentTotal, setAgentTotal] = useState(0);
  const [agentItems, setAgentItems] = useState<AgentActivityItem[]>([]);

  // Limit changes filters & state (admin only)
  const [limitEventType, setLimitEventType] = useState('');
  const [limitPage, setLimitPage] = useState(1);
  const [limitTotal, setLimitTotal] = useState(0);
  const [limitItems, setLimitItems] = useState<LimitChangeItem[]>([]);

  const loadChainStatus = useCallback(async () => {
    try {
      const res = await fetchAuditChainStatus();
      setVerifyData(res);
      setLastVerifiedAt(new Date().toISOString());
    } catch (err) {
      setPanelError(err instanceof Error ? err.message : t.auditChainBroken);
    }
  }, [t.auditChainBroken]);

  const loadLogs = useCallback(
    async (pageNum: number, tokenOverride?: string) => {
      const tok = tokenOverride ?? stepupToken;
      if (!isAdmin || !tok) return;
      try {
        setPanelError(null);
        setLastActivityMs(Date.now());
        const res = await fetchAdminLogs(
          {
            event_type: logEventType || undefined,
            actor_role: logActorRole || undefined,
            tenant: logTenant || undefined,
            date_from: logDateFrom ? `${logDateFrom}T00:00:00Z` : undefined,
            date_to: logDateTo ? `${logDateTo}T23:59:59Z` : undefined,
            page: pageNum,
            page_size: PAGE_SIZE,
          },
          tok
        );
        setLogItems(res.items);
        setLogTotal(res.total);
        setLogPage(pageNum);
      } catch (err) {
        setPanelError(err instanceof Error ? err.message : 'Failed to load logs');
      }
    },
    [isAdmin, logActorRole, logDateFrom, logDateTo, logEventType, logTenant, stepupToken]
  );

  const loadTransfers = useCallback(
    async (pageNum: number) => {
      try {
        setPanelError(null);
        setLastActivityMs(Date.now());
        const res = await fetchTransferTracking({
          status: xferStatus || undefined,
          page: pageNum,
          page_size: PAGE_SIZE,
        });
        setXferItems(res.items);
        setXferTotal(res.total);
        setXferPage(pageNum);
      } catch (err) {
        setPanelError(err instanceof Error ? err.message : 'Failed to load transfer tracking');
      }
    },
    [xferStatus]
  );

  const loadAgentActivity = useCallback(
    async (pageNum: number, tokenOverride?: string) => {
      const tok = tokenOverride ?? stepupToken;
      if (!isAdmin || !tok) return;
      try {
        setPanelError(null);
        setLastActivityMs(Date.now());
        const res = await fetchAgentActivity(
          {
            status: agentStatus || undefined,
            tool_name: agentToolName || undefined,
            page: pageNum,
            page_size: PAGE_SIZE,
          },
          tok
        );
        setAgentItems(res.items);
        setAgentTotal(res.total);
        setAgentPage(pageNum);
      } catch (err) {
        setPanelError(err instanceof Error ? err.message : 'Failed to load agent activity');
      }
    },
    [agentStatus, agentToolName, isAdmin, stepupToken]
  );

  const loadLimitChanges = useCallback(
    async (pageNum: number, tokenOverride?: string) => {
      const tok = tokenOverride ?? stepupToken;
      if (!isAdmin || !tok) return;
      try {
        setPanelError(null);
        setLastActivityMs(Date.now());
        const res = await fetchLimitChanges(
          {
            event_type: limitEventType || undefined,
            page: pageNum,
            page_size: PAGE_SIZE,
          },
          tok
        );
        setLimitItems(res.items);
        setLimitTotal(res.total);
        setLimitPage(pageNum);
      } catch (err) {
        setPanelError(err instanceof Error ? err.message : 'Failed to load limit changes');
      }
    },
    [isAdmin, limitEventType, stepupToken]
  );

  useEffect(() => {
    if (!isAuthorized) return;
    void loadChainStatus();
    if (!isAdmin) {
      void loadTransfers(1);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAuthorized, isAdmin]);

  useEffect(() => {
    if (!isAdmin || !stepupToken) return;
    const timeoutMs = idleTimeoutMinutes * 60 * 1000;
    const timer = setTimeout(() => {
      setStepupToken(null);
      setLogItems([]);
      setAgentItems([]);
      setLimitItems([]);
      setPanelError(t.logsLockedNotice);
    }, timeoutMs);
    return () => clearTimeout(timer);
  }, [idleTimeoutMinutes, isAdmin, lastActivityMs, stepupToken, t.logsLockedNotice]);

  if (!isAuthorized) {
    return null;
  }

  const handleStepUp = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setPanelError(null);
      const res = await stepUpLogsSession(mfaCode);
      setStepupToken(res.stepup_token);
      setIdleTimeoutMinutes(res.idle_timeout_minutes || 5);
      setLastActivityMs(Date.now());
      setMfaCode('');
      if (activeTab === 'audit') void loadLogs(1, res.stepup_token);
      if (activeTab === 'agent') void loadAgentActivity(1, res.stepup_token);
      if (activeTab === 'limits') void loadLimitChanges(1, res.stepup_token);
    } catch (err) {
      setPanelError(err instanceof Error ? err.message : t.logsLockedNotice);
    }
  };

  const handleTabChange = (tab: TabKey) => {
    setExpandedRowId(null);
    setActiveTab(tab);
    setLastActivityMs(Date.now());
    if (tab === 'audit' && isAdmin) void loadLogs(1);
    if (tab === 'transfers') void loadTransfers(1);
    if (tab === 'agent' && isAdmin) void loadAgentActivity(1);
    if (tab === 'limits' && isAdmin) void loadLimitChanges(1);
  };

  const totalPages = (total: number) => Math.max(1, Math.ceil(total / PAGE_SIZE));

  const tabs: Array<{ key: TabKey; label: string }> = isAdmin
    ? [
        { key: 'audit', label: t.tabAuditLog },
        { key: 'transfers', label: t.tabTransfers },
        { key: 'agent', label: t.tabAgentActivity },
        { key: 'limits', label: t.tabLimitChanges },
      ]
    : [{ key: 'transfers', label: t.tabTransfers }];

  const cardStyle: React.CSSProperties = {
    background: '#ffffff',
    border: '1px solid #cbd5e1',
    borderRadius: 10,
    padding: 20,
    marginTop: 20,
  };

  const tableStyle: React.CSSProperties = {
    width: '100%',
    borderCollapse: 'collapse',
    marginTop: 12,
    fontSize: 13,
  };

  const thStyle: React.CSSProperties = {
    textAlign: 'start',
    padding: '8px 10px',
    borderBottom: '2px solid #cbd5e1',
    background: '#f1f5f9',
    color: '#0b1d33',
  };

  const tdStyle: React.CSSProperties = {
    textAlign: 'start',
    padding: '8px 10px',
    borderBottom: '1px solid #e2e8f0',
    verticalAlign: 'top',
  };

  const inputStyle: React.CSSProperties = {
    padding: '6px 8px',
    border: '1px solid #cbd5e1',
    borderRadius: 6,
    fontSize: 13,
    marginInlineEnd: 8,
  };

  return (
    <section aria-label="logs-and-tracking-section" style={cardStyle}>
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 12,
          marginBottom: 12,
        }}
      >
        <div>
          <h2 style={{ margin: 0, color: '#0b1d33' }}>{t.logsAndTracking}</h2>
          <small style={{ color: '#475569' }}>{t.readOnlyNotice}</small>
        </div>
        <span
          style={{
            background: '#0b1d33',
            color: '#ffffff',
            padding: '4px 10px',
            borderRadius: 999,
            fontSize: 12,
            fontWeight: 600,
          }}
        >
          {t.showingMaskedData}
        </span>
      </div>

      {/* Audit hash-chain status top bar */}
      {verifyData && (
        <div
          role={verifyData.valid ? 'region' : 'alert'}
          aria-live="polite"
          aria-label="audit-chain-status-banner"
          style={{
            background: verifyData.valid ? '#ecfdf5' : '#fee2e2',
            color: verifyData.valid ? '#065f46' : '#991b1b',
            border: verifyData.valid ? '1px solid #a7f3d0' : '2px solid #dc2626',
            borderRadius: 8,
            padding: '10px 14px',
            marginBottom: 14,
            display: 'flex',
            flexWrap: 'wrap',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 10,
          }}
        >
          <div>
            <strong>{verifyData.valid ? t.auditChainValid : t.auditChainBroken}</strong>{' '}
            <span>
              | {t.checkedCountLabel}: {verifyData.checked_count}
            </span>
            {!verifyData.valid && verifyData.broken_at_id && (
              <span>
                {' '}
                | {t.brokenAtLabel}: {verifyData.broken_at_id}
              </span>
            )}
            {lastVerifiedAt && (
              <span>
                {' '}
                | {t.lastVerifiedLabel}: {lastVerifiedAt}
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={() => void loadChainStatus()}
            style={{
              background: '#0b1d33',
              color: '#ffffff',
              border: 'none',
              borderRadius: 6,
              padding: '6px 12px',
              cursor: 'pointer',
              fontSize: 12,
              fontWeight: 600,
            }}
          >
            {t.refreshVerify}
          </button>
        </div>
      )}

      {panelError && (
        <div
          role="alert"
          style={{
            background: '#fee2e2',
            color: '#991b1b',
            padding: 10,
            borderRadius: 6,
            marginBottom: 12,
          }}
        >
          {panelError}
        </div>
      )}

      {/* Navigation tabs */}
      <div role="tablist" aria-label={t.logsAndTracking} style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 14 }}>
        {tabs.map((tab) => {
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => handleTabChange(tab.key)}
              style={{
                background: active ? '#0b1d33' : '#f1f5f9',
                color: active ? '#ffffff' : '#0f172a',
                border: '1px solid #cbd5e1',
                borderRadius: 6,
                padding: '7px 14px',
                cursor: 'pointer',
                fontWeight: 600,
                fontSize: 13,
              }}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* MFA Step-Up Prompt for Admin Logs */}
      {isAdmin && !stepupToken && activeTab !== 'transfers' && (
        <form
          onSubmit={(e) => void handleStepUp(e)}
          aria-label="logs-mfa-stepup-form"
          style={{
            background: '#f8fafc',
            border: '1px solid #cbd5e1',
            borderRadius: 8,
            padding: 12,
            marginBottom: 14,
            display: 'flex',
            flexWrap: 'wrap',
            gap: 10,
            alignItems: 'flex-end',
          }}
        >
          <div>
            <strong style={{ display: 'block', fontSize: 13, marginBottom: 4 }}>{t.mfaStepUpTitle}</strong>
            <label htmlFor="logs-mfa-code" style={{ display: 'block', fontSize: 12 }}>
              {t.mfaCodeLabel}
            </label>
            <input
              id="logs-mfa-code"
              type="password"
              value={mfaCode}
              onChange={(e) => setMfaCode(e.target.value)}
              required
              style={inputStyle}
            />
          </div>
          <button
            type="submit"
            style={{
              background: '#0b1d33',
              color: '#ffffff',
              border: 'none',
              borderRadius: 6,
              padding: '7px 14px',
              cursor: 'pointer',
              fontWeight: 600,
            }}
          >
            {t.unlockLogsButton}
          </button>
        </form>
      )}

      {/* Tab 1: Audit Log (admin only) */}
      {isAdmin && activeTab === 'audit' && stepupToken && (
        <div role="tabpanel" aria-label={t.tabAuditLog}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void loadLogs(1);
            }}
            style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'flex-end' }}
          >
            <div>
              <label htmlFor="log-event-type" style={{ display: 'block', fontSize: 12 }}>
                {t.filterEventType}
              </label>
              <input
                id="log-event-type"
                value={logEventType}
                onChange={(e) => setLogEventType(e.target.value)}
                style={inputStyle}
              />
            </div>
            <div>
              <label htmlFor="log-actor-role" style={{ display: 'block', fontSize: 12 }}>
                {t.filterActorRole}
              </label>
              <input
                id="log-actor-role"
                value={logActorRole}
                onChange={(e) => setLogActorRole(e.target.value)}
                style={inputStyle}
              />
            </div>
            <div>
              <label htmlFor="log-tenant" style={{ display: 'block', fontSize: 12 }}>
                {t.filterTenant}
              </label>
              <input
                id="log-tenant"
                value={logTenant}
                onChange={(e) => setLogTenant(e.target.value)}
                style={inputStyle}
              />
            </div>
            <div>
              <label htmlFor="log-date-from" style={{ display: 'block', fontSize: 12 }}>
                {t.filterDateFrom}
              </label>
              <input
                id="log-date-from"
                type="date"
                value={logDateFrom}
                onChange={(e) => setLogDateFrom(e.target.value)}
                style={inputStyle}
              />
            </div>
            <div>
              <label htmlFor="log-date-to" style={{ display: 'block', fontSize: 12 }}>
                {t.filterDateTo}
              </label>
              <input
                id="log-date-to"
                type="date"
                value={logDateTo}
                onChange={(e) => setLogDateTo(e.target.value)}
                style={inputStyle}
              />
            </div>
            <button type="submit" style={{ background: '#0b1d33', color: '#fff', border: 'none', borderRadius: 6, padding: '7px 14px', cursor: 'pointer' }}>
              {t.applyFilters}
            </button>
          </form>

          {logItems.length === 0 ? (
            <p>{t.noRecordsFound}</p>
          ) : (
            <table aria-label={t.tabAuditLog} style={tableStyle}>
              <thead>
                <tr>
                  <th scope="col" style={thStyle}>{t.colTimestamp}</th>
                  <th scope="col" style={thStyle}>{t.colEvent}</th>
                  <th scope="col" style={thStyle}>{t.colActor}</th>
                  <th scope="col" style={thStyle}>{t.colRole}</th>
                  <th scope="col" style={thStyle}>{t.colTarget}</th>
                  <th scope="col" style={thStyle}>{t.colStatus}</th>
                  <th scope="col" style={thStyle}>{t.colDetails}</th>
                </tr>
              </thead>
              <tbody>
                {logItems.map((item) => {
                  const expanded = expandedRowId === `audit-${item.id}`;
                  return (
                    <React.Fragment key={item.id}>
                      <tr>
                        <td style={tdStyle}>{item.created_at}</td>
                        <td style={tdStyle}>{item.event_type}</td>
                        <td style={tdStyle}>{item.actor_id}</td>
                        <td style={tdStyle}>{item.actor_role}</td>
                        <td style={tdStyle}>{item.target_resource}</td>
                        <td style={tdStyle}>{item.status}</td>
                        <td style={tdStyle}>
                          <button
                            type="button"
                            aria-expanded={expanded}
                            onClick={() => setExpandedRowId(expanded ? null : `audit-${item.id}`)}
                          >
                            {expanded ? t.hideDetails : t.showDetails}
                          </button>
                        </td>
                      </tr>
                      {expanded && (
                        <tr>
                          <td colSpan={7} style={{ ...tdStyle, background: '#f8fafc' }}>
                            <pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontSize: 12 }}>
                              {JSON.stringify(
                                {
                                  chain_seq: item.chain_seq,
                                  event_hash: item.event_hash,
                                  details: item.details ?? {},
                                },
                                null,
                                2
                              )}
                            </pre>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          )}

          <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginTop: 12 }}>
            <button type="button" disabled={logPage <= 1} onClick={() => void loadLogs(logPage - 1)}>
              {t.previousPage}
            </button>
            <span>
              {t.pageLabel} {logPage} {t.ofLabel} {totalPages(logTotal)}
            </span>
            <button
              type="button"
              disabled={logPage >= totalPages(logTotal)}
              onClick={() => void loadLogs(logPage + 1)}
            >
              {t.nextPage}
            </button>
          </div>
        </div>
      )}

      {/* Tab 2: Transfer Tracking */}
      {activeTab === 'transfers' && (
        <div role="tabpanel" aria-label={t.tabTransfers}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void loadTransfers(1);
            }}
            style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'flex-end' }}
          >
            <div>
              <label htmlFor="xfer-status-filter" style={{ display: 'block', fontSize: 12 }}>
                {t.filterStatus}
              </label>
              <input
                id="xfer-status-filter"
                value={xferStatus}
                onChange={(e) => setXferStatus(e.target.value)}
                style={inputStyle}
              />
            </div>
            <button type="submit" style={{ background: '#0b1d33', color: '#fff', border: 'none', borderRadius: 6, padding: '7px 14px', cursor: 'pointer' }}>
              {t.applyFilters}
            </button>
          </form>

          {xferItems.length === 0 ? (
            <p>{t.noRecordsFound}</p>
          ) : (
            <table aria-label={t.tabTransfers} style={tableStyle}>
              <thead>
                <tr>
                  <th scope="col" style={thStyle}>{t.colTimestamp}</th>
                  <th scope="col" style={thStyle}>{t.colAccounts}</th>
                  <th scope="col" style={thStyle}>{t.colAmount}</th>
                  <th scope="col" style={thStyle}>{t.colStatus}</th>
                  <th scope="col" style={thStyle}>{t.colBlockingCheck}</th>
                  <th scope="col" style={thStyle}>{t.colDetails}</th>
                </tr>
              </thead>
              <tbody>
                {xferItems.map((item) => {
                  const expanded = expandedRowId === `xfer-${item.id}`;
                  return (
                    <React.Fragment key={item.id}>
                      <tr>
                        <td style={tdStyle}>{item.created_at}</td>
                        <td style={tdStyle}>
                          {item.from_account_masked} → {item.to_account_masked}
                        </td>
                        <td style={tdStyle}>
                          {formatMinorCurrency(item.amount_minor, item.currency, lang)} ({item.amount_minor}{' '}
                          {item.currency})
                        </td>
                        <td style={tdStyle}>{item.status}</td>
                        <td style={tdStyle}>{item.blocking_check || t.noBlockingCheck}</td>
                        <td style={tdStyle}>
                          <button
                            type="button"
                            aria-expanded={expanded}
                            onClick={() => setExpandedRowId(expanded ? null : `xfer-${item.id}`)}
                          >
                            {expanded ? t.hideDetails : t.showDetails}
                          </button>
                        </td>
                      </tr>
                      {expanded && (
                        <tr>
                          <td colSpan={6} style={{ ...tdStyle, background: '#f8fafc' }}>
                            <pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontSize: 12 }}>
                              {JSON.stringify(
                                {
                                  id: item.id,
                                  risk_score: item.risk_score,
                                  is_cross_border: item.is_cross_border,
                                  reference_redacted: item.reference_redacted,
                                  blocking_check: item.blocking_check,
                                },
                                null,
                                2
                              )}
                            </pre>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          )}

          <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginTop: 12 }}>
            <button type="button" disabled={xferPage <= 1} onClick={() => void loadTransfers(xferPage - 1)}>
              {t.previousPage}
            </button>
            <span>
              {t.pageLabel} {xferPage} {t.ofLabel} {totalPages(xferTotal)}
            </span>
            <button
              type="button"
              disabled={xferPage >= totalPages(xferTotal)}
              onClick={() => void loadTransfers(xferPage + 1)}
            >
              {t.nextPage}
            </button>
          </div>
        </div>
      )}

      {/* Tab 3: Agent Activity (admin only) */}
      {isAdmin && activeTab === 'agent' && stepupToken && (
        <div role="tabpanel" aria-label={t.tabAgentActivity}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void loadAgentActivity(1);
            }}
            style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'flex-end' }}
          >
            <div>
              <label htmlFor="agent-status-filter" style={{ display: 'block', fontSize: 12 }}>
                {t.filterStatus}
              </label>
              <input
                id="agent-status-filter"
                value={agentStatus}
                onChange={(e) => setAgentStatus(e.target.value)}
                style={inputStyle}
              />
            </div>
            <div>
              <label htmlFor="agent-tool-filter" style={{ display: 'block', fontSize: 12 }}>
                {t.filterToolName}
              </label>
              <input
                id="agent-tool-filter"
                value={agentToolName}
                onChange={(e) => setAgentToolName(e.target.value)}
                style={inputStyle}
              />
            </div>
            <button type="submit" style={{ background: '#0b1d33', color: '#fff', border: 'none', borderRadius: 6, padding: '7px 14px', cursor: 'pointer' }}>
              {t.applyFilters}
            </button>
          </form>

          {agentItems.length === 0 ? (
            <p>{t.noRecordsFound}</p>
          ) : (
            <table aria-label={t.tabAgentActivity} style={tableStyle}>
              <thead>
                <tr>
                  <th scope="col" style={thStyle}>{t.colTimestamp}</th>
                  <th scope="col" style={thStyle}>{t.colAgent}</th>
                  <th scope="col" style={thStyle}>{t.colTool}</th>
                  <th scope="col" style={thStyle}>{t.colActor}</th>
                  <th scope="col" style={thStyle}>{t.colDuration}</th>
                  <th scope="col" style={thStyle}>{t.colStatus}</th>
                  <th scope="col" style={thStyle}>{t.colDetails}</th>
                </tr>
              </thead>
              <tbody>
                {agentItems.map((item) => {
                  const expanded = expandedRowId === `agent-${item.id}`;
                  return (
                    <React.Fragment key={item.id}>
                      <tr>
                        <td style={tdStyle}>{item.created_at}</td>
                        <td style={tdStyle}>
                          {item.caller_agent} ({item.step_name})
                        </td>
                        <td style={tdStyle}>{item.tool_name}</td>
                        <td style={tdStyle}>{item.actor_id}</td>
                        <td style={tdStyle}>{item.duration_ms}</td>
                        <td style={tdStyle}>{item.status}</td>
                        <td style={tdStyle}>
                          <button
                            type="button"
                            aria-expanded={expanded}
                            onClick={() => setExpandedRowId(expanded ? null : `agent-${item.id}`)}
                          >
                            {expanded ? t.hideDetails : t.showDetails}
                          </button>
                        </td>
                      </tr>
                      {expanded && (
                        <tr>
                          <td colSpan={7} style={{ ...tdStyle, background: '#f8fafc' }}>
                            <pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontSize: 12 }}>
                              {JSON.stringify(
                                {
                                  id: item.id,
                                  risk_level: item.risk_level,
                                  requested_by_role: item.requested_by_role,
                                  error_summary: item.error_summary,
                                },
                                null,
                                2
                              )}
                            </pre>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          )}

          <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginTop: 12 }}>
            <button type="button" disabled={agentPage <= 1} onClick={() => void loadAgentActivity(agentPage - 1)}>
              {t.previousPage}
            </button>
            <span>
              {t.pageLabel} {agentPage} {t.ofLabel} {totalPages(agentTotal)}
            </span>
            <button
              type="button"
              disabled={agentPage >= totalPages(agentTotal)}
              onClick={() => void loadAgentActivity(agentPage + 1)}
            >
              {t.nextPage}
            </button>
          </div>
        </div>
      )}

      {/* Tab 4: Limit Changes (admin only) */}
      {isAdmin && activeTab === 'limits' && stepupToken && (
        <div role="tabpanel" aria-label={t.tabLimitChanges}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void loadLimitChanges(1);
            }}
            style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'flex-end' }}
          >
            <div>
              <label htmlFor="limit-event-filter" style={{ display: 'block', fontSize: 12 }}>
                {t.filterEventType}
              </label>
              <input
                id="limit-event-filter"
                value={limitEventType}
                onChange={(e) => setLimitEventType(e.target.value)}
                style={inputStyle}
              />
            </div>
            <button type="submit" style={{ background: '#0b1d33', color: '#fff', border: 'none', borderRadius: 6, padding: '7px 14px', cursor: 'pointer' }}>
              {t.applyFilters}
            </button>
          </form>

          {limitItems.length === 0 ? (
            <p>{t.noRecordsFound}</p>
          ) : (
            <table aria-label={t.tabLimitChanges} style={tableStyle}>
              <thead>
                <tr>
                  <th scope="col" style={thStyle}>{t.colTimestamp}</th>
                  <th scope="col" style={thStyle}>{t.colEvent}</th>
                  <th scope="col" style={thStyle}>{t.colActor}</th>
                  <th scope="col" style={thStyle}>{t.colRole}</th>
                  <th scope="col" style={thStyle}>{t.colTarget}</th>
                  <th scope="col" style={thStyle}>{t.colStatus}</th>
                  <th scope="col" style={thStyle}>{t.colDetails}</th>
                </tr>
              </thead>
              <tbody>
                {limitItems.map((item) => {
                  const expanded = expandedRowId === `limit-${item.id}`;
                  return (
                    <React.Fragment key={item.id}>
                      <tr>
                        <td style={tdStyle}>{item.created_at}</td>
                        <td style={tdStyle}>{item.event_type}</td>
                        <td style={tdStyle}>{item.actor_id}</td>
                        <td style={tdStyle}>{item.actor_role}</td>
                        <td style={tdStyle}>{item.target_resource}</td>
                        <td style={tdStyle}>{item.status}</td>
                        <td style={tdStyle}>
                          <button
                            type="button"
                            aria-expanded={expanded}
                            onClick={() => setExpandedRowId(expanded ? null : `limit-${item.id}`)}
                          >
                            {expanded ? t.hideDetails : t.showDetails}
                          </button>
                        </td>
                      </tr>
                      {expanded && (
                        <tr>
                          <td colSpan={7} style={{ ...tdStyle, background: '#f8fafc' }}>
                            <pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontSize: 12 }}>
                              {JSON.stringify(item.details ?? {}, null, 2)}
                            </pre>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          )}

          <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginTop: 12 }}>
            <button type="button" disabled={limitPage <= 1} onClick={() => void loadLimitChanges(limitPage - 1)}>
              {t.previousPage}
            </button>
            <span>
              {t.pageLabel} {limitPage} {t.ofLabel} {totalPages(limitTotal)}
            </span>
            <button
              type="button"
              disabled={limitPage >= totalPages(limitTotal)}
              onClick={() => void loadLimitChanges(limitPage + 1)}
            >
              {t.nextPage}
            </button>
          </div>
        </div>
      )}
    </section>
  );
};
