// Job detail + driver handover (mirrors frontend/src/components/handover/DriverHandoverActions.js):
//   matched      -> declare pickup count -> vendor confirms (-> in_transit)
//   in_transit   -> enter the recipient's 6-digit code (-> delivered)
//   before pickup -> release the job back to the pool
// Legacy shortcuts (start / deliver without code) render only while require_delivery_code is off.
//
// Location is NOT posted from here: the app-level LocationProvider posts to /api/driver/location for every
// active job. This screen only reads the latest distance/ETA from that response.
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert, Image, KeyboardAvoidingView, Linking, Modal, Platform, RefreshControl, ScrollView, StyleSheet, Text, TextInput,
  TouchableOpacity, View,
} from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import api from '../services/api';
import OrderChat from '../components/OrderChat';
import UpfrontCard from '../components/UpfrontCard';
import { useDriver } from '../hooks/useDriver';
import { useLocationTracking } from '../hooks/useLocationTracking';
import { Banner, Button, Card, SectionTitle, colors } from '../components/ui';
import { errorText, isOpenJob, naira, statusColors, statusLabel, timeAgo } from '../utils/format';

const HANDOVER_POLL_MS = 15000;

// services/driver_location._phase: distance from the driver to the drop-off point
const PHASE_LABEL = {
  nearby: 'Nearby — under 1 km from drop-off',
  approaching: 'Approaching drop-off',
  en_route: 'En route',
  far: 'Long way to drop-off',
  very_far: 'Very far from drop-off',
};

function HandoverSteps({ status, handover }) {
  const h = handover || {};
  const delivered = status === 'delivered' || status === 'completed';
  const steps = [
    {
      key: 'pickup',
      icon: h.awaiting_vendor_confirmation ? 'hourglass-outline' : 'cube-outline',
      label: 'Pickup count',
      hint: h.pickup_verified
        ? `${h.pickup_item_count != null ? h.pickup_item_count : ''} item(s) released`
        : h.awaiting_vendor_confirmation
          ? `Vendor to confirm ${h.pickup_driver_item_count} item(s)`
          : 'Count items at pickup',
      state: h.pickup_verified ? 'done' : h.awaiting_vendor_confirmation ? 'waiting' : 'todo',
    },
    {
      key: 'code',
      icon: 'key-outline',
      label: h.require_code === false ? 'Drop-off' : 'Recipient code',
      hint: delivered ? 'Delivered' : h.require_code === false ? 'Confirm at drop-off' : '6-digit code at drop-off',
      state: delivered ? 'done' : h.pickup_verified || status === 'in_transit' ? 'active' : 'todo',
    },
  ];
  const tone = {
    done: { bg: colors.emerald, border: colors.emerald, fg: '#fff' },
    waiting: { bg: '#fef3c7', border: colors.amber, fg: colors.amberText },
    active: { bg: colors.navy, border: colors.navy, fg: '#fff' },
    todo: { bg: colors.bg, border: colors.border, fg: colors.faint },
  };
  return (
    <View style={styles.steps}>
      {steps.map((s) => {
        const t = tone[s.state];
        return (
          <View key={s.key} style={styles.stepItem}>
            <View style={[styles.stepDot, { backgroundColor: t.bg, borderColor: t.border }]}>
              <Ionicons name={s.state === 'done' ? 'checkmark' : s.icon} size={16} color={t.fg} />
            </View>
            <View style={styles.flex}>
              <Text style={styles.stepLabel}>{s.label}</Text>
              <Text style={styles.stepHint} numberOfLines={2}>{s.hint}</Text>
            </View>
          </View>
        );
      })}
    </View>
  );
}

