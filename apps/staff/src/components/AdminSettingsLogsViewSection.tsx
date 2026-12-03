import React, { useCallback, useEffect, useState } from 'react';
import {
  fetchMaskedLogView,
  Language,
  MaskedLogLineItem,
  translations,
} from '@shared/index';

interface AdminSettingsLogsViewSectionProps {
  lang: Language;
  stepupToken: string | null;
  onError: (msg: string | null) => void;
}

export const AdminSettingsLogsViewSection: React.FC<AdminSettingsLogsViewSectionProps> = ({
  lang,
  stepupToken,
  onError,
}) => {
  const t = translations[lang];
  const [levelFilter, setLevelFilter] = useState('');
  const [searchFilter, setSearchFilter] = useState('');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [lines, setLines] = useState<MaskedLogLineItem[]>([]);
  const pageSize = 10;

  const loadLogs = useCallback(
    async (pageNum: number) => {
      if (!stepupToken) return;
      try {
        onError(null);
        const res = await fetchMaskedLogView(
          { level: levelFilter, search: searchFilter, page: pageNum, page_size: pageSize },
          stepupToken
        );
        setLines(Array.isArray(res?.items) ? res.items : []);
        setTotal(typeof res?.total === 'number' ? res.total : 0);
        setPage(res?.page ?? pageNum);
      } catch (err) {
        onError(err instanceof Error ? err.message : 'Failed to load masked logs view');
      }
    },
    [levelFilter, onError, searchFilter, stepupToken]
  );

  useEffect(() => {
    if (stepupToken) {
      void loadLogs(1);
    }
  }, [stepupToken, loadLogs]);

  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const align = lang === 'ar' ? 'right' : 'left';

  return (
    <div aria-label="admin-settings-logs-view-section" style={{ marginBottom: 20 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
        <h4 style={{ margin: 0 }}>{t.logFileViewTitle}</h4>
        <span style={{ fontSize: 12, color: '#0b1d33', fontWeight: 600 }}>{t.logFileNoDownloadNotice}</span>
      </div>

      {!stepupToken ? (
        <p style={{ color: '#92400e', fontSize: 13, background: '#fef3c7', padding: 10, borderRadius: 6 }}>
          {t.settingsStepUpRequired}
        </p>
      ) : (
        <>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void loadLogs(1);
            }}
            style={{
              background: '#f8fafc',
              border: '1px solid #cbd5e1',
              borderRadius: 8,
              padding: 10,
              marginBottom: 12,
              display: 'flex',
              flexWrap: 'wrap',
              gap: 10,
              alignItems: 'flex-end',
            }}
          >
            <div>
              <label htmlFor="log-view-level" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
                {t.filterLevelLabel}
              </label>
              <select
                id="log-view-level"
                value={levelFilter}
                onChange={(e) => setLevelFilter(e.target.value)}
                style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px' }}
              >
                <option value="">All</option>
                <option value="INFO">INFO</option>
                <option value="WARNING">WARNING</option>
                <option value="ERROR">ERROR</option>
              </select>
            </div>
            <div>
              <label htmlFor="log-view-search" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
                {t.filterSearchLabel}
              </label>
              <input
                id="log-view-search"
                value={searchFilter}
                onChange={(e) => setSearchFilter(e.target.value)}
                style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px', width: 180 }}
              />
            </div>
            <button
              type="submit"
              style={{
                background: '#0b1d33',
                color: '#ffffff',
                border: 'none',
                borderRadius: 6,
                padding: '7px 12px',
                cursor: 'pointer',
                fontWeight: 600,
              }}
            >
              {t.loadLogViewButton}
            </button>
          </form>

          {lines.length === 0 ? (
            <p style={{ color: '#64748b', fontSize: 13 }}>{t.noRecordsFound}</p>
          ) : (
            <>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12, marginBottom: 8 }}>
                <thead>
                  <tr style={{ background: '#f8fafc', textAlign: align }}>
                    <th style={{ padding: 6, borderBottom: '1px solid #cbd5e1' }}>{t.colLineNumber}</th>
                    <th style={{ padding: 6, borderBottom: '1px solid #cbd5e1' }}>{t.colTimestamp}</th>
                    <th style={{ padding: 6, borderBottom: '1px solid #cbd5e1' }}>{t.colLevel}</th>
                    <th style={{ padding: 6, borderBottom: '1px solid #cbd5e1' }}>{t.colActor}</th>
                    <th style={{ padding: 6, borderBottom: '1px solid #cbd5e1' }}>{t.colMessageMasked}</th>
                  </tr>
                </thead>
                <tbody>
                  {lines.map((line) => (
                    <tr key={`${line.line_number}-${line.timestamp}`}>
                      <td style={{ padding: 6, borderBottom: '1px solid #e2e8f0' }}>{line.line_number}</td>
                      <td style={{ padding: 6, borderBottom: '1px solid #e2e8f0' }}>{line.timestamp}</td>
                      <td style={{ padding: 6, borderBottom: '1px solid #e2e8f0', fontWeight: 600 }}>{line.level}</td>
                      <td style={{ padding: 6, borderBottom: '1px solid #e2e8f0' }}>{line.actor_id}</td>
                      <td style={{ padding: 6, borderBottom: '1px solid #e2e8f0' }}>
                        <code>{line.message_masked}</code>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div style={{ display: 'flex', gap: 10, alignItems: 'center', fontSize: 12 }}>
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => void loadLogs(page - 1)}
                  style={{ padding: '4px 10px', borderRadius: 4, border: '1px solid #cbd5e1' }}
                >
                  {t.previousPage}
                </button>
                <span>
                  {t.pageLabel} {page} {t.ofLabel} {totalPages}
                </span>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => void loadLogs(page + 1)}
                  style={{ padding: '4px 10px', borderRadius: 4, border: '1px solid #cbd5e1' }}
                >
                  {t.nextPage}
                </button>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
};
