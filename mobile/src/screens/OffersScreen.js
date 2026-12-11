// Offers: live job offers (GET /driver/pending-jobs) with payout, distance, ETA, vehicle,
// accept / reject (with reason) and price negotiation. Polled every 15s by DriverDataProvider.
import React, { useCallback, useState } from 'react';
import {
  Alert, FlatList, Image, KeyboardAvoidingView, Modal, Platform, RefreshControl, StyleSheet, Text, TextInput, View,
} from 'react-native';
import { useFocusEffect, useNavigation } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import { useDriver } from '../hooks/useDriver';
import JobNegotiation from '../components/JobNegotiation';
import { UpfrontSlider, UpfrontBadge } from '../components/UpfrontSlider';
import { Banner, Button, Card, EmptyState, colors } from '../components/ui';
import { alertJobError, errorText, naira, timeAgo } from '../utils/format';

const REJECT_REASONS = ['Too far', 'Price too low', 'Vehicle not suitable', 'Busy right now'];

function OfferCard({ job, vehicleLabel, onAccept, onReject, accepting, onChanged }) {
  const items = job.items || [];
  const [upfront, setUpfront] = useState(0);
  const canAskUpfront = !job.negotiation && job.can_negotiate && !job.upfront_percent;
  return (
    <Card style={styles.card}>
      <View style={styles.cardHeader}>
        <View style={styles.awaiting}>
          <Ionicons name={job.is_instant === false ? 'calendar-outline' : 'time-outline'} size={12} color={colors.amberText} />
          <Text style={styles.awaitingText}>{job.is_instant === false ? `Later · ${job.preferred_date || ''}` : 'Awaiting response'}</Text>
        </View>
        <View style={styles.headerRight}>
          {job.carrier ? <Text style={styles.carrier}>{job.carrier}</Text> : null}
          <Text style={styles.code}>{job.tracking_code}</Text>
        </View>
      </View>

      {/* Route: instant = full addresses; Later = area + landmark until accepted */}
      <View style={styles.routeRow}>
        <View style={[styles.dot, { backgroundColor: colors.blue }]} />
        <View style={styles.flex}>
          <Text style={styles.routeCity}>{job.pickup_location?.city || 'Pickup'}</Text>
          {job.pickup_location?.address ? <Text style={styles.routeAddr} numberOfLines={2}>{job.pickup_location.address}</Text> : null}
          {job.pickup_location?.landmark ? <Text style={styles.routeAddr} numberOfLines={1}>Landmark: {job.pickup_location.landmark}</Text> : null}
        </View>
      </View>
      <View style={styles.routeLine} />
      <View style={styles.routeRow}>
        <View style={[styles.dot, { backgroundColor: colors.emerald }]} />
        <View style={styles.flex}>
          <Text style={styles.routeCity}>{job.delivery_location?.city || 'Storage'}</Text>
          {job.delivery_location?.address ? <Text style={styles.routeAddr} numberOfLines={2}>{job.delivery_location.address}</Text> : null}
          {job.delivery_location?.landmark ? <Text style={styles.routeAddr} numberOfLines={1}>Landmark: {job.delivery_location.landmark}</Text> : null}
        </View>
      </View>
      {job.is_instant === false ? <Text style={styles.hint}>Full addresses and contacts appear once you get the job.</Text> : null}

      {/* Items: quantity + unit (not weight) */}
      {items.length ? (
        <View style={styles.itemChips}>
          {items.map((it, i) => (
            <View key={i} style={styles.itemChip}>
              <Text style={styles.itemChipText}>
                <Text style={styles.itemQty}>{[it.quantity, it.unit].filter((x) => x != null && x !== '').join(' ')}</Text> {it.name}
                {it.requires_refrigeration ? ' · cold' : ''}
              </Text>
            </View>
          ))}
        </View>
      ) : null}

      {/* Facts */}
      <View style={styles.facts}>
        <Fact icon="cube-outline" text={`${items.length} item${items.length === 1 ? '' : 's'}`} />
        {job.distance_km != null ? <Fact icon="navigate-outline" text={`${job.distance_km} km to pickup`} /> : null}
        {job.eta_minutes != null ? <Fact icon="time-outline" text={`~${job.eta_minutes} min`} /> : null}
        {job.vehicle_type ? <Fact icon="car-outline" text={vehicleLabel || job.vehicle_type} /> : null}
        {job.offered_at ? <Fact icon="flash-outline" text={`Offered ${timeAgo(job.offered_at)}`} /> : null}
      </View>

      {/* Optional product photos from the merchant */}
      {items.some((it) => it && it.image_url) ? (
        <View style={styles.thumbs}>
          {items.filter((it) => it && it.image_url).slice(0, 4).map((it, i) => (
            <Image key={`${it.image_url}-${i}`} source={{ uri: it.image_url }} style={styles.thumb} />
          ))}
        </View>
      ) : null}

      {job.notes ? <Text style={styles.notes} numberOfLines={2}>{job.notes}</Text> : null}

      {/* Earnings: driver_payout = delivery fee minus strapQ's commission (from the API) */}
      <View style={styles.payRow}>
        <View>
          <Text style={styles.payLabel}>Your earnings</Text>
          {job.commission != null ? (
            <Text style={styles.paySub}>
              Fee {naira(job.delivery_fee)} − {naira(job.commission)} commission (charged when you accept)
            </Text>
          ) : null}
          {job.payment_method ? (
            <Text style={styles.paySub}>
              {job.payment_method === 'transfer' ? 'Sender pays by bank transfer' : 'Sender pays cash'}
            </Text>
          ) : null}
        </View>
        <Text style={styles.payValue}>{naira(job.driver_payout)}</Text>
      </View>

      <JobNegotiation job={job} onChanged={onChanged} />

      {/* Optional upfront payment: with > 0 the sender has to agree before the job is yours */}
      {job.upfront_percent ? (
        <UpfrontBadge percent={job.upfront_percent} price={job.delivery_fee} style={styles.mb} />
      ) : canAskUpfront ? (
        <UpfrontSlider value={upfront} onChange={setUpfront} price={job.delivery_fee} />
      ) : null}

      <View style={styles.actions}>
        <Button variant="danger" icon="close-circle-outline" title="Reject" onPress={() => onReject(job)} style={styles.flex} disabled={accepting} />
        <Button
          variant="success"
          icon="checkmark-circle-outline"
          title={canAskUpfront && upfront ? `Accept · ${upfront}% upfront` : 'Accept'}
          onPress={() => onAccept(job, canAskUpfront ? upfront : 0)}
          loading={accepting}
          style={[styles.flex, styles.gap]}
          testID="accept-job"
        />
      </View>
    </Card>
  );
}

