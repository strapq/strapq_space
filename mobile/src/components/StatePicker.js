// Simple bottom-sheet picker for a Nigerian state (no extra native deps).
import React, { useState } from 'react';
import { FlatList, Modal, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { NIGERIAN_STATES } from '../utils/nigeria';
import { colors } from './ui';

export default function StatePicker({ value, onChange, placeholder = 'Select state', allowAny = false, style }) {
  const [open, setOpen] = useState(false);
  const options = allowAny ? ['', ...NIGERIAN_STATES] : NIGERIAN_STATES;
  return (
    <>
      <TouchableOpacity style={[styles.field, style]} onPress={() => setOpen(true)} activeOpacity={0.8}>
        <Text style={[styles.fieldText, !value && styles.placeholder]} numberOfLines={1}>{value || placeholder}</Text>
        <Ionicons name="chevron-down" size={16} color={colors.muted} />
      </TouchableOpacity>
      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}>
        <TouchableOpacity style={styles.backdrop} activeOpacity={1} onPress={() => setOpen(false)}>
          <View style={styles.sheet}>
            <Text style={styles.title}>{placeholder}</Text>
            <FlatList
              data={options}
              keyExtractor={(s) => s || 'any'}
              renderItem={({ item }) => (
                <TouchableOpacity style={styles.row} onPress={() => { onChange(item); setOpen(false); }}>
                  <Text style={[styles.rowText, item === value && styles.rowActive]}>{item || placeholder}</Text>
                  {item === value ? <Ionicons name="checkmark" size={18} color={colors.emerald} /> : null}
                </TouchableOpacity>
              )}
            />
          </View>
        </TouchableOpacity>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  field: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    borderWidth: 1, borderColor: colors.border, borderRadius: 10, paddingHorizontal: 12, height: 44, backgroundColor: '#fff',
  },
  fieldText: { fontSize: 14, color: colors.text, flex: 1, marginRight: 6 },
  placeholder: { color: colors.faint },
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.5)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 16, maxHeight: '70%' },
  title: { fontSize: 16, fontWeight: '700', color: colors.text, marginBottom: 8 },
  row: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: colors.bg },
  rowText: { fontSize: 15, color: colors.text },
  rowActive: { color: colors.emerald, fontWeight: '700' },
});