function SheetModal({ visible, title, description, onClose, children }) {
  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={styles.backdrop}>
        <View style={styles.sheet}>
          <Text style={styles.sheetTitle}>{title}</Text>
          {description ? <Text style={styles.sheetSub}>{description}</Text> : null}
          {children}
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

function openMaps(loc) {
  if (!loc) return;
  const hasCoords = loc.lat != null && loc.lng != null;
  const label = encodeURIComponent(loc.address || loc.city || 'Location');
  const query = hasCoords ? `${loc.lat},${loc.lng}` : label;
  const url = Platform.select({
    ios: hasCoords ? `maps:0,0?q=${label}@${query}` : `maps:0,0?q=${label}`,
    default: hasCoords ? `geo:0,0?q=${query}(${label})` : `geo:0,0?q=${label}`,
  });
  Linking.openURL(url).catch(() =>
    Linking.openURL(`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`)
  );
}

export default function JobDetailScreen({ route, navigation }) {
  const { jobId: paramId, job: paramJob } = route.params || {};
  const jobId = paramId || paramJob?.id;
  const { jobs, requireCode, afterHandover } = useDriver();
  const location = useLocationTracking();

  // The shared jobs list is the source of truth; GET /orders/{id}/handover overlays fresher handover state.
  const listJob = useMemo(() => jobs.find((j) => j.id === jobId) || null, [jobs, jobId]);
  const baseJob = listJob || paramJob || { id: jobId };
  const [handoverState, setHandoverState] = useState(null);
  const [localStatus, setLocalStatus] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [dialog, setDialog] = useState(null); // 'pickup' | 'code' | 'release' | null
  const [itemCount, setItemCount] = useState('');
  const [code, setCode] = useState('');
  const [codeError, setCodeError] = useState(null);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(null);
  const [sendingLocation, setSendingLocation] = useState(false);
  const goneRef = useRef(false);

  const status = localStatus || handoverState?.status || baseJob.status;
  const h = { ...(baseJob.handover || {}), ...(handoverState || {}) };
  const job = { ...baseJob, status, handover: h };
  const open = isOpenJob(job);
  const beforePickup = open && !h.pickup_verified;
  const awaiting = beforePickup && h.awaiting_vendor_confirmation;
  const sc = statusColors[status] || statusColors.pending;
  const track = location.trackingFor(jobId);
  const items = job.items || [];

  // Server moved on (e.g. list caught up) -> drop the optimistic status
  useEffect(() => {
    if (localStatus && listJob?.status === localStatus) setLocalStatus(null);
  }, [listJob?.status, localStatus]);

  // A fresh /driver/jobs payload carries the same handover summary: let it win over an older overlay
  useEffect(() => {
    if (listJob) setHandoverState(null);
  }, [listJob]);

  // Last status this screen knew about, to notice server-side moves without re-creating callbacks
  const knownStatus = useRef(status);
  knownStatus.current = status;

  const refreshHandover = useCallback(async () => {
    if (!jobId) return null;
    try {
      const next = await api.getHandover(jobId);
      // Status changed under us (vendor confirmed, delivered elsewhere): refresh the shared lists once
      const changed = knownStatus.current !== next.status;
      setHandoverState(next);
      if (changed) afterHandover();
      return next;
    } catch (e) {
      const s = e?.response?.status;
      if ((s === 403 || s === 404) && !goneRef.current) {
        goneRef.current = true;
        afterHandover();
        Alert.alert('Job unavailable', 'This job is no longer assigned to you.');
        navigation.goBack();
      }
      return null;
    }
  }, [jobId, afterHandover, navigation]);

  // Fresh handover state each time the screen gains focus (only for open jobs)
  useFocusEffect(
    useCallback(() => {
      if (open) refreshHandover();
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [jobId])
  );

  // While the vendor is counting, poll so the driver sees the release promptly
  useEffect(() => {
    if (!awaiting) return undefined;
    const t = setInterval(refreshHandover, HANDOVER_POLL_MS);
    return () => clearInterval(t);
  }, [awaiting, refreshHandover]);

  const onRefresh = async () => {
    setRefreshing(true);
    await Promise.all([open ? refreshHandover() : null, afterHandover()]);
    setRefreshing(false);
  };

  const close = () => {
    setDialog(null);
    setCodeError(null);
  };

  const run = async (key, fn) => {
    setBusy(key);
    try {
      await fn();
    } finally {
      setBusy(null);
    }
  };

  const declarePickup = () =>
    run('pickup', async () => {
      const n = parseInt(itemCount, 10);
      if (!Number.isInteger(n) || n < 1) {
        Alert.alert('Pickup count', 'Enter how many items you are collecting.');
        return;
      }
      try {
        await api.declarePickup(jobId, n);
        close();
        await refreshHandover();
        afterHandover();
        Alert.alert('Count sent', `Ask the vendor to confirm ${n} item(s).`);
      } catch (e) {
        Alert.alert('Pickup count', errorText(e, 'Could not record pickup'));
      }
    });

  const submitCode = () =>
    run('code', async () => {
      setCodeError(null);
      try {
        await api.deliverWithCode(jobId, code);
        close();
        setCode('');
        setLocalStatus('delivered');
        afterHandover();
        Alert.alert('Delivered!', 'Code verified. Great job!');
      } catch (e) {
        const s = e?.response?.status;
        setCodeError(
          s === 423
            ? 'Too many wrong attempts — the code is locked. Ask the merchant to reissue a new code.'
            : s === 410
              ? 'This code has expired. Ask the merchant to reissue a new code.'
              : errorText(e, 'Code not accepted')
        );
        setCode('');
      }
    });

  const releaseJob = () =>
    run('release', async () => {
      try {
        await api.releaseJob(jobId, reason.trim());
        close();
        setReason('');
        goneRef.current = true;
        afterHandover();
        Alert.alert('Job released', 'It will be offered to another driver.');
        navigation.goBack();
      } catch (e) {
        Alert.alert('Release job', errorText(e, 'Could not release job'));
      }
    });

  // Legacy status updates (require_delivery_code off only)
  const legacyStatus = (next) =>
    Alert.alert(
      next === 'delivered' ? 'Mark as delivered?' : 'Start trip?',
      next === 'delivered'
        ? 'Only do this once the goods are with the recipient.'
        : 'This starts the trip without a vendor-confirmed pickup count.',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Confirm',
          onPress: () =>
            run(next, async () => {
              try {
                await api.updateOrderStatus(jobId, next);
                setLocalStatus(next);
                afterHandover();
                Alert.alert(next === 'delivered' ? 'Delivered!' : 'Trip started');
              } catch (e) {
                Alert.alert('Update status', errorText(e, 'Failed to update status'));
              }
            }),
        },
      ]
    );

  const sendLocationNow = async () => {
    setSendingLocation(true);
    try {
      await location.sendNow();
    } catch (e) {
      Alert.alert('Location', errorText(e, 'Could not send your location'));
    } finally {
      setSendingLocation(false);
    }
  };

  return (
    <ScrollView
      style={styles.container}
      keyboardShouldPersistTaps="handled"
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.emerald} colors={[colors.emerald]} />}
    >
      {/* Header */}
      <View style={styles.header}>
        <View style={styles.headerTop}>
          <Text style={styles.code}>{job.tracking_code || '—'}</Text>
          <View style={[styles.badge, { backgroundColor: sc.bg }]}>
            <Text style={[styles.badgeText, { color: sc.text }]}>{statusLabel(status)}</Text>
          </View>
        </View>
        {job.order_type ? <Text style={styles.orderType}>{String(job.order_type).toUpperCase()} ORDER</Text> : null}
        <Text style={styles.payLabel}>Your earnings</Text>
        <Text style={styles.pay}>{naira(job.driver_payout)}</Text>
        {job.commission != null && job.delivery_fee != null ? (
          <Text style={styles.paySub}>
            Delivery fee {naira(job.delivery_fee)} − {naira(job.commission)} strapQ commission
          </Text>
        ) : null}
        {job.payment_method ? (
          <Text style={styles.paySub}>
            {job.payment_method === 'transfer' ? 'Sender pays by bank transfer' : 'Sender pays cash'}
          </Text>
        ) : null}
      </View>

      {/* Upfront payment the sender agreed to (paid before pickup) */}
      {open && job.id ? <UpfrontCard orderId={job.id} /> : null}

      {/* Chat with the sender / recipient while the job is open */}
      {open && job.id ? <OrderChat orderId={job.id} /> : null}

      {/* Handover */}
      {open ? (
        <Card>
          <SectionTitle>Handover</SectionTitle>
          <HandoverSteps status={status} handover={{ ...h, require_code: requireCode }} />

          {awaiting ? (
            <Banner type="warning" style={styles.mt}>
              {`Waiting for the vendor to confirm ${h.pickup_driver_item_count} item(s). If the counts differ, recount together and resubmit.`}
            </Banner>
          ) : null}

          <View style={styles.actions}>
            {beforePickup ? (
              awaiting ? (
                <View style={styles.row}>
                  <Button
                    variant="outline"
                    icon="cube-outline"
                    title="Recount"
                    onPress={() => { setItemCount(String(h.pickup_driver_item_count || '')); setDialog('pickup'); }}
                    style={styles.flex}
                  />
                  <Button
                    variant="outline"
                    icon="refresh"
                    title="Check status"
                    onPress={refreshHandover}
                    style={[styles.flex, styles.gap]}
                  />
                </View>
              ) : (
                <Button
                  icon="cube-outline"
                  title="Confirm pickup count"
                  onPress={() => { setItemCount(''); setDialog('pickup'); }}
                  style={styles.blue}
                  testID="declare-pickup"
                />
              )
            ) : null}

            {!requireCode && status === 'matched' ? (
              <Button
                variant="outline"
                icon="play-outline"
                title="Start trip without count"
                loading={busy === 'in_transit'}
                onPress={() => legacyStatus('in_transit')}
                style={styles.mt8}
              />
            ) : null}

            {status === 'in_transit' ? (
              <Button
                variant="success"
                icon="key-outline"
                title="Enter delivery code"
                onPress={() => { setCode(''); setCodeError(null); setDialog('code'); }}
                style={styles.mt8}
                testID="enter-code"
              />
            ) : null}

            {!requireCode && status === 'in_transit' ? (
              <Button
                variant="outline"
                icon="checkmark-circle-outline"
                title="Mark delivered without code"
                loading={busy === 'delivered'}
                onPress={() => legacyStatus('delivered')}
                style={styles.mt8}
              />
            ) : null}

            {beforePickup ? (
              <Button
                variant="ghost"
                icon="arrow-undo-outline"
                title="Release job"
                onPress={() => { setReason(''); setDialog('release'); }}
                style={styles.mt8}
              />
            ) : null}
          </View>
        </Card>
      ) : null}

      {/* Live tracking (fed by the app-level LocationProvider) */}
      {open ? (
        <Card>
          <SectionTitle>Live location</SectionTitle>
          <View style={styles.trackRow}>
            <View style={[styles.liveDot, { backgroundColor: location.isTracking ? '#22c55e' : '#cbd5e1' }]} />
            <Text style={styles.trackText}>
              {location.isTracking
                ? `Sharing with the customer${location.lastPostedAt ? ` · sent ${timeAgo(new Date(location.lastPostedAt).toISOString())}` : ''}`
                : 'Not sharing — allow location access'}
            </Text>
          </View>
          {track ? (
            <View style={styles.trackStats}>
              {PHASE_LABEL[track.phase] ? <Text style={styles.trackPhase}>{PHASE_LABEL[track.phase]}</Text> : null}
              <View style={styles.row}>
                {track.distance_km != null ? (
                  <View style={styles.trackStat}>
                    <Text style={styles.trackValue}>{track.distance_km} km</Text>
                    <Text style={styles.trackLabel}>To drop-off</Text>
                  </View>
                ) : null}
                {track.eta_minutes != null ? (
                  <View style={styles.trackStat}>
                    <Text style={styles.trackValue}>{track.eta_minutes} min</Text>
                    <Text style={styles.trackLabel}>ETA</Text>
                  </View>
                ) : null}
              </View>
            </View>
          ) : null}
          {location.needsBackground && !location.backgroundActive ? (
            <Banner type="warning" style={styles.mt}>
              Background location is off. The customer loses your position when the app is closed.
            </Banner>
          ) : null}
          <View style={[styles.row, styles.mt]}>
            <Button
              small
              variant="outline"
              icon="locate-outline"
              title="Send location now"
              loading={sendingLocation}
              onPress={sendLocationNow}
              style={styles.flex}
            />
            {location.needsBackground && !location.backgroundActive ? (
              <Button
                small
                variant="outline"
                title="Allow background"
                onPress={() => location.requestBackground()}
                style={[styles.flex, styles.gap]}
              />
            ) : null}
          </View>
        </Card>
      ) : null}

      {/* Locations */}
      <Card>
        <SectionTitle>Route</SectionTitle>
        <LocationRow label="PICKUP" color={colors.blue} loc={job.pickup_location} />
        <View style={styles.routeLine} />
        <LocationRow label="DELIVERY" color={colors.emerald} loc={job.delivery_location} />
      </Card>

      {/* Items */}
      {items.length > 0 ? (
        <Card>
          <SectionTitle>{`Items (${items.length})`}</SectionTitle>
          {items.map((item, index) => (
            <View key={`${item.name || 'item'}-${index}`} style={styles.itemRow}>
              {item.image_url ? (
                <TouchableOpacity onPress={() => Linking.openURL(item.image_url).catch(() => {})}>
                  <Image source={{ uri: item.image_url }} style={styles.itemThumb} />
                </TouchableOpacity>
              ) : null}
              <Text style={styles.itemName}>
                {item.name || 'Item'}
                {item.requires_refrigeration ? ' (Cold)' : ''}
              </Text>
              <Text style={styles.itemQty}>
                {item.quantity != null ? item.quantity : ''} {item.unit || ''}
              </Text>
            </View>
          ))}
        </Card>
      ) : null}

      {job.notes ? (
        <Card>
          <SectionTitle>Notes</SectionTitle>
          <Text style={styles.notes}>{job.notes}</Text>
        </Card>
      ) : null}

      {/* Delivered: customer rating */}
      {status === 'delivered' ? (
        <Card>
          <SectionTitle>Delivered</SectionTitle>
          {job.driver_rating != null ? (
            <View style={styles.row}>
              {[1, 2, 3, 4, 5].map((star) => (
                <Ionicons key={star} name={star <= job.driver_rating ? 'star' : 'star-outline'} size={22} color="#facc15" />
              ))}
              <Text style={styles.ratingText}>Customer rating</Text>
            </View>
          ) : (
            <Text style={styles.notes}>Delivery complete. The customer has not rated this trip yet.</Text>
          )}
        </Card>
      ) : null}

      <View style={styles.bottom} />

      {/* Pickup count */}
      <SheetModal
        visible={dialog === 'pickup'}
        title="Pickup count"
        description="Count the packages you are collecting. The vendor confirms the same number before the goods are released."
        onClose={close}
      >
        <TextInput
          style={styles.countInput}
          keyboardType="number-pad"
          placeholder="0"
          placeholderTextColor={colors.faint}
          value={itemCount}
          onChangeText={(t) => setItemCount(t.replace(/\D/g, ''))}
          maxLength={4}
          autoFocus
          onSubmitEditing={declarePickup}
        />
        <View style={styles.row}>
          <Button variant="outline" title="Cancel" onPress={close} style={styles.flex} />
          <Button title="Send count" onPress={declarePickup} loading={busy === 'pickup'} disabled={!itemCount} style={[styles.flex, styles.gap]} />
        </View>
      </SheetModal>

      {/* Delivery code */}
      <SheetModal
        visible={dialog === 'code'}
        title="Recipient's delivery code"
        description="Ask the recipient for the 6-digit code from their email or tracking page. Only hand over the goods once it is accepted."
        onClose={close}
      >
        <TextInput
          style={styles.codeInput}
          keyboardType="number-pad"
          placeholder="••••••"
          placeholderTextColor={colors.faint}
          value={code}
          onChangeText={(t) => { setCode(t.replace(/\D/g, '')); setCodeError(null); }}
          maxLength={6}
          textContentType="oneTimeCode"
          autoComplete="one-time-code"
          autoFocus
        />
        {codeError ? <Banner type="error" style={styles.mb}>{codeError}</Banner> : null}
        <View style={styles.row}>
          <Button variant="outline" title="Cancel" onPress={close} style={styles.flex} />
          <Button
            variant="success"
            title="Verify & deliver"
            onPress={submitCode}
            loading={busy === 'code'}
            disabled={code.length !== 6}
            style={[styles.flex, styles.gap]}
          />
        </View>
      </SheetModal>

      {/* Release */}
      <SheetModal
        visible={dialog === 'release'}
        title="Release this job?"
        description="The order goes back to the pool and is offered to other drivers. You won't be offered it again."
        onClose={close}
      >
        <TextInput
          style={styles.reasonInput}
          placeholder="Reason (optional) — e.g. vehicle issue"
          placeholderTextColor={colors.faint}
          value={reason}
          onChangeText={setReason}
          maxLength={255}
          multiline
        />
        <View style={styles.row}>
          <Button variant="outline" title="Keep job" onPress={close} style={styles.flex} />
          <Button variant="danger" title="Release job" onPress={releaseJob} loading={busy === 'release'} style={[styles.flex, styles.gap]} />
        </View>
      </SheetModal>
    </ScrollView>
  );
}

