import AsyncStorage from '@react-native-async-storage/async-storage';

const LEGACY_STORAGE_KEY = 'samsat_sumber_chatbot_settings_v1';
const STORAGE_KEY = 'samsat_sumber_chatbot_settings_v2';

export interface AppSettings {
  baseUrl?: string;
  autoSpeak?: boolean;
  showNlpDebug?: boolean;
}

export async function loadSettings(): Promise<AppSettings> {
  try {
    const raw = await AsyncStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as unknown;
      if (parsed && typeof parsed === 'object') {
        return parsed as AppSettings;
      }
      return {};
    }

    // Migrasi dari v1: pertahankan baseUrl & showNlpDebug, reset autoSpeak ke default false
    const legacyRaw = await AsyncStorage.getItem(LEGACY_STORAGE_KEY);
    if (!legacyRaw) return {};
    const legacyParsed = JSON.parse(legacyRaw) as unknown;
    if (legacyParsed && typeof legacyParsed === 'object') {
      const legacy = legacyParsed as AppSettings;
      const migrated: AppSettings = {};
      if (typeof legacy.baseUrl === 'string') {
        migrated.baseUrl = legacy.baseUrl;
      }
      if (typeof legacy.showNlpDebug === 'boolean') {
        migrated.showNlpDebug = legacy.showNlpDebug;
      }
      await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(migrated));
      return migrated;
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
