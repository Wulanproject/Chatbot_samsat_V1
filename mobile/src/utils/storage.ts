import AsyncStorage from '@react-native-async-storage/async-storage';

const STORAGE_KEY = 'samsat_sumber_chatbot_settings_v1';

export interface AppSettings {
  baseUrl?: string;
  autoSpeak?: boolean;
  showNlpDebug?: boolean;
}

export async function loadSettings(): Promise<AppSettings> {
  try {
    const raw = await AsyncStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as unknown;
    if (parsed && typeof parsed === 'object') {
      return parsed as AppSettings;
    }
    return {};
  } catch {
    return {};
  }
}

export async function saveSettings(partial: AppSettings): Promise<void> {
  try {
    const current = await loadSettings();
    const merged: AppSettings = { ...current, ...partial };
    await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(merged));
  } catch {
    // Abaikan kegagalan penyimpanan lokal agar aplikasi tetap berjalan
  }
}
