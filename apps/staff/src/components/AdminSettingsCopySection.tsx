import React, { useCallback, useEffect, useState } from 'react';
import {
  AdminDataCopyItem,
  CopyTargetInfo,
  executeDataCopyOrMove,
  fetchCopyHistory,
  fetchCopyTargets,
  Language,
  translations,
} from '@shared/index';

interface AdminSettingsCopySectionProps {
  resourceType: 'database' | 'logs';
  lang: Language;
  stepupToken: string | null;
  onError: (msg: string | null) => void;
  onStatus: (msg: string | null) => void;
}

export const AdminSettingsCopySection: React.FC<AdminSettingsCopySectionProps> = ({
  resourceType,
  lang,
  stepupToken,
  onError,
  onStatus,
}) => {
  const t = translations[lang];
  const defaultTarget = resourceType === 'database' ? 'dr_replica_staging' : 'siem_archive';
  const [targets, setTargets] = useState<CopyTargetInfo[]>([]);
  const [selectedTarget, setSelectedTarget] = useState(defaultTarget);
  const [history, setHistory] = useState<AdminDataCopyItem[]>([]);
  const [busy, setBusy] = useState(false);

  const loadCopyData = useCallback(async () => {
    try {
      const [tgts, histPage] = await Promise.all([
        fetchCopyTargets(resourceType),
        fetchCopyHistory(resourceType, 1, 15),
      ]);
      const list = Array.isArray(tgts) ? tgts : [];
      setTargets(list);
      if (list.length > 0 && !list.some((x) => x.name === selectedTarget)) {
        setSelectedTarget(list[0].name);
      }
      setHistory(Array.isArray(histPage?.items) ? histPage.items : []);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to load copy targets');
    }
  }, [onError, resourceType, selectedTarget]);

  useEffect(() => {
    void loadCopyData();
  }, [loadCopyData]);

  const handleAction = async (action: 'copy' | 'move') => {
    if (!stepupToken) {
      onError(t.settingsStepUpRequired);
      return;
    }
    onError(null);
    onStatus(null);
    setBusy(true);
    try {
      const item = await executeDataCopyOrMove(resourceType, action, selectedTarget, stepupToken);
      onStatus(`${item.resource_type} ${item.action} -> ${item.target_name}: ${item.status}`);
      await loadCopyData();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Copy operation failed');
    } finally {
      setBusy(false);
    }
  };

  const align = lang === 'ar' ? 'right' : 'left';
  const title = resourceType === 'database' ? t.databaseCopyTitle : t.logsCopyTitle;
  const copyBtnLabel = resourceType === 'database' ? t.copyDatabaseButton : t.copyLogsButton;

  return (
    <div aria-label={`admin-settings-copy-${resourceType}-section`} style={{ marginBottom: 16 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
        <h4 style={{ margin: 0 }}>{title}</h4>
        <span style={{ fontSize: 12, color: '#166534', fontWeight: 600 }}>{t.backupEncryptionNotice}</span>
      </div>

      {resourceType === 'database' && (
        <div
          style={{
            background: '#fffbeb',
            border: '1px solid #fcd34d',
            color: '#92400e',
            borderRadius: 6,
            padding: '8px 12px',
            fontSize: 12,
            marginBottom: 10,
          }}
        >
          {t.liveDbMoveNotice}
        </div>
      )}

      <div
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
          <label htmlFor={`copy-target-${resourceType}`} style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
            {t.copyTargetLabel}
          </label>
          <select
            id={`copy-target-${resourceType}`}
            value={selectedTarget}
            onChange={(e) => setSelectedTarget(e.target.value)}
            style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px' }}
          >
            {targets.length === 0 ? (
              <option value={defaultTarget}>{defaultTarget}</option>
            ) : (
              targets.map((tgt) => (
                <option key={tgt.name} value={tgt.name}>
                  {tgt.name}
                </option>
              ))
            )}
          </select>
        </div>

        <button
          type="button"
          disabled={!stepupToken || busy}
          onClick={() => void handleAction('copy')}
          style={{
            background: stepupToken && !busy ? '#0b1d33' : '#94a3b8',
            color: '#ffffff',
            border: 'none',
            borderRadius: 6,
            padding: '7px 14px',
            cursor: stepupToken && !busy ? 'pointer' : 'not-allowed',
            fontWeight: 600,
          }}
        >
          {copyBtnLabel}
        </button>

        {resourceType === 'database' && (
          <button
            type="button"
            disabled={!stepupToken || busy}
            onClick={() => void handleAction('move')}
            style={{
              background: stepupToken && !busy ? '#991b1b' : '#94a3b8',
              color: '#ffffff',
              border: 'none',
              borderRadius: 6,
              padding: '7px 14px',
              cursor: stepupToken && !busy ? 'pointer' : 'not-allowed',
              fontWeight: 600,
            }}
          >
            {t.attemptMoveButton}
          </button>
        )}
      </div>

      <h4 style={{ margin: '0 0 8px 0' }}>{t.copyHistoryTitle}</h4>
      {history.length === 0 ? (
        <p style={{ color: '#64748b', fontSize: 13 }}>{t.noCopiesYet}</p>
      ) : (
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
          <thead>
            <tr style={{ background: '#f8fafc', textAlign: align }}>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.copyTargetLabel}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.actionTypeLabel}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colStatus}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colRowCount}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colChecksum}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colTimestamp}</th>
            </tr>
          </thead>
          <tbody>
            {history.map((item) => (
              <tr key={item.id}>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.target_name}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.action}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.status}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.row_count}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>
                  <code>{item.sha256_checksum.slice(0, 12)}...</code>
                </td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.created_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
};
