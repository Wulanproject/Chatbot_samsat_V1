import React from 'react';
import { ScrollView, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { COLORS } from '../theme/colors';

interface QuickActionItem {
  id: string;
  label: string;
  query: string;
  icon: keyof typeof Ionicons.glyphMap;
}

const QUICK_ACTIONS: QuickActionItem[] = [
  {
    id: 'pajak_1th',
    label: 'Pajak Tahunan',
    query: 'Apa syarat pajak tahunan?',
    icon: 'calendar-outline',
  },
  {
    id: 'pajak_5th',
    label: 'STNK 5 Tahunan',
    query: 'Apa syarat perpanjangan STNK 5 tahunan ganti pelat?',
    icon: 'car-sport-outline',
  },
  {
    id: 'bbn',
    label: 'Balik Nama (BBN)',
    query: 'Apa syarat balik nama kendaraan BBN?',
    icon: 'swap-horizontal-outline',
  },
  {
    id: 'stnk_hilang',
    label: 'STNK Hilang',
    query: 'Apa syarat mengurus STNK hilang?',
    icon: 'alert-circle-outline',
  },
  {
    id: 'mutasi',
    label: 'Mutasi Keluar',
    query: 'Apa syarat mutasi keluar kendaraan?',
    icon: 'exit-outline',
  },
  {
    id: 'jam_buka',
    label: 'Jam Buka',
    query: 'Samsat Sumber buka jam berapa?',
    icon: 'time-outline',
  },
  {
    id: 'cek_pajak',
    label: 'Cek Pajak & Denda',
    query: 'Bagaimana cara cek pajak kendaraan dan denda keterlambatan?',
    icon: 'calculator-outline',
  },
  {
    id: 'waktu_antrean',
    label: 'Waktu & Antrean',
    query: 'Berapa lama proses pelayanan dan antrean di Samsat?',
    icon: 'hourglass-outline',
  },
  {
    id: 'online',
    label: 'Bayar Online',
    query: 'Apakah bisa bayar pajak kendaraan secara online?',
    icon: 'phone-portrait-outline',
  },
  {
    id: 'cek_fisik',
    label: 'Info Cek Fisik',
    query: 'Cek fisik kendaraan itu apa dan layanan mana yang wajib?',
    icon: 'search-outline',
  },
  {
    id: 'ktp_kuasa',
    label: 'Kendala KTP / Kuasa',
    query: 'Kalau KTP hilang atau diwakilkan surat kuasa bagaimana?',
    icon: 'id-card-outline',
  },
  {
    id: 'bpkb_leasing',
    label: 'BPKB di Leasing',
    query: 'Bagaimana jika BPKB masih di leasing saat pajak 5 tahunan?',
    icon: 'document-text-outline',
  },
  {
    id: 'lokasi',
    label: 'Alamat & WA',
    query: 'Samsat Sumber lokasinya di mana dan berapa nomor WhatsApp?',
    icon: 'location-outline',
  },
];

interface QuickActionsProps {
  onSelectQuery: (query: string) => void;
  disabled?: boolean;
}

export const QuickActions: React.FC<QuickActionsProps> = ({
  onSelectQuery,
  disabled,
}) => {
  return (
    <View style={styles.wrapper}>
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.scrollContent}
      >
        {QUICK_ACTIONS.map((item) => (
          <TouchableOpacity
            key={item.id}
            style={[styles.chip, disabled && styles.chipDisabled]}
            onPress={() => onSelectQuery(item.query)}
            disabled={disabled}
            activeOpacity={0.75}
          >
            <Ionicons name={item.icon} size={14} color={COLORS.primary} />
            <Text style={styles.chipText}>{item.label}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  wrapper: {
    backgroundColor: COLORS.surface,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
    paddingVertical: 8,
  },
  scrollContent: {
    paddingHorizontal: 12,
    gap: 8,
  },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.primaryLight,
    borderWidth: 1,
    borderColor: '#BFDBFE',
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: 18,
    gap: 5,
  },
  chipDisabled: {
    opacity: 0.5,
  },
  chipText: {
    color: COLORS.primaryDark,
    fontSize: 12.5,
    fontWeight: '600',
  },
});
