// Delivery Requests: "Later" deliveries senders posted for drivers to price (GET /driver/board).
// Mirrors web components/driver/DeliveryBoardTab.js:
//   - Recommended = you're in the pickup OR destination city, and your vehicle fits
//   - countdown until the request closes; only area + landmark (no street address / contacts)
//   - items as quantity + unit (never weight)
//   - up to 5 drivers can offer; you and the sender can each counter twice (JobNegotiation)
import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator, Alert, Image, RefreshControl, ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View,
} from 'react-native';
import { useFocusEffect, useNavigation } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import api from '../services/api';
import JobNegotiation from '../components/JobNegotiation';
import Countdown from '../components/Countdown';
import { UpfrontSlider } from '../components/UpfrontSlider';
import StatePicker from '../components/StatePicker';
import { Banner, Button, Card, EmptyState, colors } from '../components/ui';
import { alertJobError, errorText, naira } from '../utils/format';

const MIN_PRICE = 500;

function Items({ items }) {
  if (!items?.length) return null;
  return (
    <View style={styles.items}>
      {items.map((it, i) => (
        <View key={i} style={styles.item}>
          {it.image_url ? <Image source={{ uri: it.image_url }} style={styles.itemImg} /> : null}
          <Text style={styles.itemText}>
            <Text style={styles.bold}>{[it.quantity, it.unit].filter((x) => x != null && x !== '').join(' ')}</Text>
            {' '}{it.name}{it.requires_refrigeration ? ' · cold' : ''}
          </Text>
        </View>
      ))}
    </View>
  );
}

