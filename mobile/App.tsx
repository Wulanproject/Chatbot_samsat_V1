import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  FlatList,
  KeyboardAvoidingView,
  Platform,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  TextInputKeyPressEvent,
  TouchableOpacity,
  useWindowDimensions,
  View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import { ChatBubble } from './src/components/ChatBubble';
import { Header } from './src/components/Header';
import { InstallBanner } from './src/components/InstallBanner';
import { QuickActions } from './src/components/QuickActions';
import { ServerConfigModal } from './src/components/ServerConfigModal';
import { TypingIndicator } from './src/components/TypingIndicator';
import { VoiceWaveform } from './src/components/VoiceWaveform';
import {
  ApiHttpError,
  checkBackendHealth,
  getDefaultBaseUrl,
  sendChatMessage,
  sendVoiceChat,
} from './src/services/api';
import { useVoiceInput } from './src/hooks/useVoiceInput';
import { useTextToSpeech } from './src/hooks/useTextToSpeech';
import { usePwaInstall } from './src/hooks/usePwaInstall';
import { loadSettings, saveSettings } from './src/utils/storage';
import { COLORS } from './src/theme/colors';
import { ChatApiResponse, ChatMessage } from './src/types/chat';

function formatTime(): string {
  const now = new Date();
  return now.toLocaleTimeString('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
  });
}

function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

function createWelcomeMessage(): ChatMessage {
  return {
    id: 'welcome-1',
    sender: 'bot',
    timestamp: formatTime(),
    text:
      'Selamat datang di **Asisten Virtual Layanan Administrasi Kendaraan Bermotor Samsat Sumber Kabupaten Cirebon**.\n\n' +
      'Saya siap membantu Anda mengecek informasi persyaratan layanan berikut secara cepat. Silakan pilih salah satu layanan:\n' +
      '• Pajak Tahunan\n' +
      '• Perpanjangan STNK 5 Tahunan (Ganti Pelat)\n' +
      '• Balik Nama Kendaraan (BBN)\n' +
      '• STNK Hilang\n' +
      '• Mutasi Keluar\n\n' +
      'Ketuk layanan di atas, pilih tombol cepat di bawah, atau ketik pertanyaan Anda secara langsung.',
  };
}

