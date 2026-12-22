import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Platform,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  useWindowDimensions,
  View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import { ChatBubble } from './src/components/ChatBubble';
import { Header } from './src/components/Header';
import { QuickActions } from './src/components/QuickActions';
import { ServerConfigModal } from './src/components/ServerConfigModal';
import {
  checkBackendHealth,
  getDefaultBaseUrl,
  sendChatMessage,
  sendVoiceChat,
} from './src/services/api';
import { useVoiceInput } from './src/hooks/useVoiceInput';
import { useTextToSpeech } from './src/hooks/useTextToSpeech';
import { COLORS } from './src/theme/colors';
import { ChatApiResponse, ChatMessage } from './src/types/chat';

function formatTime(): string {
  const now = new Date();
  return now.toLocaleTimeString('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
  });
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
  const [isConnected, setIsConnected] = useState<boolean>(false);
  const [messages, setMessages] = useState<ChatMessage[]>([createWelcomeMessage()]);
  const [inputText, setInputText] = useState<string>('');
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [loadingLabel, setLoadingLabel] = useState<string>(
    'Sedang mencari informasi persyaratan...'
  );
  const [showNlpDebug, setShowNlpDebug] = useState<boolean>(false);
  const [autoSpeak, setAutoSpeak] = useState<boolean>(true);
  const [settingsOpen, setSettingsOpen] = useState<boolean>(false);

  const flatListRef = useRef<FlatList<ChatMessage>>(null);
  const { speakingMessageId, speak, stop: stopSpeaking } = useTextToSpeech();

  const buildBotMessage = useCallback((res: ChatApiResponse): ChatMessage => {
    return {
      id: `bot-${Date.now()}`,
      sender: 'bot',
      text: res.reply,
      timestamp: formatTime(),
      meta: {
        intent: res.intent,
        label: res.label,
        confidence: res.confidence,
        is_fallback: res.is_fallback,
        top_predictions: res.top_predictions,
        preprocessing: res.preprocessing,
      },
    };
  }, []);

  const appendErrorMessage = useCallback((errorText: string) => {
    const errMsg: ChatMessage = {
      id: `err-${Date.now()}`,
      sender: 'bot',
      isError: true,
      timestamp: formatTime(),
      text: errorText,
    };
    setMessages((prev) => [...prev, errMsg]);
  }, []);

  const verifyConnection = useCallback(async (targetUrl: string) => {
    try {
      const health = await checkBackendHealth(targetUrl);
      setIsConnected(health.status === 'ok' && health.model_loaded);
    } catch {
      setIsConnected(false);
    }
  }, []);

  useEffect(() => {
    verifyConnection(baseUrl);
  }, [baseUrl, verifyConnection]);

  const handleSend = useCallback(
    async (customText?: string, isVoice = false) => {
      const query = (customText ?? inputText).trim();
      if (!query || isLoading) return;

      if (!customText) {
        setInputText('');
      }

      const userMsg: ChatMessage = {
        id: `user-${Date.now()}`,
        sender: 'user',
        text: query,
        timestamp: formatTime(),
        isVoice,
      };

      setMessages((prev) => [...prev, userMsg]);
      setLoadingLabel('Sedang mencari informasi persyaratan...');
      setIsLoading(true);

      try {
        const res = await sendChatMessage(baseUrl, query);
        setIsConnected(true);
        const botMsg = buildBotMessage(res);
        setMessages((prev) => [...prev, botMsg]);
        if (autoSpeak) {
          speak(botMsg.id, botMsg.text);
        }
      } catch {
        setIsConnected(false);
        appendErrorMessage(
          `Tidak dapat terhubung ke server backend (**${baseUrl}**).\n\n` +
            'Pastikan backend FastAPI sudah dijalankan (`python run.py`) dan sesuaikan alamat IP melalui tombol Pengaturan (ikon roda gigi di kanan atas).'
        );
      } finally {
        setIsLoading(false);
      }
    },
    [appendErrorMessage, autoSpeak, baseUrl, buildBotMessage, inputText, isLoading, speak]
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
          id: `user-${Date.now()}`,
          sender: 'user',
          text: res.transcript,
          timestamp: formatTime(),
          isVoice: true,
        };
        const botMsg = buildBotMessage(res);
        setMessages((prev) => [...prev, userMsg, botMsg]);
        if (autoSpeak) {
          speak(botMsg.id, botMsg.text);
        }
      } catch (err) {
        const msg =
          err instanceof Error && err.message
            ? err.message
            : `Gagal memproses suara melalui server (**${baseUrl}**).`;
        appendErrorMessage(msg);
      } finally {
        setIsLoading(false);
      }
    },
    [appendErrorMessage, autoSpeak, baseUrl, buildBotMessage, isLoading, speak]
  );

  const { isListening, toggleVoice } = useVoiceInput({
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
      return next;
    });
  };

  const appContent = (
    <SafeAreaView style={styles.safeArea} edges={['top', 'bottom']}>
      <StatusBar barStyle="light-content" />

      <Header
        isConnected={isConnected}
        showNlpDebug={showNlpDebug}
        autoSpeak={autoSpeak}
        onToggleNlpDebug={() => setShowNlpDebug((prev) => !prev)}
        onToggleAutoSpeak={handleToggleAutoSpeak}
        onOpenSettings={() => setSettingsOpen(true)}
        onResetChat={handleReset}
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
              onSelectQuery={(q) => handleSend(q)}
              disabled={isLoading}
              isSpeaking={speakingMessageId === item.id}
              onToggleSpeak={(id, txt) => speak(id, txt)}
            />
          )}
          contentContainerStyle={styles.listContent}
          onContentSizeChange={() =>
            flatListRef.current?.scrollToEnd({ animated: true })
          }
          onLayout={() =>
            flatListRef.current?.scrollToEnd({ animated: false })
          }
        />

        {isLoading && (
          <View style={styles.typingBar}>
            <ActivityIndicator size="small" color={COLORS.primary} />
            <Text style={styles.typingText}>{loadingLabel}</Text>
          </View>
        )}

        {isListening && (
          <View style={styles.listeningBar}>
            <View style={styles.listeningDot} />
            <Text style={styles.listeningText}>
              {Platform.OS === 'web'
                ? 'Mendengarkan suara Anda... Silakan berbicara.'
                : 'Merekam suara... Ketuk tombol merah untuk mengirim.'}
            </Text>
          </View>
        )}

        <QuickActions
          onSelectQuery={(q) => handleSend(q)}
          disabled={isLoading || isListening}
        />

        <View style={styles.inputBar}>
          <TextInput
            style={styles.textInput}
            value={inputText}
            onChangeText={setInputText}
            placeholder={
              isListening
                ? 'Mendengarkan suara...'
                : 'Ketik atau tekan mikrofon untuk bertanya...'
            }
            placeholderTextColor={COLORS.textMuted}
            multiline
            maxLength={400}
            editable={!isListening}
            onSubmitEditing={() => handleSend()}
          />
          <TouchableOpacity
            style={[
              styles.micBtn,
              isListening && styles.micBtnActive,
              isLoading && styles.sendBtnDisabled,
            ]}
            onPress={() => {
              void toggleVoice();
            }}
            disabled={isLoading}
            accessibilityLabel={
              isListening ? 'Hentikan rekaman suara' : 'Tanya dengan suara'
            }
          >
            <Ionicons
              name={isListening ? 'stop' : 'mic'}
              size={19}
              color="#FFFFFF"
            />
          </TouchableOpacity>
          <TouchableOpacity
            style={[
              styles.sendBtn,
              (!inputText.trim() || isLoading || isListening) &&
                styles.sendBtnDisabled,
            ]}
            onPress={() => handleSend()}
            disabled={!inputText.trim() || isLoading || isListening}
            accessibilityLabel="Kirim pertanyaan"
          >
            <Ionicons name="send" size={18} color="#FFFFFF" />
          </TouchableOpacity>
        </View>
      </KeyboardAvoidingView>

      <ServerConfigModal
        visible={settingsOpen}
        currentUrl={baseUrl}
        onClose={() => setSettingsOpen(false)}
        onSave={(newUrl) => {
          setBaseUrl(newUrl);
          setSettingsOpen(false);
          verifyConnection(newUrl);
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
  typingBar: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 6,
    gap: 8,
  },
  typingText: {
    fontSize: 12,
    color: COLORS.textSecondary,
    fontStyle: 'italic',
  },
  listeningBar: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.dangerSoft,
    paddingHorizontal: 14,
    paddingVertical: 7,
    gap: 8,
    borderTopWidth: 1,
    borderTopColor: '#FECACA',
  },
  listeningDot: {
    width: 9,
    height: 9,
    borderRadius: 5,
    backgroundColor: COLORS.danger,
  },
  listeningText: {
    fontSize: 12,
    fontWeight: '600',
    color: COLORS.danger,
    flex: 1,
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
  micBtnActive: {
    backgroundColor: COLORS.danger,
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
