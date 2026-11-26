// Why the matcher may skip this driver (from /driver/availability `issues`), each with a fix-it action.
import React, { useState } from 'react';
import { Alert, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import api from '../services/api';
import { useAuth } from '../hooks/useAuth';
import { useDriver } from '../hooks/useDriver';
import { errorText, openWeb } from '../utils/format';
import { Button, colors } from './ui';

/** Pick the action that resolves an issue. Issue strings come from drivers._matchability_issues. */
function actionFor(issue) {
  const s = issue.toLowerCase();
  if (s.includes('verified') || s.includes('verification')) {
    return { kind: 'web', key: 'verification', label: 'Complete verification on web' };
  }
  if (s.includes('onboarding') || s.includes('vehicle')) {
    return { kind: 'web', key: 'onboarding', label: 'Complete onboarding on web' };
  }
  if (s.includes('driver role')) return { kind: 'switch', label: 'Switch to driver role' };
  if (s.includes('location') || s.includes('city')) return { kind: 'refresh', label: 'Refresh location' };
  return { kind: 'web', key: 'driver', label: 'Open strapQ on the web' };
}

export default function IssuesList({ issues }) {
  const { refreshUser } = useAuth();
  const { changeAvailability, refreshAvailability, availabilityAction } = useDriver();
  const [busy, setBusy] = useState(null);

  if (!issues?.length) return null;

  const run = async (issue, action) => {
    if (action.kind === 'web') return openWeb(action.key);
    setBusy(issue);
    try {
      if (action.kind === 'switch') {
        await api.switchRole('driver');
        await refreshUser();
        await refreshAvailability();
      } else {
        await changeAvailability('available');
      }
    } catch (e) {
      Alert.alert('Could not fix this', e?.message || errorText(e));
    } finally {
      setBusy(null);
    }
    return undefined;
  };

  return (
    <View style={styles.box} testID="availability-issues">
      <View style={styles.header}>
        <Ionicons name="alert-circle" size={20} color={colors.amberText} />
        <Text style={styles.headerText}>
          {issues.length === 1 ? "You won't get jobs until this is fixed" : `You won't get jobs until these ${issues.length} things are fixed`}
        </Text>
      </View>
      {issues.map((issue) => {
        const action = actionFor(issue);
        return (
          <View key={issue} style={styles.item}>
            <Text style={styles.itemText}>{issue}</Text>
            <Button
              small
              variant={action.kind === 'web' ? 'primary' : 'outline'}
              icon={action.kind === 'web' ? 'open-outline' : 'refresh'}
              title={action.label}
              loading={busy === issue || (action.kind === 'refresh' && availabilityAction === 'available')}
              onPress={() => run(issue, action)}
              style={styles.itemButton}
            />
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    backgroundColor: colors.amberSoft,
    borderColor: colors.amberBorder,
    borderWidth: 1,
    borderRadius: 12,
    padding: 14,
    marginTop: 12,
  },
  header: { flexDirection: 'row', alignItems: 'center', marginBottom: 6 },
  headerText: { flex: 1, marginLeft: 8, fontSize: 15, fontWeight: '700', color: colors.amberText },
  item: { paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.amberBorder, marginTop: 8 },
  itemText: { fontSize: 14, color: '#78350f', lineHeight: 20, marginBottom: 8 },
  itemButton: { alignSelf: 'flex-start' },
});