function RequestCard({ d, canOffer, onChanged }) {
  const [price, setPrice] = useState(String(Math.round(d.budget || 0)));
  const [busy, setBusy] = useState(false);
  const [upfront, setUpfront] = useState(0);

  const sendOffer = async () => {
    const p = Number(price);
    if (!p || p < MIN_PRICE) return Alert.alert('Your price', `Minimum offer is ${naira(MIN_PRICE)}`);
    setBusy(true);
    try {
      await api.boardOffer(d.id, p, upfront);
      onChanged?.();
    } catch (e) {
      alertJobError(e, 'Could not send your offer', 'Could not send your offer');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card style={d.recommended ? styles.cardRecommended : null}>
      <View style={styles.cardHead}>
        <View style={styles.badges}>
          {d.recommended ? (
            <View style={[styles.badge, styles.badgeGreen]}>
              <Ionicons name="sparkles" size={11} color={colors.emeraldText} />
              <Text style={[styles.badgeText, { color: colors.emeraldText }]}>For you</Text>
            </View>
          ) : null}
          {d.from_saved_customer ? (
            <View style={[styles.badge, styles.badgeAmber]}>
              <Ionicons name="star" size={11} color={colors.amberText} />
              <Text style={[styles.badgeText, { color: colors.amberText }]}>Your customer</Text>
            </View>
          ) : null}
          <Countdown to={d.closes_at} />
        </View>
        <Text style={styles.muted}>{d.offers_count}/{d.max_offers} offers</Text>
      </View>

      <View style={styles.routeRow}>
        <View style={[styles.dot, { backgroundColor: colors.blue }]} />
        <View style={styles.flex}>
          <Text style={styles.routeCity}>{d.pickup_area}</Text>
          {d.pickup_landmark ? <Text style={styles.routeSub}>Landmark: {d.pickup_landmark}</Text> : null}
        </View>
      </View>
      <View style={styles.routeLine} />
      <View style={styles.routeRow}>
        <View style={[styles.dot, { backgroundColor: colors.emerald }]} />
        <View style={styles.flex}>
          <Text style={styles.routeCity}>{d.delivery_area}</Text>
          {d.delivery_landmark ? <Text style={styles.routeSub}>Landmark: {d.delivery_landmark}</Text> : null}
        </View>
      </View>
      <Text style={styles.hint}>Full addresses and contacts appear once you get the job.</Text>

      <Items items={d.items} />

      <View style={styles.facts}>
        <View style={styles.fact}>
          <Ionicons name="calendar-outline" size={13} color={colors.emerald} />
          <Text style={styles.factText}>{d.preferred_date}{d.date_window_end ? ` – ${d.date_window_end}` : ''}</Text>
        </View>
        {d.vehicle_types?.length ? (
          <View style={styles.fact}>
            <Ionicons name="car-outline" size={13} color={colors.muted} />
            <Text style={styles.factText}>{d.vehicle_types.join(' / ')}</Text>
          </View>
        ) : null}
        {d.payment_method ? (
          <View style={styles.fact}>
            <Ionicons name="cash-outline" size={13} color={colors.muted} />
            <Text style={styles.factText}>{d.payment_method === 'cash' ? 'Paid in cash' : 'Paid by transfer'}</Text>
          </View>
        ) : null}
      </View>
      {d.notes ? <Text style={styles.notes}>“{d.notes}”</Text> : null}

      <View style={styles.payRow}>
        <Text style={styles.muted}>Sender's budget</Text>
        <Text style={styles.budget}>{naira(d.budget)}</Text>
      </View>

      {d.my_offer ? (
        d.negotiation ? (
          <View>
            {d.negotiation.expires_at ? (
              <Countdown to={d.negotiation.expires_at} label="Offer open for" expiredLabel="Offer expired" style={styles.mb} />
            ) : null}
            <JobNegotiation
              job={{ id: d.id, delivery_fee: d.budget, total_price: d.budget, can_negotiate: true, negotiation: d.negotiation }}
              onChanged={onChanged}
            />
          </View>
        ) : (
          <Text style={styles.sent}>Offer sent — waiting for the sender.</Text>
        )
      ) : !d.vehicle_match ? (
        <View style={styles.lockRow}>
          <Ionicons name="lock-closed" size={12} color={colors.amberText} />
          <Text style={styles.lockText}>The sender asked for a different vehicle.</Text>
        </View>
      ) : !canOffer ? (
        <View style={styles.lockRow}>
          <Ionicons name="lock-closed" size={12} color={colors.amberText} />
          <Text style={styles.lockText}>Finish verification and vehicle setup to send offers.</Text>
        </View>
      ) : (
        <View>
        <UpfrontSlider value={upfront} onChange={setUpfront} price={Number(price)} />
        <View style={styles.offerRow}>
          <View style={styles.priceBox}>
            <Text style={styles.naira}>₦</Text>
            <TextInput
              style={styles.priceInput}
              keyboardType="number-pad"
              value={price}
              onChangeText={(t) => setPrice(t.replace(/[^0-9]/g, ''))}
              maxLength={9}
            />
          </View>
          <Button small variant="success" icon="send" title="Send offer" onPress={sendOffer} loading={busy} style={styles.gap} />
        </View>
        </View>
      )}
    </Card>
  );
}

export default function RequestsScreen() {
  const navigation = useNavigation();
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [showFilters, setShowFilters] = useState(false);
  const [filters, setFilters] = useState({ pickup_city: '', pickup_state: '', delivery_state: '', vehicle_type: '' });
  const debounce = useRef(null);
  const firstRun = useRef(true);

  const load = useCallback(async () => {
    try {
      const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
      setData(await api.getBoard(params));
      setError(null);
    } catch (e) {
      setError(errorText(e, 'Could not load Delivery Requests'));
      setData((cur) => cur || { recommended: [], all: [] });
    }
  }, [filters]);
  const loadRef = useRef(load);
  loadRef.current = load;

  // refetch when the tab gains focus (also the first load); filter changes are debounced
  useEffect(() => {
    if (firstRun.current) { firstRun.current = false; return undefined; }
    clearTimeout(debounce.current);
    debounce.current = setTimeout(load, 350);
    return () => clearTimeout(debounce.current);
  }, [load]);
  useFocusEffect(useCallback(() => { loadRef.current(); }, []));

  const onRefresh = async () => {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  };

  const set = (k, v) => setFilters((f) => ({ ...f, [k]: v }));
  const recommended = data?.recommended || [];
  const others = (data?.all || []).filter((d) => !d.recommended);
  const activeFilters = Object.values(filters).filter(Boolean).length;

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.content}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.emerald} colors={[colors.emerald]} />}
      keyboardShouldPersistTaps="handled"
    >
      <View style={styles.intro}>
        <Text style={styles.introText}>
          <Text style={styles.bold}>Delivery Requests</Text> — deliveries senders scheduled for later. Send your price before the
          timer runs out: up to 5 drivers can offer, and you and the sender can each counter twice.
        </Text>
        <View style={styles.introActions}>
          <Button small variant="outline" icon="options-outline" title={activeFilters ? `Filters (${activeFilters})` : 'Filters'}
            onPress={() => setShowFilters((s) => !s)} />
          <Button small variant="outline" icon="git-compare-outline" title="Return trips"
            onPress={() => navigation.navigate('ReturnTrips')} style={styles.gap} />
        </View>
        {showFilters ? (
          <View style={styles.filters}>
            <View style={styles.filterRow}>
              <TextInput style={[styles.input, styles.flex]} placeholder="Pickup city" placeholderTextColor={colors.faint}
                value={filters.pickup_city} onChangeText={(t) => set('pickup_city', t)} />
              <TextInput style={[styles.input, styles.flex, styles.gap]} placeholder="Vehicle (e.g. van)" placeholderTextColor={colors.faint}
                autoCapitalize="none" value={filters.vehicle_type} onChangeText={(t) => set('vehicle_type', t.toLowerCase())} />
            </View>
            <View style={styles.filterRow}>
              <StatePicker allowAny value={filters.pickup_state} onChange={(v) => set('pickup_state', v)} placeholder="Any pickup state" style={styles.flex} />
              <StatePicker allowAny value={filters.delivery_state} onChange={(v) => set('delivery_state', v)} placeholder="Any drop-off state" style={[styles.flex, styles.gap]} />
            </View>
            {activeFilters ? (
              <TouchableOpacity onPress={() => setFilters({ pickup_city: '', pickup_state: '', delivery_state: '', vehicle_type: '' })}>
                <Text style={styles.clear}>Clear filters</Text>
              </TouchableOpacity>
            ) : null}
          </View>
        ) : null}
      </View>

      {error ? <Banner type="error" style={styles.banner}>{error}</Banner> : null}

      {!data ? (
        <ActivityIndicator color={colors.emerald} style={styles.loader} />
      ) : (
        <>
          {recommended.length ? (
            <Text style={[styles.section, { color: colors.emeraldText }]}>
              Recommended — you're in the pickup or destination city{data.driver_city ? ` (${data.driver_city})` : ''}
            </Text>
          ) : null}
          {recommended.map((d) => <RequestCard key={d.id} d={d} canOffer={data.can_offer} onChanged={load} />)}

          <Text style={styles.section}>{recommended.length ? 'Other delivery requests' : 'All delivery requests'}</Text>
          {!others.length && !recommended.length ? (
            <EmptyState icon="file-tray-outline" title="No delivery requests right now" text="Try other filters or check back later." />
          ) : others.map((d) => <RequestCard key={d.id} d={d} canOffer={data.can_offer} onChanged={load} />)}
        </>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },
  content: { paddingBottom: 32 },
  intro: { paddingHorizontal: 16, paddingTop: 12 },
  introText: { fontSize: 13, color: colors.muted, lineHeight: 19 },
  introActions: { flexDirection: 'row', marginTop: 10 },
  filters: { marginTop: 10 },
  filterRow: { flexDirection: 'row', marginBottom: 8 },
  input: {
    borderWidth: 1, borderColor: colors.border, borderRadius: 10, paddingHorizontal: 12, height: 44,
    fontSize: 14, color: colors.text, backgroundColor: '#fff',
  },
  clear: { color: colors.emerald, fontWeight: '600', fontSize: 13 },
  banner: { marginHorizontal: 16, marginTop: 12 },
  loader: { marginTop: 40 },
  section: { fontSize: 12, fontWeight: '700', color: colors.muted, textTransform: 'uppercase', letterSpacing: 0.4, marginHorizontal: 16, marginTop: 18 },
  cardRecommended: { borderWidth: 1, borderColor: '#a7f3d0' },
  cardHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 },
  badges: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', flex: 1, marginRight: 8, gap: 6 },
  badge: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999 },
  badgeGreen: { backgroundColor: colors.emeraldSoft },
  badgeAmber: { backgroundColor: '#fef3c7' },
  badgeText: { fontSize: 11, fontWeight: '700', marginLeft: 4 },
  muted: { fontSize: 12, color: colors.muted },
  routeRow: { flexDirection: 'row', alignItems: 'flex-start' },
  routeLine: { width: 2, height: 14, backgroundColor: colors.border, marginLeft: 4, marginVertical: 2 },
  dot: { width: 10, height: 10, borderRadius: 5, marginTop: 5, marginRight: 10 },
  routeCity: { fontSize: 15, fontWeight: '600', color: colors.text },
  routeSub: { fontSize: 12, color: colors.muted },
  hint: { fontSize: 11, color: colors.faint, marginTop: 6 },
  items: { flexDirection: 'row', flexWrap: 'wrap', marginTop: 10 },
  item: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.bg, borderRadius: 6, paddingHorizontal: 8, paddingVertical: 4, marginRight: 6, marginBottom: 6 },
  itemImg: { width: 24, height: 24, borderRadius: 4, marginRight: 6 },
  itemText: { fontSize: 12, color: colors.text },
  bold: { fontWeight: '700', color: colors.text },
  facts: { flexDirection: 'row', flexWrap: 'wrap', marginTop: 6 },
  fact: { flexDirection: 'row', alignItems: 'center', marginRight: 12, marginBottom: 4 },
  factText: { fontSize: 12, color: colors.text, marginLeft: 4, textTransform: 'capitalize' },
  notes: { fontSize: 12, color: colors.muted, fontStyle: 'italic', marginTop: 4 },
  payRow: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    borderTopWidth: 1, borderBottomWidth: 1, borderColor: colors.bg, paddingVertical: 10, marginVertical: 12,
  },
  budget: { fontSize: 18, fontWeight: '800', color: colors.emerald },
  sent: { fontSize: 13, color: colors.emeraldText },
  lockRow: { flexDirection: 'row', alignItems: 'center' },
  lockText: { fontSize: 12, color: colors.amberText, marginLeft: 6, flex: 1 },
  offerRow: { flexDirection: 'row', alignItems: 'center' },
  priceBox: {
    flex: 1, flexDirection: 'row', alignItems: 'center', borderWidth: 1, borderColor: colors.border,
    borderRadius: 10, paddingHorizontal: 10, height: 40, backgroundColor: '#fff',
  },
  naira: { fontSize: 14, color: colors.muted, marginRight: 4 },
  priceInput: { flex: 1, fontSize: 15, color: colors.text, paddingVertical: 0 },
  flex: { flex: 1 },
  gap: { marginLeft: 8 },
  mb: { marginBottom: 8 },
});
