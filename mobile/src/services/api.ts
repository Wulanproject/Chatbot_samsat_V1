import { Platform } from 'react-native';
import {
  ChatApiResponse,
  HealthApiResponse,
  VoiceChatApiResponse,
} from '../types/chat';

export const getDefaultBaseUrl = (): string => {
  if (Platform.OS === 'web') {
    const win = globalThis as unknown as {
      location?: { hostname?: string; protocol?: string };
    };
    const host = win.location?.hostname;
    if (host) {
      const protocol = win.location?.protocol === 'https:' ? 'https:' : 'http:';
      return `${protocol}//${host}:8000`;
    }
    return 'http://localhost:8000';
  }
  if (Platform.OS === 'android') {
    // 10.0.2.2 mengarah ke localhost komputer host pada Android Emulator.
    // Jika testing lewat HP fisik (Expo Go), ubah via ikon Pengaturan ke IP LAN PC (mis. http://192.168.1.10:8000)
    return 'http://10.0.2.2:8000';
  }
  return 'http://localhost:8000';
};

async function extractErrorDetail(res: Response): Promise<string> {
  const errText = await res.text();
  try {
    const parsed = JSON.parse(errText) as { detail?: string };
    if (parsed.detail) {
      return parsed.detail;
    }
  } catch {
    // Abaikan jika bukan JSON
  }
  return errText || `HTTP ${res.status}`;
}

export async function checkBackendHealth(baseUrl: string): Promise<HealthApiResponse> {
  const cleanUrl = baseUrl.replace(/\/+$/, '');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);

  try {
    const res = await fetch(`${cleanUrl}/health`, {
      method: 'GET',
      signal: controller.signal,
    });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    return (await res.json()) as HealthApiResponse;
  } finally {
    clearTimeout(timer);
  }
}

export async function sendChatMessage(
  baseUrl: string,
  message: string
): Promise<ChatApiResponse> {
  const cleanUrl = baseUrl.replace(/\/+$/, '');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10000);

  try {
    const res = await fetch(`${cleanUrl}/api/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ message }),
      signal: controller.signal,
    });

    if (!res.ok) {
      const detail = await extractErrorDetail(res);
      throw new Error(detail);
    }

    return (await res.json()) as ChatApiResponse;
  } finally {
    clearTimeout(timer);
  }
}

export async function sendVoiceChat(
  baseUrl: string,
  audioUri: string
): Promise<VoiceChatApiResponse> {
  const cleanUrl = baseUrl.replace(/\/+$/, '');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 20000);

  const cleanUri = audioUri.split('?')[0];
  const extMatch = /\.([a-z0-9]+)$/i.exec(cleanUri);
  const ext = extMatch ? extMatch[1].toLowerCase() : 'm4a';
  const mimeMap: Record<string, string> = {
    m4a: 'audio/mp4',
    mp4: 'audio/mp4',
    '3gp': 'audio/3gpp',
    wav: 'audio/wav',
    webm: 'audio/webm',
    ogg: 'audio/ogg',
    caf: 'audio/x-caf',
  };

  const formData = new FormData();
  formData.append('audio', {
    uri: audioUri,
    name: `voice_query.${ext}`,
    type: mimeMap[ext] ?? 'audio/mp4',
  } as unknown as Blob);

  try {
    const res = await fetch(`${cleanUrl}/api/voice-chat`, {
      method: 'POST',
      body: formData,
      signal: controller.signal,
    });

    if (!res.ok) {
      const detail = await extractErrorDetail(res);
      throw new Error(detail);
    }

    return (await res.json()) as VoiceChatApiResponse;
  } finally {
    clearTimeout(timer);
  }
}
