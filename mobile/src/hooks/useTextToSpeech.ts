import { useCallback, useEffect, useRef, useState } from 'react';
import { Platform } from 'react-native';
import * as Speech from 'expo-speech';

/**
 * Membersihkan format markdown agar pembacaan suara (Text-to-Speech) terdengar natural.
 */
function sanitizeSpeechText(raw: string): string {
  return raw
    .replace(/\*\*/g, '')
    .replace(/\*/g, '')
    .replace(/`/g, '')
    .replace(/—/g, ', ')
    .replace(/•\s*/g, '')
    .replace(/\n+/g, '. ')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

export function useTextToSpeech() {
  const [speakingMessageId, setSpeakingMessageId] = useState<string | null>(null);
  const webVoicesRef = useRef<SpeechSynthesisVoice[]>([]);

  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const win = globalThis as unknown as {
      speechSynthesis?: SpeechSynthesis;
    };
    const synth = win.speechSynthesis;
    if (!synth) return;

    const loadVoices = () => {
      webVoicesRef.current = synth.getVoices();
    };
    loadVoices();

    const prevHandler = synth.onvoiceschanged;
    synth.onvoiceschanged = loadVoices;

    return () => {
      synth.onvoiceschanged = prevHandler ?? null;
    };
  }, []);

  const stop = useCallback(() => {
    if (Platform.OS === 'web') {
      const synth = (globalThis as unknown as { speechSynthesis?: SpeechSynthesis })
        .speechSynthesis;
      synth?.cancel();
    } else {
      Speech.stop();
    }
    setSpeakingMessageId(null);
  }, []);

  useEffect(() => {
    return () => {
      stop();
    };
  }, [stop]);

  const speak = useCallback(
    (messageId: string, rawText: string) => {
      const cleanText = sanitizeSpeechText(rawText);
      if (!cleanText) return;

      // Jika pesan yang sama sedang dibacakan, hentikan (toggle stop)
      if (speakingMessageId === messageId) {
        stop();
        return;
      }

      stop();
      setSpeakingMessageId(messageId);

      if (Platform.OS === 'web') {
        const win = globalThis as unknown as {
          speechSynthesis?: SpeechSynthesis;
          SpeechSynthesisUtterance?: typeof SpeechSynthesisUtterance;
        };
        if (!win.speechSynthesis || !win.SpeechSynthesisUtterance) {
          setSpeakingMessageId(null);
          return;
        }

        const utterance = new win.SpeechSynthesisUtterance(cleanText);
        utterance.lang = 'id-ID';
        utterance.rate = 1.0;

        const voices =
          webVoicesRef.current.length > 0
            ? webVoicesRef.current
            : win.speechSynthesis.getVoices();
        const idVoice = voices.find((v) =>
          v.lang.toLowerCase().startsWith('id')
        );
        if (idVoice) {
          utterance.voice = idVoice;
        }

        utterance.onend = () => setSpeakingMessageId(null);
        utterance.onerror = () => setSpeakingMessageId(null);

        win.speechSynthesis.speak(utterance);
        return;
      }

      Speech.speak(cleanText, {
        language: 'id-ID',
        rate: 0.98,
        onDone: () => setSpeakingMessageId(null),
        onStopped: () => setSpeakingMessageId(null),
        onError: () => setSpeakingMessageId(null),
      });
    },
    [speakingMessageId, stop]
  );

  return {
    speakingMessageId,
    speak,
    stop,
  };
}
