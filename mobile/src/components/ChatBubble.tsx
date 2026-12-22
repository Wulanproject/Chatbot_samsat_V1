import React from 'react';
import { Linking, Platform, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../theme/colors';
import { ChatMessage } from '../types/chat';

interface ChatBubbleProps {
  message: ChatMessage;
  showNlpDebug: boolean;
  onSelectQuery?: (query: string) => void;
  disabled?: boolean;
  isSpeaking?: boolean;
  onToggleSpeak?: (messageId: string, text: string) => void;
}

const CLICKABLE_MENU_INTENTS = new Set([
  'salam',
  'menu_layanan',
  'fallback',
  'info_cek_fisik',
]);

const SERVICE_LINK_RULES: { match: RegExp; query: string }[] = [
  { match: /pajak tahunan/i, query: 'Apa syarat pajak tahunan?' },
  {
    match: /perpanjangan stnk 5 tahunan/i,
    query: 'Apa syarat perpanjangan STNK 5 tahunan ganti pelat?',
  },
  {
    match: /balik nama kendaraan/i,
    query: 'Apa syarat balik nama kendaraan BBN?',
  },
  { match: /stnk hilang/i, query: 'Apa syarat mengurus STNK hilang?' },
  { match: /mutasi keluar/i, query: 'Apa syarat mutasi keluar kendaraan?' },
];

const WHATSAPP_NUMBER = '0811-2230-1818';
const WHATSAPP_URL = 'https://wa.me/6281122301818';

function matchClickableService(
  line: string,
  allowServiceLinks: boolean
): { label: string; query: string } | null {
  if (!allowServiceLinks) {
    return null;
  }
  const trimmed = line.trim();
  // Hanya ubah baris daftar menu layanan singkat (awalan • atau 1.-5.), bukan paragraf penjelasan
  if (!/^(?:•|[1-5]\.)\s+/.test(trimmed)) {
    return null;
  }
  if (trimmed.length > 95 || /:\s/.test(trimmed)) {
    return null;
  }
  if (/\b(asli|fotokopi|ktp|bpkb|kuitansi|kwitansi|sktlk|skkp|map)\b/i.test(trimmed)) {
    return null;
  }

  for (const rule of SERVICE_LINK_RULES) {
    if (rule.match.test(trimmed)) {
      const cleanLabel = trimmed
        .replace(/^(?:•|[1-5]\.)\s+/, '')
        .replace(/\*\*/g, '');
      return { label: cleanLabel, query: rule.query };
    }
  }
  return null;
}

/**
 * Merender teks markdown sederhana (**bold**, *italic*, dan `code`) serta tautan WhatsApp resmi.
 */
const FormattedText: React.FC<{ text: string; isUser: boolean }> = ({
  text,
  isUser,
}) => {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g);
  return (
    <Text style={[styles.messageText, isUser ? styles.userText : styles.botText]}>
      {parts.map((part, idx) => {
        if (part.startsWith('`') && part.endsWith('`')) {
          const codeText = part.slice(1, -1);
          if (codeText === WHATSAPP_NUMBER) {
            return (
              <Text
                key={idx}
                style={[styles.codeText, styles.linkText]}
                onPress={() => {
                  void Linking.openURL(WHATSAPP_URL);
                }}
              >
                {codeText}
              </Text>
            );
          }
          return (
            <Text
              key={idx}
              style={[styles.codeText, isUser && styles.userCodeText]}
            >
              {codeText}
            </Text>
          );
        }
        if (part.startsWith('**') && part.endsWith('**')) {
          return (
            <Text key={idx} style={{ fontWeight: '700' }}>
              {part.slice(2, -2)}
            </Text>
          );
        }
        if (part.startsWith('*') && part.endsWith('*')) {
          return (
            <Text key={idx} style={{ fontStyle: 'italic' }}>
              {part.slice(1, -1)}
            </Text>
          );
        }
        return <Text key={idx}>{part}</Text>;
      })}
    </Text>
  );
};

