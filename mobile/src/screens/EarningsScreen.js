// Earnings: lifetime stats from GET /driver/stats (completion_rate, total_earnings…), wallet from /auth/me,
// and per-job payouts (driver_payout = delivery fee minus strapQ's 2% commission) from the shared jobs list.
import React, { useCallback, useMemo, useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import api from '../services/api';
import { useAuth } from '../hooks/useAuth';
import { useDriver } from '../hooks/useDriver';
import { Banner, Button, Card, SectionTitle, StatBox, colors } from '../components/ui';
import { errorText, naira, openWeb, timeAgo } from '../utils/format';

const TIER_COLORS = { bronze: '#b45309', silver: '#64748b', gold: '#ca8a04', platinum: '#0e7490' };

export default function EarningsScreen({ navigation }) {
  const { user, refreshUser } = useAuth();
  const { jobs, refreshJobs, FOCUS_MAX_AGE_MS } = useDriver();
  const [stats, setStats] = useState(null);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const loadStats = useCallback(async () => {
    try {
      setStats(await api.getDriverStats());
      setError(null);
    } catch (e) {
      if (e?.response?.status !== 401) setError(errorText(e, 'Could not load your earnings'));
    }
  }, []);

  // Refresh on every focus: stats + wallet change after each delivery
  useFocusEffect(
    useCallback(() => {
      loadStats();
      refreshUser();
      refreshJobs({ maxAge: FOCUS_MAX_AGE_MS });
    }, [loadStats, refreshUser, refreshJobs, FOCUS_MAX_AGE_MS])
  );

  const onRefresh = async () => {
    setRefreshing(true);
    await Promise.all([loadStats(), refreshUser(), refreshJobs()]);
    setRefreshing(false);
  };

  const delivered = useMemo(() => jobs.filter((j) => j.status === 'delivered'), [jobs]);
  const recent = delivered.slice(0, 10);
  const deliveredPayout = useMemo(() => delivered.reduce((sum, j) => sum + (Number(j.driver_payout) || 0), 0), [delivered]);
  const deliveredCommission = useMemo(() => delivered.reduce((sum, j) => sum + (Number(j.commission) || 0), 0), [delivered]);

  const completed = stats?.completed_jobs ?? 0;
  const cancelled = stats?.cancelled_jobs ?? 0;
  const rate = stats?.completion_rate; // 0..1
  const ratePct = rate != null && completed + cancelled > 0 ? `${Math.round(Number(rate) * 100)}%` : '—';
  // /driver/stats total_earnings sums gross delivery fees from the trip log; the driver's take-home is
  // driver_payout (fee minus strapQ's commission) as returned per job by /driver/jobs.
  const grossFees = Number(stats?.total_earnings) || 0;
  const avg = delivered.length > 0 ? naira(deliveredPayout / delivered.length) : '—';
  const tier = String(stats?.trust_tier || user?.trust_tier || 'bronze').toLowerCase();
  const wallet = Number(user?.wallet_balance) || 0;
  const debt = Number(user?.current_debt) || 0;

  return (
    <ScrollView
      style={styles.container}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.emerald} colors={[colors.emerald]} />}
    >
      <View style={styles.hero}>
        <Text style={styles.heroLabel}>Your earnings</Text>
        <Text style={styles.heroValue}>{naira(deliveredPayout)}</Text>
        <Text style={styles.heroSub}>
          {`Net payout on ${delivered.length} deliver${delivered.length === 1 ? 'y' : 'ies'} · fees minus 2% commission`}
        </Text>
        <View style={[styles.tier, { borderColor: TIER_COLORS[tier] || colors.faint }]}>
          <Ionicons name="ribbon-outline" size={12} color={TIER_COLORS[tier] || colors.faint} />
          <Text style={[styles.tierText, { color: TIER_COLORS[tier] || colors.faint }]}>{tier.toUpperCase()} TIER</Text>
        </View>
      </View>

      {error ? <Banner type="error" style={styles.banner}>{error}</Banner> : null}

      <Card>
        <View style={styles.statsRow}>
          <StatBox value={completed} label="Completed" color={colors.emerald} />
          <StatBox value={ratePct} label="Completion" color={colors.blue} />
          <StatBox
            value={stats?.rating != null ? Number(stats.rating).toFixed(1) : '—'}
            label={stats?.total_ratings ? `Rating (${stats.total_ratings})` : 'Rating'}
            color={colors.amber}
          />
        </View>
      </Card>

      <Card>
        <SectionTitle>Performance</SectionTitle>
        <Row label="Average payout per delivery" value={avg} />
        <Row label="Gross delivery fees (trip log)" value={stats ? naira(grossFees) : '—'} />
        <Row label="Cancelled trips" value={String(cancelled)} />
        <Row label="Distance driven" value={stats?.total_distance_km != null ? `${Number(stats.total_distance_km).toLocaleString()} km` : '—'} />
        <Row label="Current city" value={stats?.current_city || '—'} last />
      </Card>

      {/* Wallet: commission is charged to it when a job is accepted */}
      <Card>
        <SectionTitle>Wallet</SectionTitle>
        <View style={styles.walletRow}>
          <View style={styles.flex}>
            <Text style={styles.walletValue}>{naira(wallet)}</Text>
            <Text style={styles.walletSub}>Covers strapQ’s 2% commission when you accept jobs</Text>
          </View>
        </View>
        {debt > 0 ? (
          <Banner type={user?.debt_blocked ? 'error' : 'warning'} style={styles.mt}>
            {`Outstanding commission: ${naira(debt)}.${user?.debt_blocked ? ' You can’t accept jobs until it’s paid.' : ''}`}
          </Banner>
        ) : null}
        {user?.dva_account_number ? (
          <Text style={styles.dva}>
            Top up by transfer: {user.dva_bank_name || 'Bank'} · {user.dva_account_number}
            {user.dva_account_name ? ` (${user.dva_account_name})` : ''}
          </Text>
        ) : null}
        <Button variant="outline" icon="open-outline" title="Top up / withdraw on web" onPress={() => openWeb('wallet')} style={styles.mt} />
      </Card>

      <Card>
        <SectionTitle>Recent deliveries</SectionTitle>
        {recent.length === 0 ? (
          <Text style={styles.empty}>No completed deliveries yet. Payouts show here after each delivery.</Text>
        ) : (
          <>
            {recent.map((job) => (
              <TouchableOpacity
                key={job.id}
                style={styles.jobRow}
                onPress={() => navigation.navigate('JobDetail', { jobId: job.id, job })}
              >
                <View style={styles.flex}>
                  <Text style={styles.jobCode}>{job.tracking_code}</Text>
                  <Text style={styles.jobSub} numberOfLines={1}>
                    {job.delivery_location?.city || 'Delivered'}
                    {job.accepted_at ? ` · ${timeAgo(job.accepted_at)}` : ''}
                  </Text>
                </View>
                <View style={styles.jobRight}>
                  <Text style={styles.jobPay}>{naira(job.driver_payout)}</Text>
                  {job.commission != null ? <Text style={styles.jobFee}>−{naira(job.commission)} fee</Text> : null}
                </View>
              </TouchableOpacity>
            ))}
            <View style={styles.totalRow}>
              <Text style={styles.totalLabel}>{`${delivered.length} deliveries · ${naira(deliveredCommission)} commission`}</Text>
              <Text style={styles.totalValue}>{naira(deliveredPayout)}</Text>
            </View>
          </>
        )}
      </Card>

      <View style={styles.bottom} />
    </ScrollView>
  );
}

