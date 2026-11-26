// My Jobs: accepted jobs from GET /driver/jobs (shared DriverDataProvider state), active first, then history.
import React, { useCallback, useMemo, useState } from 'react';
import { FlatList, RefreshControl, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { useDriver } from '../hooks/useDriver';
import { useLocationTracking } from '../hooks/useLocationTracking';
import { Banner, Card, EmptyState, colors } from '../components/ui';
import { isOpenJob, naira, statusColors, statusLabel, timeAgo } from '../utils/format';

const FILTERS = [
  { key: 'active', label: 'Active' },
  { key: 'history', label: 'History' },
];

/** One-line "what's next" for an open job (same handover states as the web DriverHandoverActions). */
function nextStep(job) {
  const h = job.handover || {};
  if (job.status === 'matched') {
    if (h.awaiting_vendor_confirmation) return { icon: 'hourglass-outline', text: `Vendor confirming ${h.pickup_driver_item_count} item(s)`, color: colors.amberText };
    return { icon: 'cube-outline', text: 'Go to pickup and count the items', color: colors.blue };
  }
  if (job.status === 'in_transit') {
    return { icon: 'key-outline', text: h.require_code === false ? 'Deliver to the recipient' : 'Get the 6-digit code at drop-off', color: colors.emerald };
  }
  return null;
}

function JobCard({ job, eta, onPress }) {
  const sc = statusColors[job.status] || statusColors.pending;
  const step = isOpenJob(job) ? nextStep(job) : null;
  return (
    <TouchableOpacity activeOpacity={0.85} onPress={onPress}>
      <Card>
        <View style={styles.cardHeader}>
          <Text style={styles.code}>{job.tracking_code}</Text>
          <View style={[styles.badge, { backgroundColor: sc.bg }]}>
            <Text style={[styles.badgeText, { color: sc.text }]}>{statusLabel(job.status)}</Text>
          </View>
        </View>

        <View style={styles.routeRow}>
          <View style={[styles.dot, { backgroundColor: colors.blue }]} />
          <Text style={styles.routeText} numberOfLines={1}>
            {job.pickup_location?.address || job.pickup_location?.city || 'Pickup'}
          </Text>
        </View>
        <View style={styles.routeRow}>
          <View style={[styles.dot, { backgroundColor: colors.emerald }]} />
          <Text style={styles.routeText} numberOfLines={1}>
            {job.delivery_location?.address || job.delivery_location?.city || 'Drop-off'}
          </Text>
        </View>

        {step ? (
          <View style={styles.step}>
            <Ionicons name={step.icon} size={14} color={step.color} />
            <Text style={[styles.stepText, { color: step.color }]}>{step.text}</Text>
            {eta != null ? <Text style={styles.eta}>ETA {eta} min</Text> : null}
          </View>
        ) : null}

        <View style={styles.footer}>
          <Text style={styles.meta}>
            {(job.items || []).length} item{(job.items || []).length === 1 ? '' : 's'}
            {job.accepted_at ? ` · accepted ${timeAgo(job.accepted_at)}` : ''}
          </Text>
          <Text style={styles.pay}>{naira(job.driver_payout)}</Text>
        </View>
      </Card>
    </TouchableOpacity>
  );
}

export default function JobsScreen({ navigation }) {
  const { jobs, jobStats, refreshJobs, loaded, errors, FOCUS_MAX_AGE_MS } = useDriver();
  const { trackingFor } = useLocationTracking();
  const [filter, setFilter] = useState('active');
  const [refreshing, setRefreshing] = useState(false);

  useFocusEffect(
    useCallback(() => {
      refreshJobs({ maxAge: FOCUS_MAX_AGE_MS });
    }, [refreshJobs, FOCUS_MAX_AGE_MS])
  );

  const onRefresh = async () => {
    setRefreshing(true);
    await refreshJobs();
    setRefreshing(false);
  };

  const data = useMemo(
    () => jobs.filter((j) => (filter === 'active' ? isOpenJob(j) : !isOpenJob(j))),
    [jobs, filter]
  );
  const activeTotal = useMemo(() => jobs.filter(isOpenJob).length, [jobs]);

  return (
    <View style={styles.container}>
      <View style={styles.summary}>
        <Summary value={activeTotal} label="Active" />
        <Summary value={jobStats?.in_transit ?? 0} label="In transit" />
        <Summary value={jobStats?.completed ?? 0} label="Delivered" />
      </View>

      <View style={styles.filters}>
        {FILTERS.map((f) => (
          <TouchableOpacity
            key={f.key}
            style={[styles.filter, filter === f.key ? styles.filterOn : null]}
            onPress={() => setFilter(f.key)}
          >
            <Text style={[styles.filterText, filter === f.key ? styles.filterTextOn : null]}>{f.label}</Text>
          </TouchableOpacity>
        ))}
      </View>

      {errors.jobs ? <Banner type="error" style={styles.banner}>{errors.jobs}</Banner> : null}

      <FlatList
        data={data}
        keyExtractor={(item) => item.id}
        renderItem={({ item }) => (
          <JobCard
            job={item}
            eta={trackingFor(item.id)?.eta_minutes ?? null}
            onPress={() => navigation.navigate('JobDetail', { jobId: item.id, job: item })}
          />
        )}
        contentContainerStyle={styles.list}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.emerald} colors={[colors.emerald]} />}
        ListEmptyComponent={
          loaded.jobs ? (
            <EmptyState
              icon={filter === 'active' ? 'car-outline' : 'time-outline'}
              title={filter === 'active' ? 'No active deliveries' : 'No past deliveries yet'}
              text={filter === 'active' ? 'Accept an offer from the Offers tab and it will show up here.' : 'Delivered and cancelled jobs appear here.'}
            />
          ) : null
        }
      />
    </View>
  );
}

