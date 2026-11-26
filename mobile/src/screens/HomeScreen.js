// Home: availability (go available / new trip / offline), city, matchability issues, active jobs.
import React, { useCallback, useState } from 'react';
import { Alert, Linking, Platform, RefreshControl, ScrollView, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useFocusEffect, useNavigation } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '../hooks/useAuth';
import { useDriver } from '../hooks/useDriver';
import { useLocationTracking } from '../hooks/useLocationTracking';
import IssuesList from '../components/IssuesList';
import CapacityStepper from '../components/CapacityStepper';
import { Banner, Button, Card, SectionTitle, StatBox, colors } from '../components/ui';
import { naira, statusColors, statusLabel, timeAgo } from '../utils/format';

/** Same state machine as the web AvailabilityCard. */
function availabilityState(availability) {
  const status = availability?.status || 'offline';
  if (status === 'online') return 'available';
  if (availability?.active_trip) return 'on_trip';
  if (status === 'busy' || status === 'away') return 'trip_done';
  return 'offline';
}

export default function HomeScreen() {
  const navigation = useNavigation();
  const { user } = useAuth();
  const {
    availability, availabilityAction, changeAvailability, refreshLive, refreshPrefs, refreshAvailability,
    pendingJobs, activeJobs, activeCount, jobStats, errors, prefs, FOCUS_MAX_AGE_MS,
  } = useDriver();
  const location = useLocationTracking();
  const [refreshing, setRefreshing] = useState(false);

  useFocusEffect(
    useCallback(() => {
      refreshAvailability({ maxAge: FOCUS_MAX_AGE_MS });
    }, [refreshAvailability, FOCUS_MAX_AGE_MS])
  );

  const onRefresh = async () => {
    setRefreshing(true);
    await Promise.all([refreshLive(), refreshPrefs()]);
    setRefreshing(false);
  };

  const change = async (mode) => {
    try {
      const res = await changeAvailability(mode);
      if (mode !== 'offline' && res?.issues?.length) {
        Alert.alert(res.message || 'Availability updated', res.issues[0]);
      }
    } catch (e) {
      const denied = e?.cause?.code === 'LOCATION_DENIED';
      Alert.alert(
        'Could not update availability',
        e.message,
        denied
          ? [
              { text: 'Cancel', style: 'cancel' },
              { text: 'Open Settings', onPress: () => Linking.openSettings() },
            ]
          : undefined
      );
    }
  };

  const state = availabilityState(availability);
  const city = availability?.city;
  const capacity = availability?.capacity || 1;
  const busy = Boolean(availabilityAction);
  const loadingFirst = !availability && !errors.availability;

  const theme = {
    offline: {
      tint: '#64748b', bg: '#f8fafc', border: colors.border, icon: 'power',
      title: "You're offline",
      subtitle: 'Go available to start receiving delivery jobs in your city.',
    },
    available: {
      tint: colors.emerald, bg: '#ecfdf5', border: '#a7f3d0', icon: 'navigate',
      title: city ? `Available in ${city}` : 'Available',
      subtitle: activeCount > 0
        ? `Carrying ${activeCount} of ${capacity} orders · still taking jobs nearby`
        : `Looking for jobs near you${availability?.last_location_at ? ` · location updated ${timeAgo(availability.last_location_at)}` : ''}`,
    },
    on_trip: {
      tint: colors.violet, bg: colors.violetSoft, border: colors.violetBorder, icon: 'car',
      title: capacity > 1
        ? `Full · ${activeCount} of ${capacity} orders`
        : `On a trip${availability?.active_trip ? ` · ${availability.active_trip.tracking_code}` : ''}`,
      subtitle: capacity > 1
        ? 'New offers pause until you finish one. Live location is shared with customers.'
        : 'Your live location is being shared with the customer.',
    },
    trip_done: {
      tint: colors.amber, bg: colors.amberSoft, border: colors.amberBorder, icon: 'checkmark-circle',
      title: 'Delivery complete',
      subtitle: 'Ready for the next one? We will look for jobs from where you are now.',
    },
  }[state];

  return (
    <ScrollView
      style={styles.container}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.emerald} colors={[colors.emerald]} />}
    >
      <View style={styles.hero}>
        <Text style={styles.hello}>Hi {user?.full_name?.split(' ')[0] || 'driver'}</Text>
        {user?.rating != null ? (
          <View style={styles.rating}>
            <Ionicons name="star" size={14} color="#facc15" />
            <Text style={styles.ratingText}>{Number(user.rating).toFixed(1)}</Text>
          </View>
        ) : null}
      </View>

      <Card style={styles.statsCard}>
        <View style={styles.statsRow}>
          <StatBox value={pendingJobs.length} label="Offers" color={colors.amber} />
          <StatBox value={activeCount} label="Active" color={colors.violet} />
          <StatBox value={jobStats?.completed ?? 0} label="Completed" color={colors.emerald} />
        </View>
      </Card>

      {/* Availability */}
      <Card style={[styles.availability, { backgroundColor: theme.bg, borderColor: theme.border }]}>
        <View style={styles.availHeader}>
          <View style={[styles.availIcon, { backgroundColor: '#fff' }]}>
            <Ionicons name={theme.icon} size={22} color={theme.tint} />
          </View>
          <View style={styles.availText}>
            <Text style={styles.availTitle} testID="availability-title">
              {loadingFirst ? 'Checking your status…' : theme.title}
            </Text>
            <Text style={styles.availSubtitle}>{theme.subtitle}</Text>
          </View>
        </View>

        {state === 'offline' ? (
          <Button
            variant="success"
            icon="location"
            title="Go Available"
            loading={availabilityAction === 'available'}
            disabled={busy || loadingFirst}
            onPress={() => change('available')}
            testID="go-available"
          />
        ) : null}

        {state === 'available' ? (
          <View style={styles.row}>
            <Button
              variant="outline"
              icon="refresh"
              title="Refresh location"
              loading={availabilityAction === 'available'}
              disabled={busy}
              onPress={() => change('available')}
              style={styles.flex}
            />
            <Button
              variant="danger"
              icon="power"
              title="Go Offline"
              loading={availabilityAction === 'offline'}
              disabled={busy}
              onPress={() => change('offline')}
              style={[styles.flex, styles.gap]}
            />
          </View>
        ) : null}

        {state === 'trip_done' ? (
          <View style={styles.row}>
            <Button
              variant="success"
              icon="navigate"
              title="Ready for New Trip"
              loading={availabilityAction === 'new_trip'}
              disabled={busy}
              onPress={() => change('new_trip')}
              style={styles.flex2}
            />
            <Button
              variant="outline"
              title="Offline"
              loading={availabilityAction === 'offline'}
              disabled={busy}
              onPress={() => change('offline')}
              style={[styles.flex, styles.gap]}
            />
          </View>
        ) : null}

        {state === 'on_trip' ? (
          <Button variant="primary" icon="list" title="View active jobs" onPress={() => navigation.navigate('Jobs')} />
        ) : null}

        {errors.availabilityAction ? (
          <Banner type="error" style={styles.mt}>{errors.availabilityAction}</Banner>
        ) : null}
        {errors.availability && !availability ? (
          <Banner type="error" style={styles.mt}>{errors.availability}</Banner>
        ) : null}
      </Card>

      {/* Why the matcher may skip this driver */}
      <View style={styles.px}>
        <IssuesList issues={availability?.issues} />
      </View>

      {/* Multi-order capacity (same control as the web driver app) */}
      {prefs ? (
        <Card>
          <CapacityStepper />
        </Card>
      ) : null}

      {/* Live location */}
      <Card>
        <SectionTitle>Live location</SectionTitle>
        <View style={styles.locRow}>
          <View style={[styles.dot, { backgroundColor: location.isTracking ? '#22c55e' : '#cbd5e1' }]} />
          <Text style={styles.locText}>
            {location.isTracking
              ? `Sharing${location.lastPostedAt ? ` · sent ${timeAgo(new Date(location.lastPostedAt).toISOString())}` : ''}`
              : location.shouldTrack
                ? 'Waiting for location permission'
                : 'Off while you are offline'}
          </Text>
        </View>
        {location.needsBackground ? (
          <View style={styles.locRow}>
            <View style={[styles.dot, { backgroundColor: location.backgroundActive ? '#22c55e' : colors.amber }]} />
            <Text style={styles.locText}>
              {location.backgroundActive
                ? 'Background tracking on for your delivery'
                : 'Background tracking off: customers lose your position when the app is closed'}
            </Text>
          </View>
        ) : null}
        {location.currentLocation ? (
          <Text style={styles.coords}>
            {location.currentLocation.lat.toFixed(4)}, {location.currentLocation.lng.toFixed(4)}
            {location.currentLocation.speed != null ? ` · ${location.currentLocation.speed.toFixed(0)} km/h` : ''}
          </Text>
        ) : null}
        {location.needsBackground && !location.backgroundActive ? (
          <Button
            small
            variant="outline"
            icon="locate"
            title="Allow background location"
            onPress={() => location.requestBackground()}
            style={styles.mt}
          />
        ) : null}
        {location.error && location.shouldTrack ? <Banner type="warning" style={styles.mt}>{location.error}</Banner> : null}
      </Card>

      {/* Active jobs shortcut */}
      {activeJobs.length > 0 ? (
        <Card>
          <SectionTitle>Active deliveries</SectionTitle>
          {activeJobs.map((job) => {
            const sc = statusColors[job.status] || statusColors.pending;
            const track = location.trackingFor(job.id);
            return (
              <TouchableOpacity
                key={job.id}
                style={styles.jobRow}
                onPress={() => navigation.navigate('JobDetail', { jobId: job.id, job })}
              >
                <View style={styles.flex}>
                  <Text style={styles.jobCode}>{job.tracking_code}</Text>
                  <Text style={styles.jobSub} numberOfLines={1}>
                    {job.pickup_location?.city || 'Pickup'} → {job.delivery_location?.city || 'Drop-off'}
                    {track?.eta_minutes != null ? ` · ETA ${track.eta_minutes} min` : ''}
                  </Text>
                </View>
                <View style={styles.jobRight}>
                  <View style={[styles.badge, { backgroundColor: sc.bg }]}>
                    <Text style={[styles.badgeText, { color: sc.text }]}>{statusLabel(job.status)}</Text>
                  </View>
                  <Text style={styles.jobPay}>{naira(job.driver_payout)}</Text>
                </View>
              </TouchableOpacity>
            );
          })}
        </Card>
      ) : null}

      {pendingJobs.length > 0 ? (
        <Card>
          <Button
            variant="success"
            icon="notifications"
            title={`${pendingJobs.length} job offer${pendingJobs.length === 1 ? '' : 's'} waiting`}
            onPress={() => navigation.navigate('Offers')}
          />
        </Card>
      ) : null}

      <View style={styles.bottom} />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },
  hero: {
    backgroundColor: colors.navy,
    paddingHorizontal: 20,
    paddingTop: 16,
    paddingBottom: 44,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  hello: { color: '#fff', fontSize: 22, fontWeight: '700' },
  rating: { flexDirection: 'row', alignItems: 'center', backgroundColor: 'rgba(255,255,255,0.12)', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999 },
  ratingText: { color: '#fff', marginLeft: 4, fontWeight: '600' },
  statsCard: { marginTop: -32 },
  statsRow: { flexDirection: 'row' },
  availability: { borderWidth: 1 },
  availHeader: { flexDirection: 'row', alignItems: 'flex-start', marginBottom: 14 },
  availIcon: { width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center', marginRight: 12 },
  availText: { flex: 1 },
  availTitle: { fontSize: 18, fontWeight: '700', color: colors.text },
  availSubtitle: { fontSize: 14, color: colors.muted, marginTop: 2, lineHeight: 20 },
  row: { flexDirection: 'row' },
  flex: { flex: 1 },
  flex2: { flex: 2 },
  gap: { marginLeft: 8 },
  mt: { marginTop: 12 },
  px: { paddingHorizontal: 16 },
  locRow: { flexDirection: 'row', alignItems: 'center', marginBottom: 8 },
  dot: { width: 10, height: 10, borderRadius: 5, marginRight: 10 },
  locText: { flex: 1, fontSize: 14, color: colors.text },
  coords: { fontSize: 12, color: colors.muted, fontFamily: Platform.select({ ios: 'Menlo', default: 'monospace' }), marginTop: 2 },
  jobRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderTopWidth: 1, borderTopColor: colors.bg },
  jobCode: { fontSize: 15, fontWeight: '600', color: colors.text },
  jobSub: { fontSize: 13, color: colors.muted, marginTop: 2 },
  jobRight: { alignItems: 'flex-end', marginLeft: 8 },
  badge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999 },
  badgeText: { fontSize: 11, fontWeight: '700' },
  jobPay: { fontSize: 14, fontWeight: '700', color: colors.emerald, marginTop: 4 },
  bottom: { height: 32 },
});
