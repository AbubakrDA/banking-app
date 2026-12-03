import React, { useCallback, useEffect, useState } from 'react';
import {
  AdminSettingsUserItem,
  AdminUserChangeItem,
  decideAdminUserChange,
  fetchAdminSettingsUsers,
  fetchAdminUserChanges,
  Language,
  proposeAdminUserChange,
  translations,
  UserRole,
} from '@shared/index';

interface AdminSettingsUsersSectionProps {
  lang: Language;
  stepupToken: string | null;
  onError: (msg: string | null) => void;
  onStatus: (msg: string | null) => void;
}

const ROLE_OPTIONS: UserRole[] = [
  'customer',
  'employee',
  'risk_officer',
  'admin',
  'hr',
  'marketing',
];

export const AdminSettingsUsersSection: React.FC<AdminSettingsUsersSectionProps> = ({
  lang,
  stepupToken,
  onError,
  onStatus,
}) => {
  const t = translations[lang];
  const [users, setUsers] = useState<AdminSettingsUserItem[]>([]);
  const [userChanges, setUserChanges] = useState<AdminUserChangeItem[]>([]);
  const [draftRoles, setDraftRoles] = useState<Record<string, string>>({});

  const loadUsersData = useCallback(async () => {
    try {
      const [usersPage, changesPage] = await Promise.all([
        fetchAdminSettingsUsers(1, 50),
        fetchAdminUserChanges({ page: 1, page_size: 20 }),
      ]);
      const userList = Array.isArray(usersPage?.items) ? usersPage.items : [];
      setUsers(userList);
      setUserChanges(Array.isArray(changesPage?.items) ? changesPage.items : []);
      setDraftRoles((prev) => {
        const next = { ...prev };
        for (const u of userList) {
          if (!(u.id in next)) {
            next[u.id] = u.role;
          }
        }
        return next;
      });
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to load users directory');
    }
  }, [onError]);

  useEffect(() => {
    void loadUsersData();
  }, [loadUsersData]);

  const handleProposeRole = async (u: AdminSettingsUserItem) => {
    if (!stepupToken) {
      onError(t.settingsStepUpRequired);
      return;
    }
    const nextRole = draftRoles[u.id] ?? u.role;
    onError(null);
    onStatus(null);
    try {
      await proposeAdminUserChange(
        {
          target_user_id: u.id,
          action_type: 'role_change',
          new_role: nextRole,
        },
        stepupToken
      );
      onStatus(`${u.email_masked}: ${t.selfApprovalHint}`);
      await loadUsersData();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to propose role change');
    }
  };

  const handleProposeStatus = async (u: AdminSettingsUserItem, actionType: 'disable' | 'enable') => {
    if (!stepupToken) {
      onError(t.settingsStepUpRequired);
      return;
    }
    onError(null);
    onStatus(null);
    try {
      await proposeAdminUserChange(
        {
          target_user_id: u.id,
          action_type: actionType,
        },
        stepupToken
      );
      onStatus(`${u.email_masked}: ${t.selfApprovalHint}`);
      await loadUsersData();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to propose user status change');
    }
  };

  const handleDecision = async (changeId: string, decision: 'approve' | 'reject') => {
    if (!stepupToken) {
      onError(t.settingsStepUpRequired);
      return;
    }
    onError(null);
    onStatus(null);
    try {
      await decideAdminUserChange(changeId, decision, stepupToken);
      await loadUsersData();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'User change decision failed');
    }
  };

  const align = lang === 'ar' ? 'right' : 'left';

  return (
    <div aria-label="admin-settings-users-section" style={{ marginBottom: 16 }}>
      <h4 style={{ margin: '0 0 8px 0' }}>{t.usersDirectoryTitle}</h4>
      {users.length === 0 ? (
        <p style={{ color: '#64748b', fontSize: 13 }}>{t.noUsersFound}</p>
      ) : (
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, marginBottom: 16 }}>
          <thead>
            <tr style={{ background: '#f8fafc', textAlign: align }}>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colEmailMasked}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colRole}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colStatus}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colLastLogin}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colDetails}</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => {
              const selectedRole = draftRoles[u.id] ?? u.role;
              return (
                <tr key={u.id}>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{u.email_masked}</td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{u.role}</td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{u.status}</td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>
                    {u.last_login_at ? u.last_login_at : t.neverLoggedIn}
                  </td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
                      <select
                        aria-label={`user-role-${u.id}`}
                        value={selectedRole}
                        onChange={(e) =>
                          setDraftRoles((prev) => ({ ...prev, [u.id]: e.target.value }))
                        }
                        style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '4px 6px' }}
                      >
                        {ROLE_OPTIONS.map((r) => (
                          <option key={r} value={r}>
                            {r}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={() => void handleProposeRole(u)}
                        disabled={!stepupToken}
                        style={{
                          background: stepupToken ? '#0b1d33' : '#94a3b8',
                          color: '#ffffff',
                          border: 'none',
                          borderRadius: 4,
                          padding: '4px 10px',
                          cursor: stepupToken ? 'pointer' : 'not-allowed',
                        }}
                      >
                        {t.proposeRoleChangeButton}
                      </button>
                      {u.is_active ? (
                        <button
                          type="button"
                          onClick={() => void handleProposeStatus(u, 'disable')}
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
                          {t.disableUserButton}
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => void handleProposeStatus(u, 'enable')}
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
                          {t.enableUserButton}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}

      <h4 style={{ margin: '0 0 8px 0' }}>{t.userChangesQueueTitle}</h4>
      {userChanges.length === 0 ? (
        <p style={{ color: '#64748b', fontSize: 13 }}>{t.noPendingSettingChanges}</p>
      ) : (
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
          <thead>
            <tr style={{ background: '#f8fafc', textAlign: align }}>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colEmailMasked}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.actionTypeLabel}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.oldValueLabel}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.newValueLabel}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.requesterLabel}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colStatus}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colDetails}</th>
            </tr>
          </thead>
          <tbody>
            {userChanges.map((chg) => {
              const oldDisplay =
                chg.action_type === 'role_change'
                  ? chg.old_role
                  : chg.old_is_active
                    ? 'active'
                    : 'disabled';
              const newDisplay =
                chg.action_type === 'role_change'
                  ? chg.new_role
                  : chg.new_is_active
                    ? 'active'
                    : 'disabled';
              return (
                <tr key={chg.id}>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{chg.target_email_masked}</td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{chg.action_type}</td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{oldDisplay}</td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{newDisplay}</td>
                  <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{chg.requested_by_user_id}</td>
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
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
};
