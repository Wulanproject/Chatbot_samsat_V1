import { useCallback, useEffect, useRef, useState } from 'react';
import { Platform } from 'react-native';
import {
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  useAudioRecorder,
} from 'expo-audio';

export const MAX_RECORDING_SECONDS = 30;
const WAVE_BAR_COUNT = 14;
const IDLE_LEVELS: number[] = Array(WAVE_BAR_COUNT).fill(0.14);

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
  abort?: () => void;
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

function buildSymmetricWave(amplitude: number, phase: number): number[] {
  const half = WAVE_BAR_COUNT / 2;
  const levels: number[] = [];
  for (let i = 0; i < WAVE_BAR_COUNT; i++) {
    const dist = Math.abs(i - (half - 0.5)) / half;
    const envelope = Math.max(0.22, 1 - dist * 0.78);
    const ripple = 0.78 + 0.22 * Math.sin(phase + i * 0.85);
    const val = Math.max(0.14, Math.min(1, 0.12 + amplitude * envelope * ripple));
    levels.push(val);
  }
  return levels;
}

export function useVoiceInput({
  onInterimText,
  onFinalText,
  onAudioRecorded,
  onError,
}: UseVoiceInputOptions) {
  const [isListening, setIsListening] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [audioLevels, setAudioLevels] = useState<number[]>(IDLE_LEVELS);

  const audioRecorder = useAudioRecorder({
    ...RecordingPresets.HIGH_QUALITY,
    isMeteringEnabled: true,
  });

  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const finalTranscriptRef = useRef<string>('');
  const manualStopRef = useRef<boolean>(false);
  const cancelledRef = useRef<boolean>(false);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const meteringRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const rafRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const energyBoostRef = useRef<number>(0);
  const phaseRef = useRef<number>(0);

  const clearTimer = useCallback(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    setRecordingSeconds(0);
  }, []);

  const stopWaveform = useCallback(() => {
    if (meteringRef.current) {
      clearInterval(meteringRef.current);
      meteringRef.current = null;
    }
    if (rafRef.current !== null) {
      const cancelRaf = (
        globalThis as unknown as { cancelAnimationFrame?: (id: number) => void }
      ).cancelAnimationFrame;
      cancelRaf?.(rafRef.current);
      rafRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      mediaStreamRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => undefined);
      audioCtxRef.current = null;
    }
    energyBoostRef.current = 0;
    setAudioLevels(IDLE_LEVELS);
  }, []);

  const startWebWaveform = useCallback(async () => {
    stopWaveform();
    const g = globalThis as unknown as {
      navigator?: {
        mediaDevices?: {
          getUserMedia?: (c: MediaStreamConstraints) => Promise<MediaStream>;
        };
      };
      AudioContext?: typeof AudioContext;
      webkitAudioContext?: typeof AudioContext;
      requestAnimationFrame?: (cb: FrameRequestCallback) => number;
    };

    const reqRaf = g.requestAnimationFrame;
    const AudioCtxCtor = g.AudioContext || g.webkitAudioContext;
    const mediaDevices = g.navigator?.mediaDevices;

    // 1. Live Web Audio API frequency analyser
    if (mediaDevices?.getUserMedia && AudioCtxCtor && reqRaf) {
      try {
        const stream = await mediaDevices.getUserMedia({ audio: true });
        if (cancelledRef.current) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        mediaStreamRef.current = stream;
        const ctx = new AudioCtxCtor();
        audioCtxRef.current = ctx;
        const source = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 64;
        analyser.smoothingTimeConstant = 0.72;
        source.connect(analyser);

        const freqData = new Uint8Array(analyser.frequencyBinCount);
        const half = WAVE_BAR_COUNT / 2;
        let lastFrameTime = 0;

        const draw = (time: number) => {
          if (cancelledRef.current) return;
          if (time - lastFrameTime >= 35) {
            lastFrameTime = time;
            analyser.getByteFrequencyData(freqData);
            const bars: number[] = [];
            for (let i = 0; i < WAVE_BAR_COUNT; i++) {
              const mirrored = i < half ? half - 1 - i : i - half;
              const binIdx = Math.min(freqData.length - 1, mirrored + 1);
              const raw = freqData[binIdx] / 255;
              // Slightly amplify speech frequencies so quiet voices still animate cleanly
              const scaled = Math.max(0.14, Math.min(1, 0.14 + Math.pow(raw, 0.85) * 1.15));
              bars.push(scaled);
            }
            setAudioLevels(bars);
          }
          rafRef.current = reqRaf(draw);
        };
        rafRef.current = reqRaf(draw);
        return;
      } catch {
        // Fall through ke gelombang reaktif SpeechRecognition bila mic eksklusif (mis. iOS Safari)
      }
    }

    // 2. Fallback organik yang merespons energi hasil transkripsi suara interim
    meteringRef.current = setInterval(() => {
      phaseRef.current += 0.48;
      energyBoostRef.current = Math.max(0.12, energyBoostRef.current * 0.86);
      setAudioLevels(buildSymmetricWave(energyBoostRef.current, phaseRef.current));
    }, 65);
  }, [stopWaveform]);

  const startNativeWaveform = useCallback(() => {
    stopWaveform();
    meteringRef.current = setInterval(() => {
      phaseRef.current += 0.45;
      try {
        const status = audioRecorder.getStatus();
        const db = typeof status.metering === 'number' ? status.metering : -55;
        const normalized = Math.max(0.08, Math.min(1, (db + 55) / 55));
        setAudioLevels(buildSymmetricWave(normalized, phaseRef.current));
      } catch {
        setAudioLevels(buildSymmetricWave(0.15, phaseRef.current));
      }
    }, 75);
  }, [audioRecorder, stopWaveform]);

  useEffect(() => {
    return () => {
      clearTimer();
      stopWaveform();
      cancelledRef.current = true;
      try {
        recognitionRef.current?.abort?.();
        recognitionRef.current?.stop();
      } catch {
        // Abaikan saat unmount
      }
      if (Platform.OS !== 'web' && audioRecorder.isRecording) {
        audioRecorder.stop().catch(() => undefined);
      }
    };
  }, [audioRecorder, clearTimer, stopWaveform]);

  const stopNativeRecording = useCallback(
    async (sendAfterStop = true) => {
      clearTimer();
      stopWaveform();
      setIsListening(false);
      try {
        await audioRecorder.stop();
        if (!sendAfterStop) {
          return;
        }
        const uri = audioRecorder.uri;
        if (!uri) {
          onError('File rekaman suara tidak ditemukan. Silakan coba lagi.');
          return;
        }
        onAudioRecorded(uri);
      } catch {
        if (sendAfterStop) {
          onError('Gagal menyimpan rekaman suara.');
        }
      } finally {
        try {
          await setAudioModeAsync({
            allowsRecording: false,
            playsInSilentMode: true,
          });
        } catch {
          // Abaikan jika gagal mereset audio mode
        }
      }
    },
    [audioRecorder, clearTimer, onAudioRecorded, onError, stopWaveform]
  );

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
    cancelledRef.current = false;
    energyBoostRef.current = 0.25;

    recognition.onresult = (event) => {
      if (cancelledRef.current) return;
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
      energyBoostRef.current = Math.min(1, 0.55 + Math.min(0.45, trimmed.length * 0.015));
      onInterimText(trimmed);

      if (isFinal && trimmed) {
        manualStopRef.current = true;
        try {
          recognition.stop();
        } catch {
          // Abaikan jika recognition sudah berhenti
        }
        stopWaveform();
        setIsListening(false);
        recognitionRef.current = null;
        onInterimText('');
        onFinalText(trimmed);
      }
    };

    recognition.onerror = (event) => {
      stopWaveform();
      setIsListening(false);
      recognitionRef.current = null;
      if (cancelledRef.current) return;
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
      stopWaveform();
      setIsListening(false);
      recognitionRef.current = null;
      const leftover = finalTranscriptRef.current.trim();
      if (!manualStopRef.current && !cancelledRef.current && leftover) {
        onInterimText('');
        onFinalText(leftover);
      }
    };

    try {
      recognitionRef.current = recognition;
      setIsListening(true);
      recognition.start();
      void startWebWaveform();
    } catch {
      stopWaveform();
      setIsListening(false);
      recognitionRef.current = null;
      onError('Tidak dapat memulai mikrofon browser.');
    }
  }, [onError, onFinalText, onInterimText, startWebWaveform, stopWaveform]);

  const stopWebListening = useCallback(() => {
    manualStopRef.current = true;
    const leftover = finalTranscriptRef.current.trim();
    if (recognitionRef.current) {
      recognitionRef.current.stop();
      recognitionRef.current = null;
    }
    stopWaveform();
    setIsListening(false);
    if (leftover && !cancelledRef.current) {
      onInterimText('');
      onFinalText(leftover);
    }
  }, [onFinalText, onInterimText, stopWaveform]);

  const cancelVoice = useCallback(async () => {
    cancelledRef.current = true;
    manualStopRef.current = true;
    finalTranscriptRef.current = '';
    onInterimText('');
    stopWaveform();

    if (Platform.OS === 'web') {
      try {
        recognitionRef.current?.abort?.();
        recognitionRef.current?.stop();
      } catch {
        // Abaikan
      }
      recognitionRef.current = null;
      setIsListening(false);
      return;
    }

    await stopNativeRecording(false);
  }, [onInterimText, stopNativeRecording, stopWaveform]);

  const startNativeRecording = useCallback(async () => {
    try {
      const perm = await requestRecordingPermissionsAsync();
      if (!perm.granted) {
        onError(
          'Izin mikrofon belum diberikan. Izinkan akses mikrofon di pengaturan HP Anda.'
        );
        return;
      }

      cancelledRef.current = false;
      await setAudioModeAsync({
        allowsRecording: true,
        playsInSilentMode: true,
      });

      await audioRecorder.prepareToRecordAsync();
      audioRecorder.record();
      setIsListening(true);
      setRecordingSeconds(0);
      startNativeWaveform();

      let elapsed = 0;
      clearTimer();
      timerRef.current = setInterval(() => {
        elapsed += 1;
        setRecordingSeconds(elapsed);
        if (elapsed >= MAX_RECORDING_SECONDS) {
          void stopNativeRecording(true);
        }
      }, 1000);
    } catch {
      clearTimer();
      stopWaveform();
      setIsListening(false);
      onError('Gagal memulai perekaman suara di perangkat.');
    }
  }, [
    audioRecorder,
    clearTimer,
    onError,
    startNativeWaveform,
    stopNativeRecording,
    stopWaveform,
  ]);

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
      await stopNativeRecording(true);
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
    recordingSeconds,
    audioLevels,
    toggleVoice,
    cancelVoice,
  };
}
