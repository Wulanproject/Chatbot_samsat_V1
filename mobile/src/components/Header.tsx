import React from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../theme/colors';

interface HeaderProps {
  isConnected: boolean;
  showNlpDebug: boolean;
  autoSpeak: boolean;
  onToggleNlpDebug: () => void;
  onToggleAutoSpeak: () => void;
  onOpenSettings: () => void;
  onResetChat: () => void;
  onRetryConnection: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  isConnected,
  showNlpDebug,
  autoSpeak,
  onToggleNlpDebug,
  onToggleAutoSpeak,
  onOpenSettings,
  onResetChat,
  onRetryConnection,
}) => {
  return (
    <View style={styles.container}>
      <View style={styles.leftRow}>
        <View style={styles.avatar}>
          <Ionicons name="shield-checkmark" size={22} color={COLORS.accent} />
        </View>
        <View style={styles.titleBox}>
          <Text style={styles.title} numberOfLines={1}>
            Samsat Sumber Cirebon
          </Text>
          <TouchableOpacity
            style={styles.statusRow}
            onPress={onRetryConnection}
            activeOpacity={0.7}
            accessibilityLabel="Periksa ulang koneksi server backend"
          >
            <View
              style={[
                styles.dot,
                { backgroundColor: isConnected ? '#4ADE80' : '#F87171' },
              ]}
            />
            <Text style={styles.subtitle}>
              {isConnected
                ? 'Online • Siap Membantu'
                : 'Offline • Ketuk untuk coba lagi'}
            </Text>
          </TouchableOpacity>
        </View>
      </View>

      <View style={styles.actions}>
        <TouchableOpacity
          onPress={onToggleAutoSpeak}
          style={[
            styles.iconBtn,
            autoSpeak && styles.iconBtnActive,
          ]}
          accessibilityLabel={
            autoSpeak ? 'Matikan suara jawaban otomatis' : 'Aktifkan suara jawaban otomatis'
          }
        >
          <Ionicons
            name={autoSpeak ? 'volume-high-outline' : 'volume-mute-outline'}
            size={18}
            color={autoSpeak ? COLORS.primaryDark : '#FFFFFF'}
          />
        </TouchableOpacity>

        <TouchableOpacity
          onPress={onToggleNlpDebug}
          style={[
            styles.iconBtn,
            showNlpDebug && styles.iconBtnActive,
          ]}
          accessibilityLabel="Toggle Info NLP Sastrawi dan SVM"
        >
          <Ionicons
            name="analytics-outline"
            size={18}
            color={showNlpDebug ? COLORS.primaryDark : '#FFFFFF'}
          />
          <Text
            style={[
              styles.nlpBadgeText,
              showNlpDebug && { color: COLORS.primaryDark },
            ]}
          >
            NLP
          </Text>
        </TouchableOpacity>

        <TouchableOpacity
          onPress={onResetChat}
          style={styles.iconBtn}
          accessibilityLabel="Reset percakapan"
        >
          <Ionicons name="refresh-outline" size={19} color="#FFFFFF" />
        </TouchableOpacity>

        <TouchableOpacity
          onPress={onOpenSettings}
          style={styles.iconBtn}
          accessibilityLabel="Pengaturan server API"
        >
          <Ionicons name="settings-outline" size={19} color="#FFFFFF" />
        </TouchableOpacity>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    backgroundColor: COLORS.primary,
    paddingHorizontal: 14,
    paddingVertical: 12,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    elevation: 4,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.14,
    shadowRadius: 4,
  },
  leftRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flex: 1,
    marginRight: 8,
  },
  avatar: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: COLORS.primaryDark,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1.5,
    borderColor: COLORS.accent,
    marginRight: 10,
  },
  titleBox: {
    flex: 1,
  },
  title: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: '700',
  },
  statusRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 2,
    alignSelf: 'flex-start',
  },
  dot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    marginRight: 6,
  },
  subtitle: {
    color: '#CBD5E1',
    fontSize: 11.5,
    fontWeight: '500',
  },
  actions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  iconBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 8,
    paddingVertical: 6,
    borderRadius: 8,
    backgroundColor: 'rgba(255,255,255,0.12)',
    gap: 4,
  },
  iconBtnActive: {
    backgroundColor: COLORS.accent,
  },
  nlpBadgeText: {
    color: '#FFFFFF',
    fontSize: 11,
    fontWeight: '700',
  },
});
