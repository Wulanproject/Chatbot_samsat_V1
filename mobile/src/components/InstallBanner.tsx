import React from 'react';
import { Platform, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../theme/colors';

interface InstallBannerProps {
  canInstall: boolean;
  isIosSafari: boolean;
  dismissed: boolean;
  onInstall: () => void;
  onDismiss: () => void;
}

export const InstallBanner: React.FC<InstallBannerProps> = ({
  canInstall,
  isIosSafari,
  dismissed,
  onInstall,
  onDismiss,
}) => {
  if (Platform.OS !== 'web' || dismissed || (!canInstall && !isIosSafari)) {
    return null;
  }

  return (
    <View style={styles.container}>
      <View style={styles.iconWrap}>
        <Ionicons name="phone-portrait-outline" size={18} color={COLORS.primary} />
      </View>

      <View style={styles.textWrap}>
        <Text style={styles.title}>
          {canInstall ? 'Pasang Aplikasi di Perangkat' : 'Tambahkan ke Layar Utama'}
        </Text>
        <Text style={styles.subtitle}>
          {canInstall
            ? 'Akses cepat Chatbot Samsat Sumber langsung dari layar utama.'
            : 'Di Safari, ketuk ikon Bagikan (Share) lalu pilih "Tambahkan ke Layar Utama".'}
        </Text>
      </View>

      <View style={styles.actions}>
        {canInstall && (
          <TouchableOpacity
            style={styles.installBtn}
            onPress={onInstall}
            activeOpacity={0.85}
            accessibilityLabel="Pasang aplikasi PWA"
          >
            <Text style={styles.installBtnText}>Pasang</Text>
          </TouchableOpacity>
        )}
        <TouchableOpacity
          style={styles.closeBtn}
          onPress={onDismiss}
          accessibilityLabel="Tutup info instalasi aplikasi"
        >
          <Ionicons name="close" size={18} color={COLORS.textSecondary} />
        </TouchableOpacity>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.primaryLight,
    borderBottomWidth: 1,
    borderBottomColor: '#BFDBFE',
    paddingHorizontal: 12,
    paddingVertical: 8,
    gap: 10,
  },
  iconWrap: {
    width: 32,
    height: 32,
    borderRadius: 8,
    backgroundColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: '#BFDBFE',
  },
  textWrap: {
    flex: 1,
  },
  title: {
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.primaryDark,
  },
  subtitle: {
    fontSize: 11,
    color: COLORS.textSecondary,
    lineHeight: 15,
    marginTop: 1,
  },
  actions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  installBtn: {
    backgroundColor: COLORS.primary,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
  },
  installBtnText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '700',
  },
  closeBtn: {
    padding: 4,
  },
});
