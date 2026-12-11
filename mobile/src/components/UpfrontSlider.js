// Upfront payment slider (no native deps): % of the price the sender pays before pickup, step 5.
// Mirrors web components/UpfrontSlider.js. Also exports a small read-only badge.
import React, { useRef, useState } from 'react';
import { PanResponder, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { colors } from './ui';
import { naira } from '../utils/format';

const STEP = 5;
const THUMB = 24;
export const upfrontAmount = (price, pct) => Math.round(((Number(price) || 0) * (Number(pct) || 0)) / 100);

export function UpfrontSlider({ value = 0, onChange, price, style }) {
  const [width, setWidth] = useState(0);
  const widthRef = useRef(0);
  const startPct = useRef(0);
  const valueRef = useRef(value);
  valueRef.current = value;
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  const toPct = (x) => {
    const w = widthRef.current || 1;
    const raw = Math.max(0, Math.min(1, x / w)) * 100;
    return Math.round(raw / STEP) * STEP;
  };

  const responder = useRef(
    PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onMoveShouldSetPanResponder: () => true,
      onPanResponderTerminationRequest: () => false,
      onPanResponderGrant: (e) => {
        const pct = toPct(e.nativeEvent.locationX);
        startPct.current = pct;
        if (pct !== valueRef.current) onChangeRef.current?.(pct);
      },
      onPanResponderMove: (_e, g) => {
        const w = widthRef.current || 1;
        const pct = toPct((startPct.current / 100) * w + g.dx);
        if (pct !== valueRef.current) onChangeRef.current?.(pct);
      },
    })
  ).current;

  const pct = Number(value) || 0;
  const left = width ? (pct / 100) * width : 0;
  return (
    <View style={[styles.box, style]}>
      <View style={styles.head}>
        <View style={styles.row}>
          <Ionicons name="wallet-outline" size={14} color={colors.emerald} />
          <Text style={styles.title}>Upfront before pickup</Text>
        </View>
        <Text style={[styles.value, !pct && styles.none]}>
          {pct ? `${pct}%${price ? ` · ${naira(upfrontAmount(price, pct))}` : ''}` : 'None'}
        </Text>
      </View>
      <View
        style={styles.touch}
        onLayout={(e) => { widthRef.current = e.nativeEvent.layout.width; setWidth(e.nativeEvent.layout.width); }}
        {...responder.panHandlers}
        accessibilityRole="adjustable"
        accessibilityLabel="Upfront payment percentage"
        accessibilityValue={{ min: 0, max: 100, now: pct }}
        onAccessibilityAction={(e) => {
          if (e.nativeEvent.actionName === 'increment') onChange?.(Math.min(100, pct + STEP));
          if (e.nativeEvent.actionName === 'decrement') onChange?.(Math.max(0, pct - STEP));
        }}
        accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
      >
        <View style={styles.track} pointerEvents="none">
          <View style={[styles.fill, { width: left }]} />
        </View>
        <View pointerEvents="none" style={[styles.thumb, { left: Math.max(0, left - THUMB / 2) }]} />
      </View>
      <Text style={styles.hint}>Optional. The sender agrees to it when they accept your price.</Text>
    </View>
  );
}

export function UpfrontBadge({ percent, price, amount, paid, style }) {
  if (!percent) return null;
  const amt = amount ?? upfrontAmount(price, percent);
  return (
    <View style={[styles.badge, paid ? styles.badgePaid : null, style]}>
      <Ionicons name="wallet-outline" size={11} color={paid ? colors.emeraldText : colors.amberText} />
      <Text style={[styles.badgeText, { color: paid ? colors.emeraldText : colors.amberText }]}>
        {percent}% upfront{amt ? ` (${naira(amt)})` : ''}{paid ? ' · paid' : ''}
      </Text>
    </View>
  );
}

export default UpfrontSlider;

const styles = StyleSheet.create({
  box: { borderWidth: 1, borderColor: colors.border, borderRadius: 10, padding: 10, backgroundColor: '#fafafa', marginBottom: 10 },
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  row: { flexDirection: 'row', alignItems: 'center' },
  title: { fontSize: 12, fontWeight: '600', color: colors.text, marginLeft: 6 },
  value: { fontSize: 12, fontWeight: '700', color: colors.emerald },
  none: { color: colors.muted, fontWeight: '400' },
  touch: { height: 36, justifyContent: 'center', marginTop: 4 },
  track: { height: 6, borderRadius: 3, backgroundColor: '#d1fae5', overflow: 'hidden' },
  fill: { height: 6, backgroundColor: colors.emerald },
  thumb: {
    position: 'absolute', width: THUMB, height: THUMB, borderRadius: THUMB / 2, backgroundColor: '#fff',
    borderWidth: 2, borderColor: colors.emerald, top: 6,
  },
  hint: { fontSize: 11, color: colors.faint },
  badge: { flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', backgroundColor: '#fef3c7', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2 },
  badgePaid: { backgroundColor: colors.emeraldSoft },
  badgeText: { fontSize: 11, fontWeight: '600', marginLeft: 4 },
});
