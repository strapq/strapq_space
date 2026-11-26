// Small shared UI kit (theme + Button + Card + Banner) so screens stay consistent.
import React from 'react';
import { ActivityIndicator, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

export const colors = {
  navy: '#0f172a',
  navySoft: '#1e293b',
  emerald: '#059669',
  emeraldSoft: '#d1fae5',
  emeraldText: '#065f46',
  amber: '#f59e0b',
  amberSoft: '#fffbeb',
  amberBorder: '#fde68a',
  amberText: '#92400e',
  red: '#ef4444',
  redSoft: '#fef2f2',
  redText: '#991b1b',
  violet: '#7c3aed',
  violetSoft: '#f5f3ff',
  violetBorder: '#ddd6fe',
  blue: '#2563eb',
  bg: '#f1f5f9',
  card: '#ffffff',
  border: '#e2e8f0',
  text: '#0f172a',
  muted: '#64748b',
  faint: '#94a3b8',
};

const VARIANTS = {
  primary: { bg: colors.navy, fg: '#fff', border: colors.navy },
  success: { bg: colors.emerald, fg: '#fff', border: colors.emerald },
  danger: { bg: '#fff', fg: colors.red, border: '#fecaca' },
  outline: { bg: '#fff', fg: colors.text, border: colors.border },
  violet: { bg: colors.violet, fg: '#fff', border: colors.violet },
  ghost: { bg: 'transparent', fg: colors.muted, border: 'transparent' },
};

export function Button({ title, onPress, variant = 'primary', icon, loading, disabled, style, small, testID }) {
  const v = VARIANTS[variant] || VARIANTS.primary;
  const isDisabled = disabled || loading;
  return (
    <TouchableOpacity
      testID={testID}
      onPress={onPress}
      disabled={isDisabled}
      activeOpacity={0.8}
      style={[
        styles.button,
        small ? styles.buttonSmall : null,
        { backgroundColor: v.bg, borderColor: v.border },
        isDisabled ? styles.disabled : null,
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={v.fg} />
      ) : (
        <View style={styles.buttonInner}>
          {icon ? <Ionicons name={icon} size={small ? 16 : 18} color={v.fg} style={styles.buttonIcon} /> : null}
          <Text style={[styles.buttonText, small ? styles.buttonTextSmall : null, { color: v.fg }]}>{title}</Text>
        </View>
      )}
    </TouchableOpacity>
  );
}

export function Card({ children, style }) {
  return <View style={[styles.card, style]}>{children}</View>;
}

export function SectionTitle({ children }) {
  return <Text style={styles.sectionTitle}>{children}</Text>;
}

const BANNER = {
  warning: { bg: colors.amberSoft, border: colors.amberBorder, fg: colors.amberText, icon: 'alert-circle' },
  error: { bg: colors.redSoft, border: '#fecaca', fg: colors.redText, icon: 'warning' },
  info: { bg: '#eff6ff', border: '#bfdbfe', fg: '#1e40af', icon: 'information-circle' },
  success: { bg: '#ecfdf5', border: '#a7f3d0', fg: colors.emeraldText, icon: 'checkmark-circle' },
};

export function Banner({ type = 'info', children, style }) {
  const b = BANNER[type] || BANNER.info;
  return (
    <View style={[styles.banner, { backgroundColor: b.bg, borderColor: b.border }, style]}>
      <Ionicons name={b.icon} size={18} color={b.fg} style={styles.bannerIcon} />
      <Text style={[styles.bannerText, { color: b.fg }]}>{children}</Text>
    </View>
  );
}

export function StatBox({ value, label, color }) {
  return (
    <View style={styles.statBox}>
      <Text style={[styles.statValue, color ? { color } : null]}>{value}</Text>
      <Text style={styles.statLabel}>{label}</Text>
    </View>
  );
}

export function EmptyState({ icon = 'cube-outline', title, text, children }) {
  return (
    <View style={styles.empty}>
      <Ionicons name={icon} size={48} color={colors.faint} />
      <Text style={styles.emptyTitle}>{title}</Text>
      {text ? <Text style={styles.emptyText}>{text}</Text> : null}
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  button: {
    paddingVertical: 14,
    paddingHorizontal: 16,
    borderRadius: 12,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
    minHeight: 50,
  },
  buttonSmall: { paddingVertical: 8, paddingHorizontal: 12, minHeight: 38, borderRadius: 10 },
  buttonInner: { flexDirection: 'row', alignItems: 'center' },
  buttonIcon: { marginRight: 8 },
  buttonText: { fontSize: 16, fontWeight: '600' },
  buttonTextSmall: { fontSize: 14 },
  disabled: { opacity: 0.5 },
  card: {
    backgroundColor: colors.card,
    borderRadius: 14,
    padding: 16,
    marginHorizontal: 16,
    marginTop: 12,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.05,
    shadowRadius: 3,
    elevation: 1,
  },
  sectionTitle: {
    fontSize: 13,
    fontWeight: '700',
    color: colors.muted,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
    marginBottom: 12,
  },
  banner: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    borderWidth: 1,
    borderRadius: 10,
    padding: 12,
  },
  bannerIcon: { marginRight: 8, marginTop: 1 },
  bannerText: { flex: 1, fontSize: 14, lineHeight: 20 },
  statBox: { flex: 1, alignItems: 'center' },
  statValue: { fontSize: 22, fontWeight: '700', color: colors.text },
  statLabel: { fontSize: 12, color: colors.muted, marginTop: 2 },
  empty: { alignItems: 'center', paddingVertical: 48, paddingHorizontal: 24 },
  emptyTitle: { fontSize: 18, fontWeight: '600', color: colors.text, marginTop: 12, marginBottom: 6 },
  emptyText: { fontSize: 14, color: colors.muted, textAlign: 'center', lineHeight: 20 },
});