const BotRichContent: React.FC<{
  text: string;
  allowServiceLinks: boolean;
  onSelectQuery?: (query: string) => void;
  disabled?: boolean;
}> = ({ text, allowServiceLinks, onSelectQuery, disabled }) => {
  if (!onSelectQuery || !allowServiceLinks) {
    return <FormattedText text={text} isUser={false} />;
  }

  const lines = text.split('\n');
  const blocks: Array<
    | { type: 'text'; content: string }
    | { type: 'service'; label: string; query: string }
  > = [];

  let textBuffer: string[] = [];
  const flushText = () => {
    if (textBuffer.length > 0) {
      const joined = textBuffer.join('\n').trim();
      if (joined) {
        blocks.push({ type: 'text', content: joined });
      }
      textBuffer = [];
    }
  };

  for (const line of lines) {
    const matched = matchClickableService(line, allowServiceLinks);
    if (matched) {
      flushText();
      blocks.push({ type: 'service', label: matched.label, query: matched.query });
    } else {
      textBuffer.push(line);
    }
  }
  flushText();

  return (
    <View style={styles.richContainer}>
      {blocks.map((block, idx) => {
        if (block.type === 'text') {
          return <FormattedText key={idx} text={block.content} isUser={false} />;
        }
        return (
          <TouchableOpacity
            key={idx}
            style={[styles.serviceLinkBtn, disabled && styles.serviceLinkDisabled]}
            onPress={() => onSelectQuery(block.query)}
            disabled={disabled}
            activeOpacity={0.75}
          >
            <Text style={styles.serviceLinkText}>{block.label}</Text>
            <Ionicons name="chevron-forward" size={16} color={COLORS.primary} />
          </TouchableOpacity>
        );
      })}
    </View>
  );
};

