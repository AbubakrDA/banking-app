import React, { useCallback, useEffect, useState } from 'react';
import {
  AdminReportPreviewResponse,
  AdminReportRecordItem,
  AdminReportType,
  downloadAdminReportFile,
  fetchAdminReportsHistory,
  generateAdminReportPreview,
  Language,
  translations,
} from '@shared/index';

interface AdminSettingsReportsSectionProps {
  lang: Language;
  stepupToken: string | null;
  onError: (msg: string | null) => void;
  onStatus: (msg: string | null) => void;
}

export const AdminSettingsReportsSection: React.FC<AdminSettingsReportsSectionProps> = ({
  lang,
  stepupToken,
  onError,
  onStatus,
}) => {
  const t = translations[lang];
  const [reportType, setReportType] = useState<AdminReportType>('users');
  const [filterRole, setFilterRole] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [filterCurrency, setFilterCurrency] = useState('');
  const [filterEventType, setFilterEventType] = useState('');
  const [preview, setPreview] = useState<AdminReportPreviewResponse | null>(null);
  const [history, setHistory] = useState<AdminReportRecordItem[]>([]);

  const loadHistory = useCallback(async () => {
    try {
      const page = await fetchAdminReportsHistory(undefined, 1, 15);
      setHistory(Array.isArray(page?.items) ? page.items : []);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to load reports history');
    }
  }, [onError]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const buildFilters = (): Record<string, string> => {
    const out: Record<string, string> = {};
    if (filterRole.trim()) out.role = filterRole.trim();
    if (filterStatus.trim()) out.status = filterStatus.trim();
    if (filterCurrency.trim() && reportType === 'transactions') out.currency = filterCurrency.trim();
    if (filterEventType.trim() && reportType === 'logs') out.event_type = filterEventType.trim();
    return out;
  };

  const handleGeneratePreview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!stepupToken) {
      onError(t.settingsStepUpRequired);
      return;
    }
    onError(null);
    onStatus(null);
    try {
      const res = await generateAdminReportPreview(reportType, buildFilters(), stepupToken);
      setPreview(res);
      onStatus(`${res.report.report_type}: ${res.report.row_count}`);
      await loadHistory();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Report generation failed');
    }
  };

  const handleDownload = async (format: 'csv' | 'pdf') => {
    if (!stepupToken) {
      onError(t.settingsStepUpRequired);
      return;
    }
    onError(null);
    onStatus(null);
    try {
      const { blob, filename } = await downloadAdminReportFile(
        reportType,
        format,
        buildFilters(),
        stepupToken
      );
      if (typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function') {
        const href = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = href;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(href);
      }
      onStatus(`${filename}`);
      await loadHistory();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Report export failed');
    }
  };

  const align = lang === 'ar' ? 'right' : 'left';

  return (
    <div aria-label="admin-settings-reports-section" style={{ marginBottom: 16 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
        <h4 style={{ margin: 0 }}>{t.reportsConsoleTitle}</h4>
        <span style={{ fontSize: 12, color: '#0b1d33', fontWeight: 600 }}>{t.showingMaskedData}</span>
      </div>

      <form
        onSubmit={(e) => void handleGeneratePreview(e)}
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
          <label htmlFor="report-type-select" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
            {t.reportTypeLabel}
          </label>
          <select
            id="report-type-select"
            value={reportType}
            onChange={(e) => setReportType(e.target.value as AdminReportType)}
            style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px' }}
          >
            <option value="users">{t.reportTypeUsers}</option>
            <option value="transactions">{t.reportTypeTransactions}</option>
            <option value="chat_history">{t.reportTypeChatHistory}</option>
            <option value="logs">{t.reportTypeLogs}</option>
          </select>
        </div>

        {(reportType === 'users' || reportType === 'logs') && (
          <div>
            <label htmlFor="report-filter-role" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
              {t.filterActorRole}
            </label>
            <input
              id="report-filter-role"
              value={filterRole}
              onChange={(e) => setFilterRole(e.target.value)}
              style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px', width: 120 }}
            />
          </div>
        )}

        <div>
          <label htmlFor="report-filter-status" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
            {t.filterStatus}
          </label>
          <input
            id="report-filter-status"
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px', width: 110 }}
          />
        </div>

        {reportType === 'transactions' && (
          <div>
            <label htmlFor="report-filter-currency" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
              Currency
            </label>
            <input
              id="report-filter-currency"
              value={filterCurrency}
              onChange={(e) => setFilterCurrency(e.target.value)}
              style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px', width: 90 }}
            />
          </div>
        )}

        {reportType === 'logs' && (
          <div>
            <label htmlFor="report-filter-event" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
              {t.filterEventType}
            </label>
            <input
              id="report-filter-event"
              value={filterEventType}
              onChange={(e) => setFilterEventType(e.target.value)}
              style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px', width: 150 }}
            />
          </div>
        )}

        <button
          type="submit"
          disabled={!stepupToken}
          style={{
            background: stepupToken ? '#0b1d33' : '#94a3b8',
            color: '#ffffff',
            border: 'none',
            borderRadius: 6,
            padding: '7px 12px',
            cursor: stepupToken ? 'pointer' : 'not-allowed',
            fontWeight: 600,
          }}
        >
          {t.generatePreviewButton}
        </button>

        <button
          type="button"
          disabled={!stepupToken}
          onClick={() => void handleDownload('csv')}
          style={{
            background: stepupToken ? '#1e3a5f' : '#94a3b8',
            color: '#ffffff',
            border: 'none',
            borderRadius: 6,
            padding: '7px 12px',
            cursor: stepupToken ? 'pointer' : 'not-allowed',
            fontWeight: 600,
          }}
        >
          {t.exportCsvButton}
        </button>

        <button
          type="button"
          disabled={!stepupToken}
          onClick={() => void handleDownload('pdf')}
          style={{
            background: stepupToken ? '#334155' : '#94a3b8',
            color: '#ffffff',
            border: 'none',
            borderRadius: 6,
            padding: '7px 12px',
            cursor: stepupToken ? 'pointer' : 'not-allowed',
            fontWeight: 600,
          }}
        >
          {t.exportPdfButton}
        </button>
      </form>

      {preview && (
        <div aria-label="report-preview-table" style={{ marginBottom: 16 }}>
          <div style={{ fontSize: 12, color: '#334155', marginBottom: 6 }}>
            {t.colGeneratedBy}: <strong>{preview.report.generated_by_user_id}</strong> |{' '}
            {t.colRowCount}: <strong>{preview.report.row_count}</strong> |{' '}
            {t.colFiltersUsed}: <code>{JSON.stringify(preview.report.filters)}</code>
          </div>
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
              <thead>
                <tr style={{ background: '#f8fafc', textAlign: align }}>
                  {preview.columns.map((col) => (
                    <th key={col} style={{ padding: 6, borderBottom: '1px solid #cbd5e1' }}>
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.rows.length === 0 ? (
                  <tr>
                    <td colSpan={preview.columns.length} style={{ padding: 8, color: '#64748b' }}>
                      {t.noRecordsFound}
                    </td>
                  </tr>
                ) : (
                  preview.rows.map((row, idx) => (
                    <tr key={idx}>
                      {preview.columns.map((col) => (
                        <td key={col} style={{ padding: 6, borderBottom: '1px solid #e2e8f0' }}>
                          {String(row[col] ?? '')}
                        </td>
                      ))}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <h4 style={{ margin: '0 0 8px 0' }}>{t.reportsHistoryTitle}</h4>
      {history.length === 0 ? (
        <p style={{ color: '#64748b', fontSize: 13 }}>{t.noReportsGenerated}</p>
      ) : (
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
          <thead>
            <tr style={{ background: '#f8fafc', textAlign: align }}>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.reportTypeLabel}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colFormat}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colGeneratedBy}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colFiltersUsed}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colRowCount}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colTimestamp}</th>
            </tr>
          </thead>
          <tbody>
            {history.map((item) => (
              <tr key={item.id}>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.report_type}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.export_format}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.generated_by_user_id}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>
                  <code>{JSON.stringify(item.filters)}</code>
                </td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.row_count}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{item.generated_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
};
