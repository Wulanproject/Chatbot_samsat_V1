import React from 'react';
import { StyleSheet, View } from 'react-native';
import { COLORS } from '../theme/colors';

interface VoiceWaveformProps {
  levels: number[];
}

export const VoiceWaveform: React.FC<VoiceWaveformProps> = ({ levels }) => {
  return (
    <View style={styles.container} accessibilityLabel="Gelombang suara aktif">
      {levels.map((level, idx) => {
        const clamped = Math.max(0.12, Math.min(1, level));
        const height = Math.round(5 + clamped * 23);
        const isCenter = idx >= 4 && idx <= levels.length - 5;
        return (
          <View
            key={idx}
            style={[
              styles.bar,
              {
                height,
                backgroundColor: isCenter ? COLORS.primary : '#0284C7',
                opacity: 0.45 + clamped * 0.55,
              },
            ]}
          />
        );
      })}
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    height: 30,
    gap: 3.5,
    paddingHorizontal: 6,
  },
  bar: {
    width: 3.5,
    borderRadius: 2,
  },
});