function LocationRow({ label, color, loc }) {
  return (
    <TouchableOpacity style={styles.locRow} onPress={() => openMaps(loc)} disabled={!loc}>
      <View style={[styles.locDot, { backgroundColor: color }]} />
      <View style={styles.flex}>
        <Text style={styles.locLabel}>{label}</Text>
        <Text style={styles.locAddress}>{loc?.address || loc?.city || 'Not specified'}</Text>
        {loc?.city || loc?.state ? (
          <Text style={styles.locCity}>{[loc.city, loc.state].filter(Boolean).join(', ')}</Text>
        ) : null}
      </View>
      {loc ? <Ionicons name="navigate-outline" size={20} color={colors.blue} /> : null}
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },
  flex: { flex: 1 },
  row: { flexDirection: 'row', alignItems: 'center' },
  gap: { marginLeft: 8 },
  mt: { marginTop: 12 },
  mt8: { marginTop: 8 },
  mb: { marginBottom: 12 },
  header: { backgroundColor: colors.navy, padding: 20, margin: 16, marginBottom: 0, borderRadius: 16 },
  headerTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 },
  code: { fontSize: 20, fontWeight: '800', color: '#fff', flexShrink: 1 },
  badge: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999, marginLeft: 8 },
  badgeText: { fontSize: 11, fontWeight: '700' },
  orderType: { fontSize: 12, color: colors.faint, marginBottom: 10 },
  payLabel: { fontSize: 13, color: colors.faint },
  pay: { fontSize: 30, fontWeight: '800', color: '#34d399' },
  paySub: { fontSize: 12, color: colors.faint, marginTop: 2 },
  steps: { flexDirection: 'row' },
  stepItem: { flex: 1, flexDirection: 'row', alignItems: 'flex-start', marginRight: 8 },
  stepDot: { width: 32, height: 32, borderRadius: 16, borderWidth: 2, alignItems: 'center', justifyContent: 'center', marginRight: 8 },
  stepLabel: { fontSize: 13, fontWeight: '700', color: colors.text },
  stepHint: { fontSize: 11, color: colors.muted, marginTop: 1 },
  actions: { marginTop: 14 },
  blue: { backgroundColor: colors.blue, borderColor: colors.blue },
  trackRow: { flexDirection: 'row', alignItems: 'center' },
  liveDot: { width: 10, height: 10, borderRadius: 5, marginRight: 10 },
  trackText: { flex: 1, fontSize: 14, color: colors.text },
  trackStats: { backgroundColor: colors.bg, borderRadius: 10, padding: 12, marginTop: 12 },
  trackPhase: { fontSize: 13, fontWeight: '600', color: colors.violet, marginBottom: 6 },
  trackStat: { marginRight: 28 },
  trackValue: { fontSize: 20, fontWeight: '700', color: colors.text },
  trackLabel: { fontSize: 12, color: colors.muted },
  routeLine: { width: 2, height: 16, backgroundColor: colors.border, marginLeft: 5, marginVertical: 2 },
  locRow: { flexDirection: 'row', alignItems: 'flex-start' },
  locDot: { width: 12, height: 12, borderRadius: 6, marginTop: 4, marginRight: 12 },
  locLabel: { fontSize: 11, color: colors.muted, fontWeight: '600' },
  locAddress: { fontSize: 15, fontWeight: '500', color: colors.text, marginTop: 2 },
  locCity: { fontSize: 13, color: colors.muted, marginTop: 1 },
  itemRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: colors.bg },
  itemName: { flex: 1, fontSize: 15, color: colors.text },
  itemThumb: { width: 44, height: 44, borderRadius: 6, marginRight: 10, backgroundColor: colors.bg },
  itemQty: { fontSize: 15, color: colors.muted, fontWeight: '500', marginLeft: 8 },
  notes: { fontSize: 15, color: '#475569', lineHeight: 22 },
  ratingText: { marginLeft: 10, color: colors.muted, fontSize: 13 },
  bottom: { height: 40 },
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.5)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20, paddingBottom: 32 },
  sheetTitle: { fontSize: 18, fontWeight: '700', color: colors.text },
  sheetSub: { fontSize: 14, color: colors.muted, marginTop: 6, marginBottom: 16, lineHeight: 20 },
  countInput: {
    borderWidth: 1, borderColor: colors.border, borderRadius: 12, paddingVertical: 14, fontSize: 28,
    fontWeight: '700', textAlign: 'center', color: colors.text, marginBottom: 16,
  },
  codeInput: {
    borderWidth: 1, borderColor: colors.border, borderRadius: 12, paddingVertical: 14, fontSize: 30,
    fontWeight: '700', textAlign: 'center', letterSpacing: 10, color: colors.text, marginBottom: 16,
  },
  reasonInput: {
    borderWidth: 1, borderColor: colors.border, borderRadius: 10, padding: 12, minHeight: 72,
    fontSize: 15, color: colors.text, textAlignVertical: 'top', marginBottom: 16,
  },
});
