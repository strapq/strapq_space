// Return trips (any vehicle): post availability on a state corridor (e.g. Lagos → Kano),
// what you can carry, date/time and an optional price. Senders browse and book these on web.
// Mirrors web components/driver/ReturnTripsTab.js (same API).
import React, { useCallback, useState } from 'react';
import {
  ActivityIndicator, Alert, KeyboardAvoidingView, Platform, RefreshControl, ScrollView, StyleSheet, Text, TextInput,
  TouchableOpacity, View,
} from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { Ionicons } from '@expo/vector-icons';
import api from '../services/api';
import StatePicker from '../components/StatePicker';
import { UpfrontSlider, UpfrontBadge } from '../components/UpfrontSlider';
import { Banner, Button, Card, EmptyState, SectionTitle, colors } from '../components/ui';
import { errorText, naira } from '../utils/format';

const EMPTY = {
  origin_city: '', origin_state: '', destination_city: '', destination_state: '', cargo_types: ['non_perishable'],
  depart_date: '', depart_time: '', price: '', capacity_note: '', upfront_percent: 0,
};
const pad = (n) => String(n).padStart(2, '0');
const isoDay = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const QUICK_DAYS = [0, 1, 2, 3, 5, 7].map((n) => {
  const d = new Date();
  d.setDate(d.getDate() + n);
  return { value: isoDay(d), label: n === 0 ? 'Today' : n === 1 ? 'Tomorrow' : d.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric' }) };
});

export default function ReturnTripsScreen() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [posting, setPosting] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.getMyReturnTrips());
      setError(null);
    } catch (e) {
      setError(errorText(e, 'Could not load your return trips'));
      setData((cur) => cur || { eligible: false, trips: [], cargo_options: [] });
    }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const onRefresh = async () => { setRefreshing(true); await load(); setRefreshing(false); };
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  const toggleCargo = (v) =>
    set('cargo_types', form.cargo_types.includes(v) ? form.cargo_types.filter((c) => c !== v) : [...form.cargo_types, v]);

  const submit = async () => {
    if (!form.origin_state || !form.destination_state) return Alert.alert('Return trip', 'Choose the From and To states');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(form.depart_date)) return Alert.alert('Return trip', 'Pick a date or type it as YYYY-MM-DD');
    if (form.depart_date < isoDay(new Date())) return Alert.alert('Return trip', 'The date has passed');
    if (form.depart_time && !/^([01]\d|2[0-3]):[0-5]\d$/.test(form.depart_time)) return Alert.alert('Return trip', 'Time as HH:MM, e.g. 07:30');
    if (!form.cargo_types.length) return Alert.alert('Return trip', 'Pick at least one kind of goods you can carry');
    if (form.price && Number(form.price) < 500) return Alert.alert('Return trip', `Minimum price is ${naira(500)}`);
    setPosting(true);
    try {
      await api.postReturnTrip({
        ...form,
        origin_city: form.origin_city.trim() || null,
        destination_city: form.destination_city.trim() || null,
        price: form.price ? Number(form.price) : null,
        depart_time: form.depart_time || null,
        capacity_note: form.capacity_note.trim() || null,
      });
      Alert.alert('Posted', 'Return trip posted — senders on this corridor can book it.');
      setForm(EMPTY);
      load();
    } catch (e) {
      Alert.alert('Could not post the return trip', errorText(e, 'Please try again'));
    } finally {
      setPosting(false);
    }
  };

  const close = (trip) =>
    Alert.alert('Close this return trip?', 'Senders will no longer see it.', [
      { text: 'Keep', style: 'cancel' },
      {
        text: 'Close', style: 'destructive',
        onPress: async () => {
          try { await api.closeReturnTrip(trip.id); load(); } catch (e) { Alert.alert('Could not close it', errorText(e)); }
        },
      },
    ]);

  if (!data) return <ActivityIndicator color={colors.emerald} style={styles.loader} />;

  return (
    <KeyboardAvoidingView style={styles.container} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.emerald} colors={[colors.emerald]} />}
      >
        {error ? <Banner type="error" style={styles.banner}>{error}</Banner> : null}

        {!data.eligible ? (
          <EmptyState icon="car-outline" title="Add your vehicle first"
            text={data.reason || 'Finish your vehicle setup to post return trips.'} />
        ) : (
          <Card>
            <SectionTitle>Post a return trip</SectionTitle>
            <View style={styles.row}>
              <StatePicker value={form.origin_state} onChange={(v) => set('origin_state', v)} placeholder="From state *" style={styles.flex} />
              <TextInput style={[styles.input, styles.flex, styles.gap]} placeholder="From city (optional)" placeholderTextColor={colors.faint}
                value={form.origin_city} onChangeText={(t) => set('origin_city', t)} />
            </View>
            <View style={styles.row}>
              <StatePicker value={form.destination_state} onChange={(v) => set('destination_state', v)} placeholder="To state *" style={styles.flex} />
              <TextInput style={[styles.input, styles.flex, styles.gap]} placeholder="To city (optional)" placeholderTextColor={colors.faint}
                value={form.destination_city} onChangeText={(t) => set('destination_city', t)} />
            </View>

            <Text style={styles.label}>What can you carry? *</Text>
            <View style={styles.chips}>
              {(data.cargo_options || []).map((c) => {
                const on = form.cargo_types.includes(c.value);
                return (
                  <TouchableOpacity key={c.value} onPress={() => toggleCargo(c.value)} style={[styles.chip, on && styles.chipOn]}>
                    <Text style={[styles.chipText, on && styles.chipTextOn]}>{c.label}</Text>
                  </TouchableOpacity>
                );
              })}
            </View>

            <Text style={styles.label}>Departure date *</Text>
            <View style={styles.chips}>
              {QUICK_DAYS.map((d) => {
                const on = form.depart_date === d.value;
                return (
                  <TouchableOpacity key={d.value} onPress={() => set('depart_date', d.value)} style={[styles.chip, on && styles.chipOn]}>
                    <Text style={[styles.chipText, on && styles.chipTextOn]}>{d.label}</Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            <View style={styles.row}>
              <TextInput style={[styles.input, styles.flex]} placeholder="Other date YYYY-MM-DD" placeholderTextColor={colors.faint}
                value={form.depart_date} onChangeText={(t) => set('depart_date', t.trim())} maxLength={10} />
              <TextInput style={[styles.input, styles.flex, styles.gap]} placeholder="Time HH:MM (optional)" placeholderTextColor={colors.faint}
                value={form.depart_time} onChangeText={(t) => set('depart_time', t.trim())} maxLength={5} />
            </View>
            <View style={styles.row}>
              <TextInput style={[styles.input, styles.flex]} placeholder="Price ₦ (optional)" placeholderTextColor={colors.faint}
                keyboardType="number-pad" value={form.price} onChangeText={(t) => set('price', t.replace(/[^0-9]/g, ''))} maxLength={9} />
            </View>
            <TextInput style={[styles.input, styles.mb]} placeholder="Space available (e.g. half the van, 1 tonne)" placeholderTextColor={colors.faint}
              value={form.capacity_note} onChangeText={(t) => set('capacity_note', t)} maxLength={255} />
            <UpfrontSlider value={form.upfront_percent} onChange={(v) => set('upfront_percent', v)} price={Number(form.price) || 0} />
            <Button variant="success" title="Post return trip" icon="git-compare-outline" onPress={submit} loading={posting} />
          </Card>
        )}

        {(data.trips || []).length ? <Text style={styles.section}>Your return trips</Text> : null}
        {(data.trips || []).map((t) => (
          <Card key={t.id}>
            <View style={styles.tripHead}>
              <Text style={styles.tripRoute}>
                {t.origin_city || t.origin_state} <Ionicons name="arrow-forward" size={14} color={colors.emerald} /> {t.destination_city || t.destination_state}
              </Text>
              <View style={[styles.status, t.status === 'open' ? styles.statusOpen : null]}>
                <Text style={styles.statusText}>{t.status}</Text>
              </View>
            </View>
            <Text style={styles.tripSub}>
              {t.depart_date}{t.depart_time ? ` · ${t.depart_time}` : ''}{t.price ? ` · ${naira(t.price)}` : ''}
            </Text>
            {t.capacity_note ? <Text style={styles.tripSub}>{t.capacity_note}</Text> : null}
            <UpfrontBadge percent={t.upfront_percent} price={t.price} style={styles.badgeGap} />
            {t.status === 'open' ? (
              <Button small variant="danger" icon="close-circle-outline" title="Close" onPress={() => close(t)} style={styles.closeBtn} />
            ) : null}
          </Card>
        ))}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },
  content: { paddingBottom: 32 },
  loader: { marginTop: 40 },
  banner: { marginHorizontal: 16, marginTop: 12 },
  row: { flexDirection: 'row', marginBottom: 8 },
  input: {
    borderWidth: 1, borderColor: colors.border, borderRadius: 10, paddingHorizontal: 12, height: 44,
    fontSize: 14, color: colors.text, backgroundColor: '#fff',
  },
  label: { fontSize: 12, fontWeight: '600', color: colors.muted, marginTop: 6, marginBottom: 6 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', marginBottom: 6 },
  chip: { borderWidth: 1, borderColor: colors.border, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 6, marginRight: 6, marginBottom: 6, backgroundColor: '#fff' },
  chipOn: { backgroundColor: colors.navy, borderColor: colors.navy },
  chipText: { fontSize: 12, color: colors.text },
  chipTextOn: { color: '#fff', fontWeight: '600' },
  section: { fontSize: 12, fontWeight: '700', color: colors.muted, textTransform: 'uppercase', letterSpacing: 0.4, marginHorizontal: 16, marginTop: 18 },
  tripHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  tripRoute: { fontSize: 15, fontWeight: '700', color: colors.text, flex: 1 },
  status: { borderWidth: 1, borderColor: colors.border, borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2 },
  statusOpen: { borderColor: '#a7f3d0', backgroundColor: colors.emeraldSoft },
  statusText: { fontSize: 11, color: colors.text, textTransform: 'capitalize' },
  tripSub: { fontSize: 12, color: colors.muted, marginTop: 4 },
  closeBtn: { alignSelf: 'flex-start', marginTop: 10 },
  badgeGap: { marginTop: 6 },
  flex: { flex: 1 },
  gap: { marginLeft: 8 },
  mb: { marginBottom: 12 },
});
