// "Take up to N orders at once" stepper — capped by the platform and the driver's company.
// Mirrors OrderCapacityStepper in frontend/src/components/driver/JobNegotiation.js.
import React, { useState } from 'react';
import { Alert, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useDriver } from '../hooks/useDriver';
import { errorText } from '../utils/format';
import { colors } from './ui';

export default function CapacityStepper() {
  const { prefs, savePrefs } = useDriver();
  const [saving, setSaving] = useState(false);
  if (!prefs) return null;
  const value = prefs.max_active_orders || 1;
  const max = prefs.allowed_max || 1;

  const save = async (next) => {
    if (next < 1 || next > max || next === value) return;
    setSaving(true);
    try {
      await savePrefs(next);
    } catch (e) {
      Alert.alert('Orders at once', errorText(e, 'Could not update'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <View style={styles.row}>
      <View style={styles.info}>
        <Text style={styles.label}>Orders at once</Text>
        <Text style={styles.sub}>
          {prefs.active_count || 0} active of {prefs.capacity || value}
          {prefs.company ? ` · ${prefs.company} allows ${max}` : ''}
        </Text>
      </View>
      <TouchableOpacity
        style={[styles.step, (saving || value <= 1) && styles.disabled]}
        disabled={saving || value <= 1}
        onPress={() => save(value - 1)}
      >
        <Text style={styles.stepText}>−</Text>
      </TouchableOpacity>
      <Text style={styles.value}>{value}</Text>
      <TouchableOpacity
        style={[styles.step, (saving || value >= max) && styles.disabled]}
        disabled={saving || value >= max}
        onPress={() => save(value + 1)}
      >
        <Text style={styles.stepText}>+</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 4 },
  info: { flex: 1 },
  label: { fontSize: 16, color: colors.text },
  sub: { fontSize: 13, color: colors.muted, marginTop: 2 },
  step: {
    width: 36,
    height: 36,
    borderRadius: 18,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#fff',
  },
  stepText: { fontSize: 20, color: colors.text, fontWeight: '600', marginTop: -2 },
  value: { width: 32, textAlign: 'center', fontSize: 18, fontWeight: '700', color: colors.text },
  disabled: { opacity: 0.4 },
});