function Summary({ value, label }) {
  return (
    <View style={styles.summaryItem}>
      <Text style={styles.summaryValue}>{value}</Text>
      <Text style={styles.summaryLabel}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },
  summary: { flexDirection: 'row', backgroundColor: colors.navy, paddingVertical: 14 },
  summaryItem: { flex: 1, alignItems: 'center' },
  summaryValue: { color: '#fff', fontSize: 22, fontWeight: '700' },
  summaryLabel: { color: colors.faint, fontSize: 12, marginTop: 2 },
  filters: { flexDirection: 'row', marginHorizontal: 16, marginTop: 12, backgroundColor: '#e2e8f0', borderRadius: 10, padding: 3 },
  filter: { flex: 1, paddingVertical: 8, alignItems: 'center', borderRadius: 8 },
  filterOn: { backgroundColor: '#fff' },
  filterText: { fontSize: 14, color: colors.muted, fontWeight: '600' },
  filterTextOn: { color: colors.text },
  banner: { marginHorizontal: 16, marginTop: 12 },
  list: { paddingBottom: 32, flexGrow: 1 },
  cardHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 },
  code: { fontSize: 16, fontWeight: '700', color: colors.text },
  badge: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999 },
  badgeText: { fontSize: 11, fontWeight: '700' },
  routeRow: { flexDirection: 'row', alignItems: 'center', marginBottom: 6 },
  dot: { width: 8, height: 8, borderRadius: 4, marginRight: 10 },
  routeText: { flex: 1, fontSize: 14, color: colors.text },
  step: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.bg, borderRadius: 8, padding: 8, marginTop: 6 },
  stepText: { flex: 1, fontSize: 13, fontWeight: '600', marginLeft: 6 },
  eta: { fontSize: 12, color: colors.muted, marginLeft: 6 },
  footer: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.bg },
  meta: { fontSize: 12, color: colors.muted, flex: 1 },
  pay: { fontSize: 17, fontWeight: '800', color: colors.emerald },
});
