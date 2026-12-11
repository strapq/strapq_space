// Live countdown pill (mirrors web components/Countdown.js): "Closes in 2d 4h", "12m 05s", then expired.
import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { colors } from './ui';

export function formatLeft(ms) {
  if (ms <= 0) return null;
  const s = Math.floor(ms / 1000);
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m ${String(sec).padStart(2, '0')}s`;
}

export default function Countdown({ to, label = 'Closes in', expiredLabel = 'Closed', style }) {
  const target = to ? new Date(to).getTime() : NaN;
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    if (!Number.isFinite(target)) return undefined;
    const left = target - Date.now();
    // tick every second in the last hour, otherwise every 30s (saves battery)
    const id = setInterval(() => setNow(Date.now()), left < 3600 * 1000 ? 1000 : 30000);
    return () => clearInterval(id);
  }, [target, now]);

  if (!Number.isFinite(target)) return null;
  const left = target - now;
  const text = formatLeft(left);
  const urgent = left > 0 && left < 3600 * 1000;
  const tone = !text ? styles.expired : urgent ? styles.urgent : styles.normal;
  const fg = !text ? colors.muted : urgent ? colors.redText : colors.amberText;
  return (
    <View style={[styles.pill, tone, style]}>
      <Ionicons name="time-outline" size={12} color={fg} />
      <Text style={[styles.text, { color: fg }]}>{text ? `${label} ${text}` : expiredLabel}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  pill: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, alignSelf: 'flex-start' },
  normal: { backgroundColor: '#fef3c7' },
  urgent: { backgroundColor: colors.redSoft },
  expired: { backgroundColor: colors.bg },
  text: { fontSize: 11, fontWeight: '700', marginLeft: 4 },
});
