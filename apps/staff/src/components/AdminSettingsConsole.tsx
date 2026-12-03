import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AdminSettingChangeItem,
  AdminSettingItem,
  AdminSettingsSectionId,
  AdminSettingValue,
  decideAdminSettingChange,
  fetchAdminSettingChanges,
  fetchAdminSettingsOverview,
  Language,
  proposeAdminSettingChange,
  stepUpLogsSession,
  translations,
} from '@shared/index';
import { AdminSettingsBackupSection } from './AdminSettingsBackupSection';
import { AdminSettingsChatHistorySection } from './AdminSettingsChatHistorySection';
import { AdminSettingsCopySection } from './AdminSettingsCopySection';
import { AdminSettingsLogsViewSection } from './AdminSettingsLogsViewSection';
import { AdminSettingsReportsSection } from './AdminSettingsReportsSection';
import { AdminSettingsUsersSection } from './AdminSettingsUsersSection';

interface AdminSettingsConsoleProps {
  lang: Language;
}

const SECTION_ORDER: AdminSettingsSectionId[] = [
  'users',
  'database',
  'deployment',
  'backup',
  'logs',
  'chat_history',
  'reports',
];

export const AdminSettingsConsole: React.FC<AdminSettingsConsoleProps> = ({ lang }) => {
  const t = translations[lang];

  const [activeSection, setActiveSection] = useState<AdminSettingsSectionId>('deployment');
  const [settingsItems, setSettingsItems] = useState<AdminSettingItem[]>([]);
  const [deploymentMode, setDeploymentMode] = useState<string>('native');
  const [cloudNotice, setCloudNotice] = useState<string | null>(null);
  const [changes, setChanges] = useState<AdminSettingChangeItem[]>([]);

  const [stepupToken, setStepupToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState('');
  const [draftValues, setDraftValues] = useState<Record<string, string>>({});
  const [draftReasons, setDraftReasons] = useState<Record<string, string>>({});
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const sectionLabels: Record<AdminSettingsSectionId, string> = useMemo(
    () => ({
      users: t.sectionUsers,
      database: t.sectionDatabase,
      deployment: t.sectionDeployment,
      backup: t.sectionBackup,
      logs: t.sectionLogs,
      chat_history: t.sectionChatHistory,
      reports: t.sectionReports,
    }),
    [t]
  );

  const loadConsoleData = useCallback(async () => {
    try {
      const [overview, changePage] = await Promise.all([
        fetchAdminSettingsOverview(),
        fetchAdminSettingChanges({ page: 1, page_size: 20 }),
      ]);
      const items = Array.isArray(overview?.items) ? overview.items : [];
      setSettingsItems(items);
      if (overview && typeof overview.deployment_mode === 'string') {
        setDeploymentMode(overview.deployment_mode);
        setCloudNotice(
          overview.cloud_notice || (overview.deployment_mode === 'cloud' ? t.deploymentCloudNotice : null)
        );
      }
      setChanges(Array.isArray(changePage?.items) ? changePage.items : []);
      setDraftValues((prev) => {
        const next = { ...prev };
        for (const item of items) {
          const compound = `${item.section}.${item.setting_key}`;
          if (!(compound in next)) {
            next[compound] = String(item.value);
          }
        }
        return next;
      });
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to load admin settings');
    }
  }, [t.deploymentCloudNotice]);

  useEffect(() => {
    void loadConsoleData();
  }, [loadConsoleData]);

  const activeItems = useMemo(
    () => settingsItems.filter((item) => item.section === activeSection),
    [settingsItems, activeSection]
  );

  const handleStepUp = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const res = await stepUpLogsSession(mfaCode);
      setStepupToken(res.stepup_token);
      setMfaCode('');
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Step-up verification failed');
    }
  };

  const handlePropose = async (item: AdminSettingItem) => {
    if (!stepupToken) {
      setErrorMessage(t.settingsStepUpRequired);
      return;
    }
    setErrorMessage(null);
    setStatusMessage(null);
    const compound = `${item.section}.${item.setting_key}`;
    const rawDraft = draftValues[compound] ?? String(item.value);
    let parsedValue: AdminSettingValue = rawDraft;
    if (item.value_type === 'int') {
      parsedValue = Number.parseInt(rawDraft, 10);
    } else if (item.value_type === 'bool') {
      parsedValue = rawDraft === 'true';
    }
    try {
      await proposeAdminSettingChange(
        {
          section: item.section,
          setting_key: item.setting_key,
          new_value: parsedValue,
          reason: draftReasons[compound] || undefined,
        },
        stepupToken
      );
      setDraftReasons((prev) => ({ ...prev, [compound]: '' }));
      setStatusMessage(`${item.setting_key}: ${t.selfApprovalHint}`);
      await loadConsoleData();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to propose setting change');
    }
  };

  const handleDecision = async (changeId: string, decision: 'approve' | 'reject') => {
    if (!stepupToken) {
      setErrorMessage(t.settingsStepUpRequired);
      return;
    }
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      await decideAdminSettingChange(changeId, decision, stepupToken);
      await loadConsoleData();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Decision failed');
    }
  };

  return (
    <section
      aria-label="admin-settings-console"
      style={{
        marginTop: 24,
        border: '1px solid #cbd5e1',
        borderRadius: 10,
        padding: 16,
        background: '#ffffff',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
        <div>
          <h2 style={{ margin: 0 }}>{t.settingsConsoleTitle}</h2>
          <small style={{ color: '#475569' }}>{t.settingsAdminOnlyBadge}</small>
        </div>
        <span
          style={{
            background: stepupToken ? '#dcfce7' : '#fef3c7',
            color: stepupToken ? '#166534' : '#92400e',
            borderRadius: 6,
            padding: '4px 10px',
            fontSize: 12,
            fontWeight: 600,
          }}
        >
          {stepupToken ? t.settingsStepUpUnlocked : t.settingsStepUpRequired}
        </span>
      </div>

      {errorMessage && (
        <div role="alert" style={{ background: '#fee2e2', color: '#991b1b', padding: 10, borderRadius: 6, marginBottom: 12 }}>
          {errorMessage}
        </div>
      )}
      {statusMessage && (
        <div role="status" style={{ background: '#e0f2fe', color: '#075985', padding: 10, borderRadius: 6, marginBottom: 12 }}>
          {statusMessage}
        </div>
      )}

      {!stepupToken && (
        <form
          onSubmit={(e) => void handleStepUp(e)}
          aria-label="settings-stepup-form"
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
            <label htmlFor="settings-mfa-code" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
              {t.settingsMfaCodeLabel}
            </label>
            <input
              id="settings-mfa-code"
              type="password"
              value={mfaCode}
              onChange={(e) => setMfaCode(e.target.value)}
              required
              style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 10px' }}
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
            {t.unlockSettingsButton}
          </button>
        </form>
      )}

      {/* 7 Section Navigation Tabs */}
      <div
        role="tablist"
        aria-label="admin-settings-sections"
        style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 16 }}
      >
        {SECTION_ORDER.map((sec) => {
          const active = activeSection === sec;
          return (
            <button
              key={sec}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setActiveSection(sec)}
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
              {sectionLabels[sec]}
            </button>
          );
        })}
      </div>

      {/* Active Section Panel */}
      <div role="tabpanel" aria-label={`settings-section-${activeSection}`} style={{ marginBottom: 20 }}>
        {activeSection === 'users' && (
          <AdminSettingsUsersSection
            lang={lang}
            stepupToken={stepupToken}
            onError={setErrorMessage}
            onStatus={setStatusMessage}
          />
        )}

        {activeSection === 'reports' && (
          <AdminSettingsReportsSection
            lang={lang}
            stepupToken={stepupToken}
            onError={setErrorMessage}
            onStatus={setStatusMessage}
          />
        )}

        {activeSection === 'backup' && (
          <AdminSettingsBackupSection
            lang={lang}
            stepupToken={stepupToken}
            onError={setErrorMessage}
            onStatus={setStatusMessage}
          />
        )}

        {activeSection === 'logs' && (
          <AdminSettingsLogsViewSection
            lang={lang}
            stepupToken={stepupToken}
            onError={setErrorMessage}
          />
        )}

        {(activeSection === 'database' || activeSection === 'logs') && (
          <AdminSettingsCopySection
            resourceType={activeSection}
            lang={lang}
            stepupToken={stepupToken}
            onError={setErrorMessage}
            onStatus={setStatusMessage}
          />
        )}

        {activeSection === 'chat_history' && (
          <AdminSettingsChatHistorySection
            lang={lang}
            onError={setErrorMessage}
            onStatus={setStatusMessage}
          />
        )}

        {activeSection === 'deployment' && (
          <div
            style={{
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: 8,
              padding: 12,
              marginBottom: 12,
            }}
          >
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
              <div>
                <strong>{t.deploymentLocalTitle}</strong>
                <div style={{ fontSize: 12, color: '#475569' }}>
                  <code>native</code> / <code>docker</code> ({t.currentValueLabel}: <strong>{deploymentMode}</strong>)
                </div>
              </div>
              <div>
                <strong>{t.deploymentCloudTitle}</strong>
                <div style={{ fontSize: 12, color: '#475569' }}>
                  <code>cloud</code> — {cloudNotice || t.deploymentCloudDesc}
                </div>
              </div>
            </div>
          </div>
        )}

        {activeItems.length === 0 ? (
          <p style={{ color: '#64748b' }}>{t.loading}</p>
        ) : (
          <div style={{ display: 'grid', gap: 10 }}>
            {activeItems.map((item) => {
              const compound = `${item.section}.${item.setting_key}`;
              const currentDraft = draftValues[compound] ?? String(item.value);
              return (
                <div
                  key={compound}
                  style={{
                    border: '1px solid #e2e8f0',
                    borderRadius: 8,
                    padding: 12,
                    display: 'flex',
                    flexWrap: 'wrap',
                    justifyContent: 'space-between',
                    gap: 12,
                    alignItems: 'center',
                  }}
                >
                  <div style={{ minWidth: 240, flex: '1 1 260px' }}>
                    <div style={{ fontWeight: 600, fontSize: 14 }}>{item.setting_key}</div>
                    <div style={{ fontSize: 12, color: '#475569', marginTop: 2 }}>
                      {lang === 'ar' ? item.description_ar : item.description_en}
                    </div>
                    <div style={{ fontSize: 12, color: '#0f172a', marginTop: 4 }}>
                      {t.currentValueLabel}: <strong>{String(item.value)}</strong>
                    </div>
                  </div>

                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                    {item.value_type === 'enum' && item.allowed_values ? (
                      <select
                        aria-label={`${item.setting_key}-value`}
                        value={currentDraft}
                        onChange={(e) =>
                          setDraftValues((prev) => ({ ...prev, [compound]: e.target.value }))
                        }
                        style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px' }}
                      >
                        {item.allowed_values.map((opt) => (
                          <option key={opt} value={opt}>
                            {opt}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        aria-label={`${item.setting_key}-value`}
                        type={item.value_type === 'int' ? 'number' : 'text'}
                        min={item.min_value ?? undefined}
                        max={item.max_value ?? undefined}
                        value={currentDraft}
                        onChange={(e) =>
                          setDraftValues((prev) => ({ ...prev, [compound]: e.target.value }))
                        }
                        style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px', width: 110 }}
                      />
                    )}
                    <input
                      aria-label={`${item.setting_key}-reason`}
                      placeholder={t.changeReasonLabel}
                      value={draftReasons[compound] ?? ''}
                      onChange={(e) =>
                        setDraftReasons((prev) => ({ ...prev, [compound]: e.target.value }))
                      }
                      style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px', width: 180 }}
                    />
                    <button
                      type="button"
                      onClick={() => void handlePropose(item)}
                      disabled={!stepupToken}
                      style={{
                        background: stepupToken ? '#0b1d33' : '#94a3b8',
                        color: '#ffffff',
                        border: 'none',
                        borderRadius: 6,
                        padding: '6px 12px',
                        cursor: stepupToken ? 'pointer' : 'not-allowed',
                        fontWeight: 600,
                      }}
                    >
                      {t.proposeChangeButton}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Maker-Checker Change Requests Queue */}
      <div aria-label="settings-maker-checker-queue">
        <h3 style={{ marginBottom: 8 }}>{t.makerCheckerQueueTitle}</h3>
        {changes.length === 0 ? (
          <p style={{ color: '#64748b', fontSize: 13 }}>{t.noPendingSettingChanges}</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ background: '#f8fafc', textAlign: lang === 'ar' ? 'right' : 'left' }}>
                <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.settingKeyLabel}</th>
                <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.oldValueLabel}</th>
                <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.newValueLabel}</th>
                <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.requesterLabel}</th>
                <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.approverLabel}</th>
                <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colStatus}</th>
                <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colDetails}</th>
              </tr>
            </thead>
            <tbody>
              {changes.map((chg) => (
                <tr key={chg.id}>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>
                    {chg.section}.{chg.setting_key}
                  </td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{String(chg.old_value)}</td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{String(chg.new_value)}</td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{chg.requested_by_user_id}</td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>
                    {chg.approved_by_user_id || '—'}
                  </td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{chg.status}</td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>
                    {chg.status === 'pending_approval' && (
                      <div style={{ display: 'flex', gap: 6 }}>
                        <button
                          type="button"
                          onClick={() => void handleDecision(chg.id, 'approve')}
                          disabled={!stepupToken}
                          style={{
                            background: stepupToken ? '#166534' : '#94a3b8',
                            color: '#ffffff',
                            border: 'none',
                            borderRadius: 4,
                            padding: '4px 10px',
                            cursor: stepupToken ? 'pointer' : 'not-allowed',
                          }}
                        >
                          {t.approve}
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleDecision(chg.id, 'reject')}
                          disabled={!stepupToken}
                          style={{
                            background: stepupToken ? '#991b1b' : '#94a3b8',
                            color: '#ffffff',
                            border: 'none',
                            borderRadius: 4,
                            padding: '4px 10px',
                            cursor: stepupToken ? 'pointer' : 'not-allowed',
                          }}
                        >
                          {t.reject}
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
};
