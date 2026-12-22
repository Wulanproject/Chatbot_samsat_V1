import { useCallback, useEffect, useRef, useState } from 'react';
import { Platform } from 'react-native';
import {
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  useAudioRecorder,
} from 'expo-audio';

interface BrowserSpeechRecognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  onresult: ((event: BrowserSpeechResultEvent) => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

interface BrowserSpeechResultEvent {
  results: ArrayLike<{
    isFinal: boolean;
    0: { transcript: string };
  }>;
}

interface UseVoiceInputOptions {
  onInterimText: (text: string) => void;
  onFinalText: (text: string) => void;
  onAudioRecorded: (audioUri: string) => void;
  onError: (message: string) => void;
}

export function useVoiceInput({
  onInterimText,
  onFinalText,
  onAudioRecorded,
  onError,
}: UseVoiceInputOptions) {
  const [isListening, setIsListening] = useState(false);

  const audioRecorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const finalTranscriptRef = useRef<string>('');
  const manualStopRef = useRef<boolean>(false);

  useEffect(() => {
    return () => {
      try {
        recognitionRef.current?.stop();
      } catch {
        // Abaikan saat unmount
      }
      if (Platform.OS !== 'web' && audioRecorder.isRecording) {
        audioRecorder.stop().catch(() => undefined);
      }
    };
  }, [audioRecorder]);

  const startWebListening = useCallback(() => {
    const win = globalThis as unknown as {
      isSecureContext?: boolean;
      SpeechRecognition?: new () => BrowserSpeechRecognition;
      webkitSpeechRecognition?: new () => BrowserSpeechRecognition;
    };
    if (win.isSecureContext === false) {
      onError(
        'Browser memblokir mikrofon karena alamat HTTP LAN (bukan HTTPS). Untuk pakai mikrofon di HP, buka melalui aplikasi Expo Go, atau aktifkan chrome://flags ("Insecure origins treated as secure").'
      );
      return;
    }

    const SpeechRecognitionCtor =
      win.SpeechRecognition || win.webkitSpeechRecognition;

    if (!SpeechRecognitionCtor) {
      onError(
        'Browser ini belum mendukung pengenalan suara langsung. Gunakan Microsoft Edge, Google Chrome, atau aplikasi HP Expo Go.'
      );
      return;
    }

    const recognition = new SpeechRecognitionCtor();
    recognition.lang = 'id-ID';
    recognition.interimResults = true;
    recognition.continuous = false;
    recognition.maxAlternatives = 1;

    finalTranscriptRef.current = '';
    manualStopRef.current = false;

    recognition.onresult = (event) => {
      let combined = '';
      let isFinal = false;
      for (let i = 0; i < event.results.length; i++) {
        const res = event.results[i];
        combined += res[0]?.transcript ?? '';
        if (res.isFinal) {
          isFinal = true;
        }
      }
      const trimmed = combined.trim();
      finalTranscriptRef.current = trimmed;
      onInterimText(trimmed);

      if (isFinal && trimmed) {
        manualStopRef.current = true;
        setIsListening(false);
        recognitionRef.current = null;
        onInterimText('');
        onFinalText(trimmed);
      }
    };

    recognition.onerror = (event) => {
      setIsListening(false);
      recognitionRef.current = null;
      const errCode = event?.error ?? '';
      if (errCode === 'not-allowed' || errCode === 'service-not-allowed') {
        onError('Izin mikrofon ditolak. Aktifkan izin mikrofon pada browser Anda.');
      } else if (errCode === 'no-speech') {
        onError('Tidak ada suara terdeteksi. Silakan coba ucapkan pertanyaan kembali.');
      } else if (errCode !== 'aborted') {
        onError('Gagal menangkap suara di browser. Silakan coba lagi.');
      }
    };

    recognition.onend = () => {
      setIsListening(false);
      recognitionRef.current = null;
      const leftover = finalTranscriptRef.current.trim();
      if (!manualStopRef.current && leftover) {
        onInterimText('');
        onFinalText(leftover);
      }
    };

    try {
      recognitionRef.current = recognition;
      setIsListening(true);
      recognition.start();
    } catch {
      setIsListening(false);
      recognitionRef.current = null;
      onError('Tidak dapat memulai mikrofon browser.');
    }
  }, [onError, onFinalText, onInterimText]);

  const stopWebListening = useCallback(() => {
    if (recognitionRef.current) {
      recognitionRef.current.stop();
    }
    setIsListening(false);
  }, []);

  const startNativeRecording = useCallback(async () => {
    try {
      const perm = await requestRecordingPermissionsAsync();
      if (!perm.granted) {
        onError(
          'Izin mikrofon belum diberikan. Izinkan akses mikrofon di pengaturan HP Anda.'
        );
        return;
      }

      await setAudioModeAsync({
        allowsRecording: true,
        playsInSilentMode: true,
      });

      await audioRecorder.prepareToRecordAsync();
      audioRecorder.record();
      setIsListening(true);
    } catch {
      setIsListening(false);
      onError('Gagal memulai perekaman suara di perangkat.');
    }
  }, [audioRecorder, onError]);

  const stopNativeRecording = useCallback(async () => {
    setIsListening(false);
    try {
      await audioRecorder.stop();
      await setAudioModeAsync({
        allowsRecording: false,
        playsInSilentMode: true,
      });
      const uri = audioRecorder.uri;
      if (!uri) {
        onError('File rekaman suara tidak ditemukan. Silakan coba lagi.');
        return;
      }
      onAudioRecorded(uri);
    } catch {
      onError('Gagal menyimpan rekaman suara.');
    }
  }, [audioRecorder, onAudioRecorded, onError]);

  const toggleVoice = useCallback(async () => {
    if (Platform.OS === 'web') {
      if (isListening) {
        stopWebListening();
      } else {
        startWebListening();
      }
      return;
    }

    if (isListening) {
      await stopNativeRecording();
    } else {
      await startNativeRecording();
    }
  }, [
    isListening,
    startNativeRecording,
    startWebListening,
    stopNativeRecording,
    stopWebListening,
  ]);

  return {
    isListening,
    toggleVoice,
  };
}
