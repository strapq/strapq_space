// Settings: profile, verification/onboarding status (complete on web), vehicle, location + notification
// permissions, wallet link, sign out.
import React, { useCallback, useState } from 'react';
import { Alert, Linking, RefreshControl, ScrollView, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import Constants from 'expo-constants';
import * as Notifications from 'expo-notifications';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../hooks/useAuth';
import { useDriver } from '../hooks/useDriver';
import { useLocationTracking } from '../hooks/useLocationTracking';
import { registerForPushNotifications } from '../services/push';
import { Banner, Button, Card, SectionTitle, colors } from '../components/ui';
import { naira, openWeb } from '../utils/format';
import { API_ORIGIN, WEB_URL } from '../config';

// models.User.verification_status: pending | under_review | verified | rejected | suspended
const VERIFICATION = {
  verified: { label: 'Verified', bg: colors.emeraldSoft, fg: colors.emeraldText, icon: 'shield-checkmark' },
  pending: { label: 'Not submitted', bg: '#fef3c7', fg: colors.amberText, icon: 'time' },
  under_review: { label: 'Under review', bg: '#dbeafe', fg: '#1e40af', icon: 'hourglass' },
  rejected: { label: 'Rejected', bg: '#fee2e2', fg: colors.redText, icon: 'close-circle' },
  suspended: { label: 'Suspended', bg: '#fee2e2', fg: colors.redText, icon: 'ban' },
};

const PERMISSION_LABEL = { granted: 'Allowed', denied: 'Denied', undetermined: 'Not asked yet' };

function Pill({ bg, fg, icon, text }) {
  return (
    <View style={[styles.pill, { backgroundColor: bg }]}>
      {icon ? <Ionicons name={icon} size={12} color={fg} /> : null}
      <Text style={[styles.pillText, { color: fg }]}>{text}</Text>
    </View>
  );
}

function Row({ label, value, children, onPress, last }) {
  const Wrapper = onPress ? TouchableOpacity : View;
  return (
    <Wrapper style={[styles.row, last ? null : styles.rowBorder]} onPress={onPress}>
      <Text style={styles.rowLabel}>{label}</Text>
      {children || <Text style={styles.rowValue} numberOfLines={1}>{value != null && value !== '' ? value : '—'}</Text>}
      {onPress ? <Ionicons name="chevron-forward" size={16} color={colors.faint} style={styles.chevron} /> : null}
    </Wrapper>
  );
}

export default function SettingsScreen() {
  const { user, logout, refreshUser } = useAuth();
  const { status, activeCount, vehicleLabels, changeAvailability } = useDriver();
  const location = useLocationTracking();
  const [notifStatus, setNotifStatus] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [signingOut, setSigningOut] = useState(false);

  const checkNotifications = useCallback(async () => {
    try {
      const { status: s } = await Notifications.getPermissionsAsync();
      setNotifStatus(s);
    } catch (e) {
      setNotifStatus(null);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      refreshUser();
      location.checkPermissions();
      checkNotifications();
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [refreshUser, checkNotifications])
  );

  const onRefresh = async () => {
    setRefreshing(true);
    await Promise.all([refreshUser(), location.checkPermissions(), checkNotifications()]);
    setRefreshing(false);
  };

  const verification = String(user?.verification_status || 'pending').toLowerCase();
  const v = VERIFICATION[verification] || { label: verification.replace(/_/g, ' '), bg: colors.bg, fg: colors.muted, icon: 'help-circle' };
  const verified = verification === 'verified';
  const onboarded = !!user?.driver_onboarding_complete;
  const vehicle = [user?.vehicle_color, user?.vehicle_make, user?.vehicle_model_name].filter(Boolean).join(' ');
  const fg = location.permissions.foreground;
  const bg = location.permissions.background;

  const enableLocation = async () => {
    if (fg === 'denied') return Linking.openSettings();
    const ok = await location.requestForeground();
    if (!ok) {
      Alert.alert('Location is off', 'Allow location access in Settings so strapQ can match you to jobs.', [
        { text: 'Not now', style: 'cancel' },
        { text: 'Open Settings', onPress: () => Linking.openSettings() },
      ]);
    }
    return undefined;
  };

  const enableNotifications = async () => {
    if (notifStatus === 'denied') return Linking.openSettings();
    await registerForPushNotifications();
    await checkNotifications();
    return undefined;
  };

  const doLogout = async () => {
    setSigningOut(true);
    try {
      // Don't leave the driver "available" with nobody holding the phone
      if (status === 'online' && activeCount === 0) {
        await changeAvailability('offline').catch(() => null);
      }
    } finally {
      await logout();
      setSigningOut(false);
    }
  };

  const handleLogout = () => {
    Alert.alert(
      'Sign out',
      activeCount > 0
        ? `You have ${activeCount} active deliver${activeCount === 1 ? 'y' : 'ies'}. Signing out stops live location for the customer.`
        : 'Are you sure you want to sign out?',
      [
        { text: 'Cancel', style: 'cancel' },
        { text: 'Sign out', style: 'destructive', onPress: doLogout },
      ]
    );
  };

  return (
    <ScrollView
      style={styles.container}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.emerald} colors={[colors.emerald]} />}
    >
      {/* Profile */}
      <View style={styles.profile}>
        <View style={styles.avatar}>
          <Text style={styles.avatarText}>{user?.full_name?.charAt(0)?.toUpperCase() || 'D'}</Text>
        </View>
        <Text style={styles.name}>{user?.full_name || 'Driver'}</Text>
        <Text style={styles.email}>{user?.email}</Text>
        <View style={styles.profilePills}>
          <Pill bg={v.bg} fg={v.fg} icon={v.icon} text={v.label} />
          {user?.rating != null ? (
            <Pill bg="rgba(255,255,255,0.12)" fg="#fff" icon="star" text={Number(user.rating).toFixed(1)} />
          ) : null}
        </View>
      </View>

      {/* Verification + onboarding */}
      <Card>
        <SectionTitle>Driver account</SectionTitle>
        <Row label="Verification">
          <Pill bg={v.bg} fg={v.fg} icon={v.icon} text={v.label} />
        </Row>
        <Row label="Driver onboarding" last>
          <Pill
            bg={onboarded ? colors.emeraldSoft : '#fef3c7'}
            fg={onboarded ? colors.emeraldText : colors.amberText}
            icon={onboarded ? 'checkmark-circle' : 'construct'}
            text={onboarded ? 'Complete' : 'Incomplete'}
          />
        </Row>
        {!verified ? (
          <>
            <Banner type={verification === 'rejected' || verification === 'suspended' ? 'error' : 'warning'} style={styles.mt}>
              {verification === 'rejected'
                ? 'Your verification was rejected. Re-submit your documents on the web to start receiving jobs.'
                : verification === 'suspended'
                  ? 'Your account is suspended. Contact support@strapq.com.'
                  : verification === 'under_review'
                    ? 'Your documents are being reviewed. You will start receiving jobs once approved.'
                    : 'Submit your identity, licence and guarantor on the web to start receiving jobs.'}
            </Banner>
            {verification !== 'under_review' && verification !== 'suspended' ? (
              <Button variant="primary" icon="open-outline" title="Complete verification on web" onPress={() => openWeb('verification')} style={styles.mt} />
            ) : null}
          </>
        ) : null}
        {!onboarded ? (
          <Button variant="outline" icon="open-outline" title="Complete onboarding on web" onPress={() => openWeb('onboarding')} style={styles.mt} />
        ) : null}
      </Card>

      {/* Vehicle */}
      <Card>
        <SectionTitle>Vehicle</SectionTitle>
        <Row label="Type" value={user?.vehicle_type ? vehicleLabels[user.vehicle_type] || user.vehicle_type : null} />
        <Row label="Plate" value={user?.vehicle_plate} />
        <Row label="Vehicle" value={vehicle || null} last />
        <TouchableOpacity onPress={() => openWeb('onboarding')}>
          <Text style={styles.link}>Update vehicle details on web</Text>
        </TouchableOpacity>
      </Card>

      {/* Permissions */}
      <Card>
        <SectionTitle>Location & notifications</SectionTitle>
        <Row label="Location (while using)" value={PERMISSION_LABEL[fg] || '—'} />
        <Row label="Background location" value={PERMISSION_LABEL[bg] || '—'} />
        <Row label="Live tracking" value={location.isTracking ? (location.backgroundActive ? 'On (background)' : 'On') : 'Off'} />
        <Row label="Notifications" value={PERMISSION_LABEL[notifStatus] || '—'} last />
        {fg !== 'granted' ? (
          <Button variant="success" icon="location-outline" title="Allow location" onPress={enableLocation} style={styles.mt} />
        ) : null}
        {fg === 'granted' && bg !== 'granted' ? (
          <Button
            variant="outline"
            icon="locate-outline"
            title="Allow background location"
            onPress={() => location.requestBackground()}
            style={styles.mt}
          />
        ) : null}
        {notifStatus !== 'granted' ? (
          <Button variant="outline" icon="notifications-outline" title="Enable job notifications" onPress={enableNotifications} style={styles.mt} />
        ) : null}
        <Text style={styles.help}>
          Background location is only used while you carry a delivery, so customers can follow it.
        </Text>
      </Card>

      {/* Account */}
      <Card>
        <SectionTitle>Account</SectionTitle>
        <Row label="Phone" value={user?.phone} />
        <Row label="Wallet" value={naira(user?.wallet_balance)} onPress={() => openWeb('wallet')} />
        <Row label="Trust tier" value={String(user?.trust_tier || 'bronze').toUpperCase()} />
        <Row label="Help" value="support@strapq.com" onPress={() => Linking.openURL('mailto:support@strapq.com')} last />
      </Card>

      <View style={styles.signOut}>
        <Button variant="danger" icon="log-out-outline" title="Sign out" onPress={handleLogout} loading={signingOut} />
      </View>

      <Text style={styles.version}>
        strapQ Driver v{Constants.expoConfig?.version || '1.0.0'}
        {__DEV__ ? `\nAPI ${API_ORIGIN || 'not set'} · Web ${WEB_URL || 'not set'}` : ''}
      </Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },
  mt: { marginTop: 12 },
  profile: { backgroundColor: colors.navy, alignItems: 'center', paddingVertical: 24, paddingHorizontal: 20 },
  avatar: { width: 72, height: 72, borderRadius: 36, backgroundColor: colors.emerald, alignItems: 'center', justifyContent: 'center', marginBottom: 12 },
  avatarText: { color: '#fff', fontSize: 30, fontWeight: '800' },
  name: { color: '#fff', fontSize: 20, fontWeight: '700' },
  email: { color: colors.faint, fontSize: 14, marginTop: 2 },
  profilePills: { flexDirection: 'row', marginTop: 12 },
  pill: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999, marginHorizontal: 3 },
  pillText: { fontSize: 12, fontWeight: '700', marginLeft: 4 },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 12 },
  rowBorder: { borderBottomWidth: 1, borderBottomColor: colors.bg },
  rowLabel: { fontSize: 15, color: colors.text, marginRight: 12 },
  rowValue: { fontSize: 14, color: colors.muted, flexShrink: 1, textAlign: 'right' },
  chevron: { marginLeft: 6 },
  link: { color: colors.blue, fontSize: 14, fontWeight: '600', marginTop: 10 },
  help: { fontSize: 12, color: colors.muted, marginTop: 12, lineHeight: 18 },
  signOut: { marginHorizontal: 16, marginTop: 20 },
  version: { textAlign: 'center', color: colors.faint, fontSize: 12, marginVertical: 24, lineHeight: 18 },
});
