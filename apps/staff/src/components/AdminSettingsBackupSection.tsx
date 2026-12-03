import React, { useCallback, useEffect, useState } from 'react';
import {
  AdminBackupItem,
  BackupTargetInfo,
  fetchBackupHistory,
  fetchBackupTargets,
  Language,
  runEncryptedBackup,
  translations,
} from '@shared/index';

interface AdminSettingsBackupSectionProps {
  lang: Language;
  stepupToken: string | null;
  onError: (msg: string | null) => void;
  onStatus: (msg: string | null) => void;
}

export const AdminSettingsBackupSection: React.FC<AdminSettingsBackupSectionProps> = ({
  lang,
  stepupToken,
  onError,
  onStatus,
}) => {
  const t = translations[lang];
  const [targets, setTargets] = useState<BackupTargetInfo[]>([]);
  const [selectedTarget, setSelectedTarget] = useState('local_primary');
  const [notes, setNotes] = useState('');
  const [history, setHistory] = useState<AdminBackupItem[]>([]);
  const [running, setRunning] = useState(false);

  const loadBackupData = useCallback(async () => {
    try {
      const [tgts, histPage] = await Promise.all([
        fetchBackupTargets(),
        fetchBackupHistory(1, 15),
      ]);
      const list = Array.isArray(tgts) ? tgts : [];
      setTargets(list);
      if (list.length > 0 && !list.some((x) => x.name === selectedTarget)) {
        setSelectedTarget(list[0].name);
      }
      setHistory(Array.isArray(histPage?.items) ? histPage.items : []);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to load backup status');
    }
  }, [onError, selectedTarget]);

  useEffect(() => {
    void loadBackupData();
  }, [loadBackupData]);

  const handleRunBackup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!stepupToken) {
      onError(t.settingsStepUpRequired);
      return;
    }
    onError(null);
    onStatus(null);
    setRunning(true);
    try {
      const item = await runEncryptedBackup(selectedTarget, notes, stepupToken);
      setNotes('');
      onStatus(`${item.target_name}: ${item.status} (restore: ${item.restore_status})`);
      await loadBackupData();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Encrypted backup failed');
    } finally {
      setRunning(false);
    }
  };

  const align = lang === 'ar' ? 'right' : 'left';

  return (
    <div aria-label="admin-settings-backup-section" style={{ marginBottom: 16 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
        <h4 style={{ margin: 0 }}>{t.backupSectionTitle}</h4>
        <span style={{ fontSize: 12, color: '#166534', fontWeight: 600 }}>{t.backupEncryptionNotice}</span>
      </div>

      <form
        onSubmit={(e) => void handleRunBackup(e)}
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
          <label htmlFor="backup-target-select" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
            {t.backupTargetLabel}
          </label>
          <select
            id="backup-target-select"
            value={selectedTarget}
            onChange={(e) => setSelectedTarget(e.target.value)}
            style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px' }}
          >
            {targets.length === 0 ? (
              <option value="local_primary">local_primary</option>
            ) : (
              targets.map((tgt) => (
                <option key={tgt.name} value={tgt.name}>
                  {tgt.name}
                </option>
              ))
            )}
          </select>
        </div>

        <div>
          <label htmlFor="backup-notes-input" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
            {t.backupNotesLabel}
          </label>
          <input
            id="backup-notes-input"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px', width: 220 }}
          />
        </div>

        <button
          type="submit"
          disabled={!stepupToken || running}
          style={{
            background: stepupToken && !running ? '#0b1d33' : '#94a3b8',
            color: '#ffffff',
            border: 'none',
            borderRadius: 6,
            padding: '7px 14px',
            cursor: stepupToken && !running ? 'pointer' : 'not-allowed',
            fontWeight: 600,
          }}
        >
          {t.runBackupButton}
        </button>
      </form>

      <h4 style={{ margin: '0 0 8px 0' }}>{t.backupHistoryTitle}</h4>
      {history.length === 0 ? (
        <p style={{ color: '#64748b', fontSize: 13 }}>{t.noBackupsYet}</p>
      ) : (
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
          <thead>
            <tr style={{ background: '#f8fafc', textAlign: align }}>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.backupTargetLabel}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colStatus}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colRestoreStatus}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colValidatedTables}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colChecksum}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colTimestamp}</th>
            </tr>
          </thead>
          <tbody>
            {history.map((item) => (
              <tr key={item.id}>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.target_name}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0', fontWeight: 600 }}>{item.status}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.restore_status}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>
                  {item.tables_validated} / {item.records_validated}
                </td>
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
