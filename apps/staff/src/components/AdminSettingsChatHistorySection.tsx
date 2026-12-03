import React, { useCallback, useEffect, useState } from 'react';
import {
  ChatHistoryMetadataItem,
  ChatUnmaskedConversationResponse,
  fetchChatHistoryMetadata,
  Language,
  stepUpChatHistoryUnmask,
  translations,
  viewUnmaskedChatHistory,
} from '@shared/index';

interface AdminSettingsChatHistorySectionProps {
  lang: Language;
  onError: (msg: string | null) => void;
  onStatus: (msg: string | null) => void;
}

export const AdminSettingsChatHistorySection: React.FC<AdminSettingsChatHistorySectionProps> = ({
  lang,
  onError,
  onStatus,
}) => {
  const t = translations[lang];
  const [items, setItems] = useState<ChatHistoryMetadataItem[]>([]);
  const [chatMfaCode, setChatMfaCode] = useState('');
  const [statedReason, setStatedReason] = useState('');
  const [chatUnmaskToken, setChatUnmaskToken] = useState<string | null>(null);
  const [authorizedReason, setAuthorizedReason] = useState<string>('');
  const [unmasked, setUnmasked] = useState<ChatUnmaskedConversationResponse | null>(null);

  const loadMetadata = useCallback(async () => {
    try {
      const page = await fetchChatHistoryMetadata({ page: 1, page_size: 15 });
      setItems(Array.isArray(page?.items) ? page.items : []);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to load chat metadata');
    }
  }, [onError]);

  useEffect(() => {
    void loadMetadata();
  }, [loadMetadata]);

  const handleChatStepUp = async (e: React.FormEvent) => {
    e.preventDefault();
    onError(null);
    onStatus(null);
    try {
      const res = await stepUpChatHistoryUnmask(chatMfaCode, statedReason);
      setChatUnmaskToken(res.chat_stepup_token);
      setAuthorizedReason(res.stated_reason);
      setChatMfaCode('');
      onStatus(`${t.chatUnmaskedHeader}: ${res.stated_reason}`);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Chat unmask authorization failed');
    }
  };

  const handleViewText = async (conversationId: string) => {
    if (!chatUnmaskToken) {
      onError(t.chatUnmaskTitle);
      return;
    }
    onError(null);
    try {
      const res = await viewUnmaskedChatHistory(conversationId, authorizedReason, chatUnmaskToken);
      setUnmasked(res);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to view conversation transcript');
    }
  };

  const align = lang === 'ar' ? 'right' : 'left';

  return (
    <div aria-label="admin-settings-chat-history-section" style={{ marginBottom: 16 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
        <h4 style={{ margin: 0 }}>{t.chatHistoryTitle}</h4>
        <span style={{ fontSize: 12, color: '#0b1d33', fontWeight: 600 }}>{t.chatMetadataNotice}</span>
      </div>

      {/* Metadata Table (No message text) */}
      {items.length === 0 ? (
        <p style={{ color: '#64748b', fontSize: 13 }}>{t.noChatConversations}</p>
      ) : (
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, marginBottom: 16 }}>
          <thead>
            <tr style={{ background: '#f8fafc', textAlign: align }}>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>ID</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colChannel}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colStatus}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colMessageCount}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colFlaggedCount}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colFirstMessage}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colLastMessage}</th>
              <th style={{ padding: 8, borderBottom: '1px solid #cbd5e1' }}>{t.colDetails}</th>
            </tr>
          </thead>
          <tbody>
            {items.map((c) => (
              <tr key={c.conversation_id}>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{c.conversation_id}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{c.channel}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{c.status}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{c.message_count}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{c.flagged_count}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{c.first_message_at || '—'}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>{c.last_message_at || '—'}</td>
                <td style={{ padding: 8, borderBottom: '1px solid #e2e8f0' }}>
                  <button
                    type="button"
                    disabled={!chatUnmaskToken}
                    onClick={() => void handleViewText(c.conversation_id)}
                    style={{
                      background: chatUnmaskToken ? '#0b1d33' : '#94a3b8',
                      color: '#ffffff',
                      border: 'none',
                      borderRadius: 4,
                      padding: '4px 10px',
                      cursor: chatUnmaskToken ? 'pointer' : 'not-allowed',
                    }}
                  >
                    {t.viewChatTextButton}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {/* Separate Step-Up + Stated Reason Form to Unmask Chat Message Text */}
      <form
        onSubmit={(e) => void handleChatStepUp(e)}
        aria-label="chat-unmask-stepup-form"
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
        <div style={{ flex: '1 1 240px' }}>
          <strong style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>{t.chatUnmaskTitle}</strong>
          <label htmlFor="chat-stated-reason" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
            {t.chatStatedReasonLabel}
          </label>
          <input
            id="chat-stated-reason"
            value={statedReason}
            onChange={(e) => setStatedReason(e.target.value)}
            required
            style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px', width: '100%' }}
          />
        </div>
        <div>
          <label htmlFor="chat-mfa-code" style={{ display: 'block', fontSize: 12, marginBottom: 4 }}>
            {t.chatMfaCodeLabel}
          </label>
          <input
            id="chat-mfa-code"
            type="password"
            value={chatMfaCode}
            onChange={(e) => setChatMfaCode(e.target.value)}
            required
            style={{ border: '1px solid #cbd5e1', borderRadius: 4, padding: '6px 8px', width: 170 }}
          />
        </div>
        <button
          type="submit"
          style={{
            background: '#991b1b',
            color: '#ffffff',
            border: 'none',
            borderRadius: 6,
            padding: '7px 14px',
            cursor: 'pointer',
            fontWeight: 600,
          }}
        >
          {t.unlockChatTextButton}
        </button>
      </form>

      {unmasked && (
        <div
          aria-label="chat-unmasked-transcript"
          style={{
            border: '1px solid #fca5a5',
            background: '#fff5f5',
            borderRadius: 8,
            padding: 12,
          }}
        >
          <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 6 }}>
            {t.chatUnmaskedHeader}: {unmasked.conversation_id} — {unmasked.stated_reason}
          </div>
          <ul style={{ margin: 0, paddingInlineStart: 18, fontSize: 13 }}>
            {unmasked.messages.map((m) => (
              <li key={m.id} style={{ marginBottom: 4 }}>
                <strong>[{m.sender_type}]</strong> {m.content}{' '}
                <small style={{ color: '#64748b' }}>({m.created_at})</small>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};
