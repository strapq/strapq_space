// Driver-side price negotiation for a pending offer — mirrors frontend/src/components/driver/JobNegotiation.js.
// Driver can counter (capped by the carrier's policy), then accept / counter / decline the merchant's reply.
import React, { useState } from 'react';
import { ActivityIndicator, Alert, StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import api from '../services/api';
import { alertJobError, naira } from '../utils/format';
import { Button, colors } from './ui';
import { UpfrontSlider, UpfrontBadge } from './UpfrontSlider';

const MIN_PRICE = 500;

export default function JobNegotiation({ job, onChanged }) {
  const base = Number(job.delivery_fee || job.total_price || 0);
  const cap = job.max_price != null ? Number(job.max_price) : null;
  const neg = job.negotiation;
  const [open, setOpen] = useState(false);
  const [custom, setCustom] = useState('');
  const [busy, setBusy] = useState(null);
  const [upfront, setUpfront] = useState(neg?.upfront_percent ?? job.upfront_percent ?? 0);

  const clamp = (p) => Math.max(MIN_PRICE, cap != null ? Math.min(p, cap) : p);
  const anchor = neg?.latest_price || base;
  const chips = [10, 20, 30]
    .map((pct) => ({ pct, price: clamp(Math.round((anchor * (1 + pct / 100)) / 50) * 50) }))
    .filter((c, i, arr) => c.price > anchor && arr.findIndex((x) => x.price === c.price) === i);

  const run = async (key, fn, success) => {
    setBusy(key);
    try {
      await fn();
      if (success) Alert.alert('Negotiation', success);
      setOpen(false);
      setCustom('');
    } catch (e) {
      alertJobError(e, 'Negotiation', 'Something went wrong');
    } finally {
      setBusy(null);
      onChanged?.();
    }
  };

  const sendCounter = (price) => {
    const p = Number(price);
    if (!p || p < MIN_PRICE) return Alert.alert('Your price', `Minimum is ${naira(MIN_PRICE)}`);
    if (cap != null && p > cap) return Alert.alert('Your price', `Max you can ask is ${naira(cap)}`);
    return run('counter', () => api.negotiate(job.id, p, upfront),
      `Asked ${naira(p)}${upfront ? ` with ${upfront}% upfront` : ''} — waiting for the sender`);
  };
  const accept = () =>
    run('accept', () => api.acceptNegotiation(job.id, neg.id), `Deal! ${naira(neg.latest_price)} agreed — job is yours`);
  const decline = () => run('decline', () => api.declineNegotiation(job.id, neg.id), 'Negotiation closed');

  // Fixed-price jobs: one quiet line explaining why
  if (!job.can_negotiate && !neg) {
    return job.negotiation_note ? (
      <View style={styles.lockedRow}>
        <Ionicons name="lock-closed" size={12} color={colors.muted} />
        <Text style={styles.lockedText}>{job.negotiation_note}</Text>
      </View>
    ) : null;
  }

  const counterPicker = (
    <View style={styles.picker}>
      <View style={styles.chips}>
        {chips.map((c) => (
          <TouchableOpacity key={c.pct} style={styles.chip} onPress={() => sendCounter(c.price)} disabled={!!busy}>
            <Text style={styles.chipText}>+{c.pct}% · {naira(c.price)}</Text>
          </TouchableOpacity>
        ))}
      </View>
      <View style={styles.customRow}>
        <TextInput
          style={styles.input}
          keyboardType="number-pad"
          placeholder={cap != null ? `Your price (max ${naira(cap)})` : 'Your price'}
          placeholderTextColor={colors.faint}
          value={custom}
          onChangeText={(t) => setCustom(t.replace(/\D/g, ''))}
          maxLength={9}
        />
        <Button
          small
          variant="violet"
          title="Send"
          loading={busy === 'counter'}
          disabled={!custom || !!busy}
          onPress={() => sendCounter(custom)}
        />
      </View>
      <UpfrontSlider value={upfront} onChange={setUpfront} price={Number(custom) || anchor} style={styles.upfront} />
    </View>
  );

  // No negotiation yet: a single "Name your price" entry point
  if (!neg) {
    return (
      <View style={styles.wrap}>
        <TouchableOpacity style={styles.openRow} onPress={() => setOpen((o) => !o)}>
          <Ionicons name="chatbubbles-outline" size={16} color={colors.violet} />
          <Text style={styles.openText}>{open ? 'Keep offered price' : 'Name your price'}</Text>
          {cap != null ? <Text style={styles.capText}> · up to {naira(cap)}</Text> : null}
        </TouchableOpacity>
        {open ? counterPicker : null}
      </View>
    );
  }

  // Waiting for the merchant
  if (!neg.your_turn) {
    return (
      <View style={[styles.wrap, styles.waiting]}>
        <View style={styles.waitingLeft}>
          <Ionicons name="hourglass-outline" size={16} color={colors.violet} />
          <Text style={styles.waitingText}>
            You asked <Text style={styles.bold}>{naira(neg.latest_price)}</Text> · waiting for the sender
          </Text>
          <UpfrontBadge percent={neg.upfront_percent} amount={neg.upfront_amount} style={styles.upfrontBadge} />
        </View>
        <TouchableOpacity onPress={decline} disabled={!!busy}>
          {busy === 'decline' ? <ActivityIndicator size="small" color={colors.muted} /> : <Text style={styles.withdraw}>Withdraw</Text>}
        </TouchableOpacity>
      </View>
    );
  }

  // Merchant replied: accept / counter / decline
  return (
    <View style={[styles.wrap, styles.reply]}>
      <Text style={styles.replyText}>
        Merchant offers <Text style={styles.replyPrice}>{naira(neg.latest_price)}</Text>
        {neg.driver_price != null ? <Text style={styles.capText}> (you asked {naira(neg.driver_price)})</Text> : null}
      </Text>
      <UpfrontBadge percent={neg.upfront_percent} price={neg.latest_price} style={styles.upfrontBadge} />
      <View style={styles.replyButtons}>
        <Button small variant="success" icon="checkmark" title="Take it" loading={busy === 'accept'} disabled={!!busy} onPress={accept} />
        {neg.can_counter ? (
          <Button
            small
            variant="outline"
            title={`Counter · ${neg.rounds_left} left`}
            disabled={!!busy}
            onPress={() => setOpen((o) => !o)}
            style={styles.replyGap}
          />
        ) : null}
        <Button small variant="ghost" icon="close" title="Decline" loading={busy === 'decline'} disabled={!!busy} onPress={decline} style={styles.replyGap} />
      </View>
      {open ? counterPicker : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { marginBottom: 12 },
  upfront: { marginTop: 8, marginBottom: 0 },
  upfrontBadge: { marginTop: 4, marginBottom: 6 },
  lockedRow: { flexDirection: 'row', alignItems: 'center', marginBottom: 12 },
  lockedText: { fontSize: 12, color: colors.muted, marginLeft: 6, flex: 1 },
  openRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 4 },
  openText: { color: colors.violet, fontWeight: '600', fontSize: 14, marginLeft: 6 },
  capText: { color: colors.muted, fontSize: 12, fontWeight: '400' },
  picker: { marginTop: 8 },
  chips: { flexDirection: 'row', flexWrap: 'wrap' },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: colors.violetBorder,
    backgroundColor: '#fff',
    marginRight: 8,
    marginBottom: 8,
  },
  chipText: { color: colors.violet, fontWeight: '600', fontSize: 13 },
  customRow: { flexDirection: 'row', alignItems: 'center' },
  input: {
    flex: 1,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 8,
    fontSize: 15,
    color: colors.text,
    backgroundColor: '#fff',
    marginRight: 8,
  },
  waiting: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.violetSoft,
    borderColor: colors.violetBorder,
    borderWidth: 1,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  waitingLeft: { flexDirection: 'row', alignItems: 'center', flex: 1, marginRight: 8 },
  waitingText: { marginLeft: 8, fontSize: 14, color: colors.text, flex: 1 },
  bold: { fontWeight: '700' },
  withdraw: { color: colors.muted, fontSize: 13 },
  reply: {
    backgroundColor: colors.violetSoft,
    borderColor: colors.violetBorder,
    borderWidth: 1,
    borderRadius: 10,
    padding: 12,
  },
  replyText: { fontSize: 14, color: colors.text, marginBottom: 10 },
  replyPrice: { color: colors.violet, fontSize: 16, fontWeight: '700' },
  replyButtons: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center' },
  replyGap: { marginLeft: 8 },
});