function Fact({ icon, text }) {
  return (
    <View style={styles.fact}>
      <Ionicons name={icon} size={13} color={colors.muted} />
      <Text style={styles.factText}>{text}</Text>
    </View>
  );
}

export default function OffersScreen() {
  const navigation = useNavigation();
  const {
    pendingJobs, status, availability, vehicleLabels, refreshPending, refreshLive, acceptJob, rejectJob, loaded, errors,
    FOCUS_MAX_AGE_MS,
  } = useDriver();
  const [refreshing, setRefreshing] = useState(false);
  const [acceptingId, setAcceptingId] = useState(null);
  const [rejecting, setRejecting] = useState(null);
  const [reason, setReason] = useState('');
  const [rejectBusy, setRejectBusy] = useState(false);
  const [rejectError, setRejectError] = useState(null);

  useFocusEffect(
    useCallback(() => {
      refreshPending({ maxAge: FOCUS_MAX_AGE_MS });
    }, [refreshPending, FOCUS_MAX_AGE_MS])
  );

  const onRefresh = async () => {
    setRefreshing(true);
    await refreshPending();
    setRefreshing(false);
  };

  const accept = async (job, upfrontPercent = 0) => {
    setAcceptingId(job.id);
    try {
      const res = await acceptJob(job, upfrontPercent);
      if (res?.status === 'awaiting_sender') {
        Alert.alert('Sent to the sender', `You asked for ${upfrontPercent}% upfront. The job is yours once the sender agrees.`);
        return;
      }
      navigation.navigate('Jobs');
    } catch (e) {
      alertJobError(e);
    } finally {
      setAcceptingId(null);
    }
  };

  const confirmReject = async () => {
    if (!rejecting) return;
    setRejectBusy(true);
    setRejectError(null);
    try {
      await rejectJob(rejecting, reason.trim());
      setRejecting(null);
      setReason('');
    } catch (e) {
      setRejectError(errorText(e, 'Failed to reject job'));
    } finally {
      setRejectBusy(false);
    }
  };

  const online = status === 'online';

  return (
    <View style={styles.container}>
      {errors.pending ? <Banner type="error" style={styles.topBanner}>{errors.pending}</Banner> : null}
      <FlatList
        data={pendingJobs}
        keyExtractor={(item) => item.offer_id || item.id}
        renderItem={({ item }) => (
          <OfferCard
            job={item}
            vehicleLabel={vehicleLabels[item.vehicle_type]}
            onAccept={accept}
            onReject={(j) => { setRejecting(j); setReason(''); setRejectError(null); }}
            accepting={acceptingId === item.id}
            onChanged={refreshLive}
          />
        )}
        contentContainerStyle={styles.list}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.emerald} colors={[colors.emerald]} />}
        ListEmptyComponent={
          loaded.pending ? (
            <EmptyState
              icon="notifications-outline"
              title="No job offers"
              text={
                online
                  ? `You're available${availability?.city ? ` in ${availability.city}` : ''}. New offers appear here automatically.`
                  : 'Go available on the Home tab to start receiving job offers in your city.'
              }
            >
              {!online ? (
                <Button title="Go to Home" icon="home-outline" variant="outline" onPress={() => navigation.navigate('Home')} style={styles.mtLg} />
              ) : null}
            </EmptyState>
          ) : null
        }
      />

      {/* Reject with optional reason */}
      <Modal visible={!!rejecting} transparent animationType="fade" onRequestClose={() => setRejecting(null)}>
        <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={styles.backdrop}>
          <View style={styles.sheet}>
            <Text style={styles.sheetTitle}>Reject this job?</Text>
            <Text style={styles.sheetSub}>
              {rejecting?.tracking_code} will be offered to another driver. A reason helps us send you better jobs.
            </Text>
            <View style={styles.reasons}>
              {REJECT_REASONS.map((r) => (
                <Button
                  key={r}
                  small
                  variant={reason === r ? 'primary' : 'outline'}
                  title={r}
                  onPress={() => setReason(reason === r ? '' : r)}
                  style={styles.reasonChip}
                />
              ))}
            </View>
            <TextInput
              style={styles.reasonInput}
              placeholder="Reason (optional)"
              placeholderTextColor={colors.faint}
              value={reason}
              onChangeText={setReason}
              maxLength={255}
              multiline
            />
            {rejectError ? <Banner type="error" style={styles.mb}>{rejectError}</Banner> : null}
            <View style={styles.actions}>
              <Button variant="outline" title="Cancel" onPress={() => setRejecting(null)} style={styles.flex} disabled={rejectBusy} />
              <Button variant="danger" title="Reject job" onPress={confirmReject} loading={rejectBusy} style={[styles.flex, styles.gap]} />
            </View>
          </View>
        </KeyboardAvoidingView>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  thumbs: { flexDirection: 'row', flexWrap: 'wrap', marginTop: 8 },
  thumb: { width: 48, height: 48, borderRadius: 6, marginRight: 8, marginBottom: 4, backgroundColor: colors.bg },
  container: { flex: 1, backgroundColor: colors.bg },
  topBanner: { margin: 16, marginBottom: 0 },
  list: { paddingBottom: 32, flexGrow: 1 },
  card: { borderWidth: 1, borderColor: colors.amberBorder },
  cardHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 },
  awaiting: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#fef3c7', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999 },
  awaitingText: { fontSize: 11, fontWeight: '700', color: colors.amberText, marginLeft: 4 },
  headerRight: { flexDirection: 'row', alignItems: 'center', flexShrink: 1, marginLeft: 8 },
  carrier: { fontSize: 11, color: colors.violet, borderWidth: 1, borderColor: colors.violetBorder, borderRadius: 999, paddingHorizontal: 6, paddingVertical: 1, marginRight: 6 },
  code: { fontSize: 12, color: colors.muted },
  routeRow: { flexDirection: 'row', alignItems: 'flex-start' },
  routeLine: { width: 2, height: 14, backgroundColor: colors.border, marginLeft: 4, marginVertical: 2 },
  dot: { width: 10, height: 10, borderRadius: 5, marginTop: 5, marginRight: 10 },
  routeCity: { fontSize: 16, fontWeight: '600', color: colors.text },
  routeAddr: { fontSize: 13, color: colors.muted },
  hint: { fontSize: 11, color: colors.faint, marginTop: 6 },
  itemChips: { flexDirection: 'row', flexWrap: 'wrap', marginTop: 10 },
  itemChip: { backgroundColor: colors.bg, borderRadius: 6, paddingHorizontal: 8, paddingVertical: 4, marginRight: 6, marginBottom: 6 },
  itemChipText: { fontSize: 12, color: colors.text },
  itemQty: { fontWeight: '700' },
  facts: { flexDirection: 'row', flexWrap: 'wrap', marginTop: 12 },
  fact: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.bg, borderRadius: 999, paddingHorizontal: 8, paddingVertical: 4, marginRight: 6, marginBottom: 6 },
  factText: { fontSize: 12, color: colors.text, marginLeft: 4 },
  notes: { fontSize: 13, color: colors.muted, fontStyle: 'italic', marginTop: 4 },
  payRow: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    borderTopWidth: 1, borderBottomWidth: 1, borderColor: colors.bg, paddingVertical: 10, marginVertical: 12,
  },
  payLabel: { fontSize: 14, color: colors.muted },
  paySub: { fontSize: 11, color: colors.faint, marginTop: 2 },
  payValue: { fontSize: 22, fontWeight: '800', color: colors.emerald },
  actions: { flexDirection: 'row' },
  flex: { flex: 1 },
  gap: { marginLeft: 10 },
  mtLg: { marginTop: 20 },
  mb: { marginBottom: 12 },
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.5)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20, paddingBottom: 32 },
  sheetTitle: { fontSize: 18, fontWeight: '700', color: colors.text },
  sheetSub: { fontSize: 14, color: colors.muted, marginTop: 6, marginBottom: 14, lineHeight: 20 },
  reasons: { flexDirection: 'row', flexWrap: 'wrap', marginBottom: 6 },
  reasonChip: { marginRight: 8, marginBottom: 8 },
  reasonInput: {
    borderWidth: 1, borderColor: colors.border, borderRadius: 10, padding: 12, minHeight: 64,
    fontSize: 15, color: colors.text, textAlignVertical: 'top', marginBottom: 12,
  },
});