export const ChatBubble: React.FC<ChatBubbleProps> = ({
  message,
  showNlpDebug,
  onSelectQuery,
  disabled,
  isSpeaking,
  onToggleSpeak,
}) => {
  const isUser = message.sender === 'user';
  const allowServiceLinks =
    message.id === 'welcome-1' ||
    (message.meta !== undefined && CLICKABLE_MENU_INTENTS.has(message.meta.intent));

  return (
    <View style={[styles.row, isUser ? styles.rowUser : styles.rowBot]}>
      <View
        style={[
          styles.bubble,
          isUser ? styles.userBubble : styles.botBubble,
          message.isError && styles.errorBubble,
        ]}
      >
        {isUser ? (
          <FormattedText text={message.text} isUser />
        ) : (
          <BotRichContent
            text={message.text}
            allowServiceLinks={allowServiceLinks}
            onSelectQuery={onSelectQuery}
            disabled={disabled}
          />
        )}

        {!isUser && showNlpDebug && message.meta && (
          <View style={styles.nlpBox}>
            <Text style={styles.nlpTitle}>
              Analisis Sastrawi &amp; Klasifikasi SVM
            </Text>
            <Text style={styles.nlpLine}>
              <Text style={styles.nlpKey}>Intent: </Text>
              {message.meta.intent} ({(message.meta.confidence * 100).toFixed(1)}%)
            </Text>
            <Text style={styles.nlpLine}>
              <Text style={styles.nlpKey}>Normalisasi: </Text>
              {message.meta.preprocessing.normalized || '-'}
            </Text>
            <Text style={styles.nlpLine}>
              <Text style={styles.nlpKey}>Stopword Removed: </Text>
              {message.meta.preprocessing.filtered_tokens.join(', ') || '-'}
            </Text>
            <Text style={styles.nlpLine}>
              <Text style={styles.nlpKey}>Stemming Sastrawi: </Text>
              {message.meta.preprocessing.final_text || '-'}
            </Text>
            {message.meta.top_predictions.length > 0 && (
              <View style={styles.topPredBox}>
                <Text style={styles.nlpKey}>Top-3 Prediksi SVM:</Text>
                {message.meta.top_predictions.map((pred, idx) => (
                  <Text key={`${pred.intent}-${idx}`} style={styles.topPredLine}>
                    {idx + 1}. {pred.intent} — {(pred.confidence * 100).toFixed(1)}%
                  </Text>
                ))}
              </View>
            )}
          </View>
        )}

        <View style={styles.footerRow}>
          {!isUser && message.meta && (
            <View
              style={[
                styles.intentPill,
                message.meta.is_fallback && styles.fallbackPill,
              ]}
            >
              <Text
                style={[
                  styles.intentPillText,
                  message.meta.is_fallback && styles.fallbackPillText,
                ]}
              >
                {message.meta.label}
              </Text>
            </View>
          )}
          {!isUser && !message.isError && onToggleSpeak && (
            <TouchableOpacity
              style={[styles.speakBtn, isSpeaking && styles.speakBtnActive]}
              onPress={() => onToggleSpeak(message.id, message.text)}
              activeOpacity={0.75}
              accessibilityLabel={
                isSpeaking ? 'Hentikan suara' : 'Bacakan jawaban'
              }
            >
              <Ionicons
                name={isSpeaking ? 'stop-circle-outline' : 'volume-high-outline'}
                size={13.5}
                color={isSpeaking ? '#FFFFFF' : COLORS.primary}
              />
              <Text
                style={[
                  styles.speakBtnText,
                  isSpeaking && styles.speakBtnTextActive,
                ]}
              >
                {isSpeaking ? 'Stop' : 'Bacakan'}
              </Text>
            </TouchableOpacity>
          )}
          <View style={styles.timestampRow}>
            {isUser && message.isVoice && (
              <Ionicons
                name="mic"
                size={11.5}
                color="#BFDBFE"
                style={{ marginRight: 3 }}
              />
            )}
            <Text
              style={[
                styles.timestamp,
                isUser ? styles.timestampUser : styles.timestampBot,
              ]}
            >
              {message.timestamp}
            </Text>
          </View>
        </View>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  row: {
    marginVertical: 5,
    paddingHorizontal: 12,
    flexDirection: 'row',
  },
  rowUser: {
    justifyContent: 'flex-end',
  },
  rowBot: {
    justifyContent: 'flex-start',
  },
  bubble: {
    maxWidth: '86%',
    borderRadius: 16,
    paddingHorizontal: 14,
    paddingVertical: 10,
  },
  userBubble: {
    backgroundColor: COLORS.userBubble,
    borderBottomRightRadius: 4,
  },
  botBubble: {
    backgroundColor: COLORS.botBubble,
    borderBottomLeftRadius: 4,
    borderWidth: 1,
    borderColor: COLORS.border,
    shadowColor: '#0F172A',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.05,
    shadowRadius: 3,
    elevation: 1,
  },
  errorBubble: {
    backgroundColor: COLORS.dangerSoft,
    borderColor: '#FCA5A5',
  },
  richContainer: {
    gap: 6,
  },
  serviceLinkBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: COLORS.primaryLight,
    borderWidth: 1,
    borderColor: '#BFDBFE',
    borderRadius: 10,
    paddingHorizontal: 11,
    paddingVertical: 8,
    gap: 8,
  },
  serviceLinkDisabled: {
    opacity: 0.55,
  },
  serviceLinkText: {
    flex: 1,
    fontSize: 13.5,
    fontWeight: '600',
    color: COLORS.primaryDark,
  },
  messageText: {
    fontSize: 14.2,
    lineHeight: 20.5,
  },
  userText: {
    color: '#FFFFFF',
  },
  botText: {
    color: COLORS.textPrimary,
  },
  codeText: {
    fontFamily: Platform.select({
      ios: 'Menlo',
      android: 'monospace',
      default: 'monospace',
    }),
    fontSize: 13,
    backgroundColor: '#F1F5F9',
    color: COLORS.primaryDark,
  },
  userCodeText: {
    backgroundColor: 'rgba(255,255,255,0.18)',
    color: '#FFFFFF',
  },
  linkText: {
    color: '#0369A1',
    textDecorationLine: 'underline',
    fontWeight: '700',
  },
  nlpBox: {
    marginTop: 10,
    padding: 9,
    borderRadius: 10,
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#CBD5E1',
  },
  nlpTitle: {
    fontSize: 11.5,
    fontWeight: '700',
    color: COLORS.primary,
    marginBottom: 4,
  },
  nlpLine: {
    fontSize: 11.2,
    color: COLORS.textSecondary,
    lineHeight: 16,
  },
  nlpKey: {
    fontWeight: '700',
    color: COLORS.textPrimary,
    fontSize: 11.2,
  },
  topPredBox: {
    marginTop: 5,
    paddingTop: 5,
    borderTopWidth: 1,
    borderTopColor: '#E2E8F0',
  },
  topPredLine: {
    fontSize: 10.8,
    color: COLORS.textSecondary,
    lineHeight: 15,
    paddingLeft: 4,
  },
  footerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: 6,
    gap: 8,
    flexWrap: 'wrap',
  },
  intentPill: {
    backgroundColor: COLORS.primaryLight,
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 6,
  },
  intentPillText: {
    fontSize: 10.5,
    fontWeight: '600',
    color: COLORS.primary,
  },
  fallbackPill: {
    backgroundColor: COLORS.warningSoft,
  },
  fallbackPillText: {
    color: COLORS.warning,
  },
  speakBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 10,
    backgroundColor: '#EFF6FF',
    borderWidth: 1,
    borderColor: '#BFDBFE',
  },
  speakBtnActive: {
    backgroundColor: COLORS.danger,
    borderColor: COLORS.danger,
  },
  speakBtnText: {
    fontSize: 10.5,
    fontWeight: '600',
    color: COLORS.primary,
  },
  speakBtnTextActive: {
    color: '#FFFFFF',
  },
  timestampRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginLeft: 'auto',
  },
  timestamp: {
    fontSize: 10.5,
  },
  timestampUser: {
    color: '#BFDBFE',
  },
  timestampBot: {
    color: COLORS.textMuted,
  },
});