function Row({ label, value, last }) {
  return (
    <View style={[styles.row, last ? null : styles.rowBorder]}>
      <Text style={styles.rowLabel}>{label}</Text>
      <Text style={styles.rowValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },
  flex: { flex: 1 },
  mt: { marginTop: 12 },
  hero: { backgroundColor: colors.navy, alignItems: 'center', paddingVertical: 28, paddingHorizontal: 20 },
  heroLabel: { color: colors.faint, fontSize: 14 },
  heroValue: { color: '#34d399', fontSize: 38, fontWeight: '800', marginTop: 4 },
  heroSub: { color: colors.faint, fontSize: 12, marginTop: 2 },
  tier: { flexDirection: 'row', alignItems: 'center', borderWidth: 1, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 3, marginTop: 12, backgroundColor: '#fff' },
  tierText: { fontSize: 11, fontWeight: '700', marginLeft: 4 },
  banner: { marginHorizontal: 16, marginTop: 12 },
  statsRow: { flexDirection: 'row' },
  row: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 10 },
  rowBorder: { borderBottomWidth: 1, borderBottomColor: colors.bg },
  rowLabel: { fontSize: 14, color: colors.muted },
  rowValue: { fontSize: 14, fontWeight: '600', color: colors.text },
  walletRow: { flexDirection: 'row', alignItems: 'center' },
  walletValue: { fontSize: 24, fontWeight: '800', color: colors.text },
  walletSub: { fontSize: 12, color: colors.muted, marginTop: 2 },
  dva: { fontSize: 13, color: colors.text, marginTop: 12 },
  empty: { fontSize: 14, color: colors.muted, lineHeight: 20 },
  jobRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: colors.bg },
  jobCode: { fontSize: 14, fontWeight: '600', color: colors.text },
  jobSub: { fontSize: 12, color: colors.muted, marginTop: 2 },
  jobRight: { alignItems: 'flex-end', marginLeft: 8 },
  jobPay: { fontSize: 15, fontWeight: '700', color: colors.emerald },
  jobFee: { fontSize: 11, color: colors.faint },
  totalRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: 12 },
  totalLabel: { fontSize: 12, color: colors.muted, flex: 1 },
  totalValue: { fontSize: 16, fontWeight: '800', color: colors.emerald },
  bottom: { height: 32 },
});
