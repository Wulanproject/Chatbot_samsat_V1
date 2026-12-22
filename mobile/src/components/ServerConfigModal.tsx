import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Modal,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { COLORS } from '../theme/colors';
import { checkBackendHealth, normalizeServerUrl } from '../services/api';

interface ServerConfigModalProps {
  visible: boolean;
  currentUrl: string;
  onSave: (newUrl: string) => void;
  onClose: () => void;
}

const PRESETS = [
  { label: 'Web / iOS (localhost)', value: 'http://localhost:8000' },
  { label: 'Android Emulator', value: 'http://10.0.2.2:8000' },
];

export const ServerConfigModal: React.FC<ServerConfigModalProps> = ({
  visible,
  currentUrl,
  onSave,
  onClose,
}) => {
  const [url, setUrl] = useState(currentUrl);
  const [testing, setTesting] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{
    type: 'success' | 'error';
    text: string;
  } | null>(null);

  useEffect(() => {
    setUrl(currentUrl);
    setStatusMessage(null);
    setTesting(false);
  }, [currentUrl, visible]);

  const handleTest = async () => {
    const { url: normalized, error } = normalizeServerUrl(url);
    if (!normalized) {
      setStatusMessage({ type: 'error', text: error ?? 'URL tidak valid.' });
      return;
    }

    setUrl(normalized);
    setTesting(true);
    setStatusMessage(null);
    try {
      const health = await checkBackendHealth(normalized);
      if (health.status === 'ok' && health.model_loaded) {
        const staleWarn = health.model_stale
          ? ' (Model belum di-retrain setelah perubahan dataset)'
          : '';
        setStatusMessage({
          type: 'success',
          text: `Terhubung ke server. Model SVM aktif${staleWarn}.`,
        });
      } else {
        setStatusMessage({
          type: 'error',
          text: 'Server merespons, tetapi model SVM belum dimuat.',
        });
      }
    } catch (err) {
      const msg =
        err instanceof Error && err.message
          ? `Gagal terhubung: ${err.message}`
          : 'Gagal terhubung ke server backend.';
      setStatusMessage({ type: 'error', text: msg });
    } finally {
      setTesting(false);
    }
  };

  const handleSave = () => {
    const { url: normalized, error } = normalizeServerUrl(url);
    if (!normalized) {
      setStatusMessage({ type: 'error', text: error ?? 'URL tidak valid.' });
      return;
    }
    onSave(normalized);
  };

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={styles.card}>
          <Text style={styles.title}>Pengaturan Server Backend API</Text>
          <Text style={styles.desc}>
            Masukkan alamat server FastAPI Anda.{'\n'}
            • Web / iOS Simulator: http://localhost:8000{'\n'}
            • Android Emulator: http://10.0.2.2:8000{'\n'}
            • HP Fisik (Expo Go): http://IP-WI-FI-LAPTOP:8000
          </Text>

          <View style={styles.presetRow}>
            {PRESETS.map((preset) => (
              <TouchableOpacity
                key={preset.value}
                style={styles.presetChip}
                onPress={() => {
                  setUrl(preset.value);
                  setStatusMessage(null);
                }}
              >
                <Text style={styles.presetText}>{preset.label}</Text>
              </TouchableOpacity>
            ))}
          </View>

          <TextInput
            style={styles.input}
            value={url}
            onChangeText={(val) => {
              setUrl(val);
              setStatusMessage(null);
            }}
            placeholder="http://192.168.1.10:8000"
            autoCapitalize="none"
            autoCorrect={false}
          />

          {statusMessage && (
            <View
              style={[
                styles.statusBanner,
                statusMessage.type === 'success'
                  ? styles.statusSuccess
                  : styles.statusError,
              ]}
            >
              <Text
                style={[
                  styles.statusText,
                  statusMessage.type === 'success'
                    ? styles.statusSuccessText
                    : styles.statusErrorText,
                ]}
              >
                {statusMessage.text}
              </Text>
            </View>
          )}

          <View style={styles.btnRow}>
            <TouchableOpacity style={styles.cancelBtn} onPress={onClose}>
              <Text style={styles.cancelText}>Batal</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={[styles.testBtn, testing && styles.btnDisabled]}
              onPress={() => {
                void handleTest();
              }}
              disabled={testing}
            >
              {testing ? (
                <ActivityIndicator size="small" color={COLORS.primary} />
              ) : (
                <Text style={styles.testText}>Tes Koneksi</Text>
              )}
            </TouchableOpacity>
            <TouchableOpacity style={styles.saveBtn} onPress={handleSave}>
              <Text style={styles.saveText}>Simpan</Text>
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: 'rgba(15, 23, 42, 0.55)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 20,
  },
  card: {
    width: '100%',
    maxWidth: 420,
    backgroundColor: COLORS.surface,
    borderRadius: 16,
    padding: 18,
  },
  title: {
    fontSize: 16,
    fontWeight: '700',
    color: COLORS.textPrimary,
    marginBottom: 8,
  },
  desc: {
    fontSize: 12.5,
    color: COLORS.textSecondary,
    lineHeight: 18,
    marginBottom: 10,
  },
  presetRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginBottom: 10,
  },
  presetChip: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 8,
    backgroundColor: COLORS.primaryLight,
    borderWidth: 1,
    borderColor: '#BFDBFE',
  },
  presetText: {
    fontSize: 11.5,
    fontWeight: '600',
    color: COLORS.primaryDark,
  },
  input: {
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
    color: COLORS.textPrimary,
    backgroundColor: '#F8FAFC',
    marginBottom: 10,
  },
  statusBanner: {
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: 8,
    marginBottom: 12,
  },
  statusSuccess: {
    backgroundColor: COLORS.successSoft,
  },
  statusError: {
    backgroundColor: COLORS.dangerSoft,
  },
  statusText: {
    fontSize: 12,
    fontWeight: '500',
  },
  statusSuccessText: {
    color: '#166534',
  },
  statusErrorText: {
    color: COLORS.danger,
  },
  btnRow: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    gap: 8,
    marginTop: 4,
  },
  cancelBtn: {
    paddingHorizontal: 13,
    paddingVertical: 9,
    borderRadius: 8,
    backgroundColor: '#F1F5F9',
  },
  cancelText: {
    color: COLORS.textSecondary,
    fontWeight: '600',
  },
  testBtn: {
    paddingHorizontal: 13,
    paddingVertical: 9,
    borderRadius: 8,
    backgroundColor: COLORS.primaryLight,
    borderWidth: 1,
    borderColor: '#BFDBFE',
    minWidth: 92,
    alignItems: 'center',
  },
  testText: {
    color: COLORS.primaryDark,
    fontWeight: '600',
  },
  saveBtn: {
    paddingHorizontal: 16,
    paddingVertical: 9,
    borderRadius: 8,
    backgroundColor: COLORS.primary,
  },
  saveText: {
    color: '#FFFFFF',
    fontWeight: '600',
  },
  btnDisabled: {
    opacity: 0.65,
  },
});