function MainChatScreen() {
  const { width } = useWindowDimensions();
  const isDesktopWebPreview = Platform.OS === 'web' && width >= 520;

  const [baseUrl, setBaseUrl] = useState<string>(getDefaultBaseUrl());
  const [settingsLoaded, setSettingsLoaded] = useState<boolean>(false);
  const [isConnected, setIsConnected] = useState<boolean>(false);
  const [messages, setMessages] = useState<ChatMessage[]>([createWelcomeMessage()]);
  const [inputText, setInputText] = useState<string>('');
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [loadingLabel, setLoadingLabel] = useState<string>(
    'Sedang mencari informasi persyaratan...'
  );
  const [showNlpDebug, setShowNlpDebug] = useState<boolean>(false);
  const [autoSpeak, setAutoSpeak] = useState<boolean>(false);
  const [settingsOpen, setSettingsOpen] = useState<boolean>(false);

  const flatListRef = useRef<FlatList<ChatMessage>>(null);
  const msgCounterRef = useRef<number>(1);
  const { speakingMessageId, speak, stop: stopSpeaking } = useTextToSpeech();
  const pwaInstall = usePwaInstall();

  const nextId = useCallback((prefix: string): string => {
    msgCounterRef.current += 1;
    return `${prefix}-${Date.now()}-${msgCounterRef.current}`;
  }, []);

  const buildBotMessage = useCallback(
    (res: ChatApiResponse): ChatMessage => {
      return {
        id: nextId('bot'),
        sender: 'bot',
        text: res.reply,
        timestamp: formatTime(),
        animateTyping: true,
        meta: {
          intent: res.intent,
          label: res.label,
          confidence: res.confidence,
          is_fallback: res.is_fallback,
          top_predictions: res.top_predictions,
          preprocessing: res.preprocessing,
        },
      };
    },
    [nextId]
  );

  const handleTypingComplete = useCallback((messageId: string) => {
    setMessages((prev) =>
      prev.map((m) =>
        m.id === messageId && m.animateTyping
          ? { ...m, animateTyping: false }
          : m
      )
    );
  }, []);

  const handleTypingProgress = useCallback(() => {
    flatListRef.current?.scrollToEnd({ animated: false });
  }, []);

  const appendErrorMessage = useCallback(
    (errorText: string) => {
      const errMsg: ChatMessage = {
        id: nextId('err'),
        sender: 'bot',
        isError: true,
        timestamp: formatTime(),
        text: errorText,
      };
      setMessages((prev) => [...prev, errMsg]);
    },
    [nextId]
  );

  const verifyConnection = useCallback(async (targetUrl: string) => {
    try {
      const health = await checkBackendHealth(targetUrl);
      setIsConnected(health.status === 'ok' && health.model_loaded);
    } catch {
      setIsConnected(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    void (async () => {
      const saved = await loadSettings();
      if (!active) return;
      if (saved.baseUrl) {
        setBaseUrl(saved.baseUrl);
      }
      if (typeof saved.autoSpeak === 'boolean') {
        setAutoSpeak(saved.autoSpeak);
      }
      if (typeof saved.showNlpDebug === 'boolean') {
        setShowNlpDebug(saved.showNlpDebug);
      }
      setSettingsLoaded(true);
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!settingsLoaded) return;
    void verifyConnection(baseUrl);
  }, [baseUrl, settingsLoaded, verifyConnection]);

  const handleSend = useCallback(
    async (customText?: string, isVoice = false) => {
      const query = (customText ?? inputText).trim();
      if (!query || isLoading) return;

      if (!customText) {
        setInputText('');
      }

      const userMsg: ChatMessage = {
        id: nextId('user'),
        sender: 'user',
        text: query,
        timestamp: formatTime(),
        isVoice,
      };

      setMessages((prev) => [
        ...prev.map((m) => (m.animateTyping ? { ...m, animateTyping: false } : m)),
        userMsg,
      ]);
      setLoadingLabel('Sedang mengetik...');
      setIsLoading(true);

      try {
        const res = await sendChatMessage(baseUrl, query);
        setIsConnected(true);
        const botMsg = buildBotMessage(res);
        setMessages((prev) => [...prev, botMsg]);
        if (autoSpeak) {
          speak(botMsg.id, botMsg.text);
        }
      } catch (err) {
        if (err instanceof ApiHttpError) {
          setIsConnected(true);
          appendErrorMessage(
            `Terjadi kesalahan dari server (**HTTP ${err.status}**): ${err.message}`
          );
        } else {
          setIsConnected(false);
          appendErrorMessage(
            `Tidak dapat terhubung ke server backend (**${baseUrl}**).\n\n` +
              'Pastikan backend FastAPI sudah dijalankan (`python run.py`) dan sesuaikan alamat IP melalui tombol Pengaturan (ikon roda gigi di kanan atas).'
          );
        }
      } finally {
        setIsLoading(false);
      }
    },
    [
      appendErrorMessage,
      autoSpeak,
      baseUrl,
      buildBotMessage,
      inputText,
      isLoading,
      nextId,
      speak,
    ]
  );

  const handleVoiceAudio = useCallback(
    async (audioUri: string) => {
      if (isLoading) return;
      setLoadingLabel('Mengubah suara menjadi teks...');
      setIsLoading(true);

      try {
        const res = await sendVoiceChat(baseUrl, audioUri);
        setIsConnected(true);
        const userMsg: ChatMessage = {
          id: nextId('user'),
          sender: 'user',
          text: res.transcript,
          timestamp: formatTime(),
          isVoice: true,
        };
        const botMsg = buildBotMessage(res);
        setMessages((prev) => [
          ...prev.map((m) => (m.animateTyping ? { ...m, animateTyping: false } : m)),
          userMsg,
          botMsg,
        ]);
        if (autoSpeak) {
          speak(botMsg.id, botMsg.text);
        }
      } catch (err) {
        if (err instanceof ApiHttpError) {
          setIsConnected(true);
          appendErrorMessage(err.message);
        } else {
          setIsConnected(false);
          appendErrorMessage(
            `Tidak dapat terhubung ke server backend (**${baseUrl}**) saat memproses rekaman suara.\n\n` +
              'Pastikan backend FastAPI berjalan dan koneksi jaringan stabil.'
          );
        }
      } finally {
        setIsLoading(false);
      }
    },
    [
      appendErrorMessage,
      autoSpeak,
      baseUrl,
      buildBotMessage,
      isLoading,
      nextId,
      speak,
    ]
  );

  const { isListening, recordingSeconds, audioLevels, toggleVoice, cancelVoice } =
    useVoiceInput({
      onInterimText: (text) => setInputText(text),
      onFinalText: (text) => {
        void handleSend(text, true);
      },
      onAudioRecorded: (uri) => {
        void handleVoiceAudio(uri);
      },
      onError: (msg) => {
        appendErrorMessage(msg);
      },
    });

  const handleMicPress = () => {
    if (!isListening) {
      stopSpeaking();
    }
    void toggleVoice();
  };

  const handleReset = () => {
    stopSpeaking();
    setMessages([createWelcomeMessage()]);
  };

  const handleToggleAutoSpeak = () => {
    setAutoSpeak((prev) => {
      const next = !prev;
      if (!next) {
        stopSpeaking();
      }
      void saveSettings({ autoSpeak: next });
      return next;
    });
  };

  const handleToggleNlpDebug = () => {
    setShowNlpDebug((prev) => {
      const next = !prev;
      void saveSettings({ showNlpDebug: next });
      return next;
    });
  };

  const handleKeyPress = (event: TextInputKeyPressEvent) => {
    if (Platform.OS !== 'web') return;
    const native = event.nativeEvent as TextInputKeyPressEvent['nativeEvent'] & {
      shiftKey?: boolean;
    };
    if (native.key === 'Enter' && !native.shiftKey) {
      const maybePrevent = event as unknown as { preventDefault?: () => void };
      maybePrevent.preventDefault?.();
      void handleSend();
    }
  };

  const appContent = (
    <SafeAreaView style={styles.safeArea} edges={['top', 'bottom']}>
      <StatusBar barStyle="light-content" />

      <Header
        isConnected={isConnected}
        showNlpDebug={showNlpDebug}
        autoSpeak={autoSpeak}
        onToggleNlpDebug={handleToggleNlpDebug}
        onToggleAutoSpeak={handleToggleAutoSpeak}
        onOpenSettings={() => setSettingsOpen(true)}
        onResetChat={handleReset}
        onRetryConnection={() => {
          void verifyConnection(baseUrl);
        }}
      />

      <InstallBanner
        canInstall={pwaInstall.canInstall}
        isIosSafari={pwaInstall.isIosSafari}
        dismissed={pwaInstall.dismissed}
        onInstall={() => {
          void pwaInstall.promptInstall();
        }}
        onDismiss={pwaInstall.dismiss}
      />

      <KeyboardAvoidingView
        style={styles.chatContainer}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        keyboardVerticalOffset={Platform.OS === 'ios' ? 0 : 20}
      >
        <FlatList
          ref={flatListRef}
          data={messages}
          keyExtractor={(item) => item.id}
          renderItem={({ item }) => (
            <ChatBubble
              message={item}
              showNlpDebug={showNlpDebug}
              onSelectQuery={(q) => {
                void handleSend(q);
              }}
              disabled={isLoading}
              isSpeaking={speakingMessageId === item.id}
              onToggleSpeak={(id, txt) => speak(id, txt)}
              onTypingComplete={handleTypingComplete}
              onTypingProgress={handleTypingProgress}
            />
          )}
          ListFooterComponent={
            isLoading ? <TypingIndicator label={loadingLabel} /> : undefined
          }
          contentContainerStyle={styles.listContent}
          onContentSizeChange={() =>
            flatListRef.current?.scrollToEnd({ animated: true })
          }
          onLayout={() =>
            flatListRef.current?.scrollToEnd({ animated: false })
          }
        />

        {isListening && Platform.OS === 'web' && inputText.trim().length > 0 && (
          <View style={styles.interimBar}>
            <Ionicons name="mic-outline" size={14} color={COLORS.primary} />
            <Text style={styles.interimText} numberOfLines={2}>
              {inputText}
            </Text>
          </View>
        )}

        <QuickActions
          onSelectQuery={(q) => {
            void handleSend(q);
          }}
          disabled={isLoading || isListening}
        />

        <View style={styles.inputBar}>
          {isListening ? (
            <View style={styles.voicePill}>
              <TouchableOpacity
                style={styles.voiceCancelBtn}
                onPress={() => {
                  void cancelVoice();
                }}
                accessibilityLabel="Batalkan rekaman suara"
              >
                <Ionicons name="close" size={19} color={COLORS.textSecondary} />
              </TouchableOpacity>
              <VoiceWaveform levels={audioLevels} />
              {Platform.OS !== 'web' && (
                <Text style={styles.voiceTimer}>
                  {formatDuration(recordingSeconds)}
                </Text>
              )}
              <TouchableOpacity
                style={[
                  styles.voiceSendBtn,
                  isLoading && styles.sendBtnDisabled,
                ]}
                onPress={handleMicPress}
                disabled={isLoading}
                accessibilityLabel="Kirim pertanyaan suara"
              >
                <Ionicons name="send" size={16} color="#FFFFFF" />
              </TouchableOpacity>
            </View>
          ) : (
            <>
              <TextInput
                style={styles.textInput}
                value={inputText}
                onChangeText={setInputText}
                placeholder="Ketik atau tekan mikrofon untuk bertanya..."
                placeholderTextColor={COLORS.textMuted}
                multiline
                maxLength={1500}
                onKeyPress={handleKeyPress}
                onSubmitEditing={() => {
                  void handleSend();
                }}
              />
              {inputText.trim().length > 0 ? (
                <TouchableOpacity
                  style={[styles.sendBtn, isLoading && styles.sendBtnDisabled]}
                  onPress={() => {
                    void handleSend();
                  }}
                  disabled={isLoading}
                  accessibilityLabel="Kirim pertanyaan"
                >
                  <Ionicons name="send" size={18} color="#FFFFFF" />
                </TouchableOpacity>
              ) : (
                <TouchableOpacity
                  style={[styles.micBtn, isLoading && styles.sendBtnDisabled]}
                  onPress={handleMicPress}
                  disabled={isLoading}
                  accessibilityLabel="Tanya dengan suara"
                >
                  <Ionicons name="mic" size={19} color="#FFFFFF" />
                </TouchableOpacity>
              )}
            </>
          )}
        </View>
      </KeyboardAvoidingView>

      <ServerConfigModal
        visible={settingsOpen}
        currentUrl={baseUrl}
        onClose={() => setSettingsOpen(false)}
        onSave={(newUrl) => {
          setBaseUrl(newUrl);
          void saveSettings({ baseUrl: newUrl });
          setSettingsOpen(false);
          void verifyConnection(newUrl);
        }}
      />
    </SafeAreaView>
  );

  if (isDesktopWebPreview) {
    return (
      <View style={styles.webBackdrop}>
        <View style={styles.phoneFrame}>
          <View style={styles.phoneNotchBar}>
            <View style={styles.phoneSpeaker} />
          </View>
          <View style={styles.phoneScreen}>{appContent}</View>
          <View style={styles.phoneHomeBar}>
            <View style={styles.phoneHomeIndicator} />
          </View>
        </View>
      </View>
    );
  }

  return appContent;
}

export default function App() {
  return (
    <SafeAreaProvider>
      <MainChatScreen />
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  webBackdrop: {
    flex: 1,
    backgroundColor: '#E2E8F0',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 16,
  },
  phoneFrame: {
    width: 412,
    height: '100%',
    maxHeight: 840,
    backgroundColor: '#0F172A',
    borderRadius: 36,
    paddingHorizontal: 10,
    paddingTop: 10,
    paddingBottom: 8,
    shadowColor: '#0F172A',
    shadowOffset: { width: 0, height: 14 },
    shadowOpacity: 0.25,
    shadowRadius: 28,
    elevation: 16,
  },
  phoneNotchBar: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingBottom: 8,
  },
  phoneSpeaker: {
    width: 68,
    height: 5,
    borderRadius: 3,
    backgroundColor: '#334155',
  },
  phoneScreen: {
    flex: 1,
    borderRadius: 24,
    overflow: 'hidden',
    backgroundColor: COLORS.background,
  },
  phoneHomeBar: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingTop: 8,
  },
  phoneHomeIndicator: {
    width: 110,
    height: 4,
    borderRadius: 2,
    backgroundColor: '#475569',
  },
  safeArea: {
    flex: 1,
    backgroundColor: COLORS.primary,
  },
  chatContainer: {
    flex: 1,
    backgroundColor: COLORS.background,
  },
  listContent: {
    paddingVertical: 10,
    paddingBottom: 16,
  },
  interimBar: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.primaryLight,
    paddingHorizontal: 14,
    paddingVertical: 7,
    gap: 7,
    borderTopWidth: 1,
    borderTopColor: '#BFDBFE',
  },
  interimText: {
    flex: 1,
    fontSize: 12.5,
    color: COLORS.primaryDark,
    fontStyle: 'italic',
  },
  voicePill: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    height: 44,
    backgroundColor: '#EFF6FF',
    borderWidth: 1,
    borderColor: '#BFDBFE',
    borderRadius: 22,
    paddingHorizontal: 6,
    gap: 6,
  },
  voiceCancelBtn: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
  },
  voiceTimer: {
    fontSize: 12,
    fontWeight: '600',
    color: COLORS.primaryDark,
    fontVariant: ['tabular-nums'],
    paddingRight: 2,
  },
  voiceSendBtn: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: COLORS.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  inputBar: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    backgroundColor: COLORS.surface,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
    paddingHorizontal: 12,
    paddingVertical: 8,
    gap: 8,
  },
  textInput: {
    flex: 1,
    minHeight: 42,
    maxHeight: 110,
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 22,
    paddingHorizontal: 16,
    paddingVertical: 10,
    fontSize: 14.5,
    color: COLORS.textPrimary,
  },
  micBtn: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: '#0284C7',
    alignItems: 'center',
    justifyContent: 'center',
  },
  sendBtn: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: COLORS.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sendBtnDisabled: {
    backgroundColor: COLORS.textMuted,
  },
});
