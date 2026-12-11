// Upfront payment status on an accepted job (from GET /orders/{id}/live) + "I've received it".
import React, { useCallback, useEffect, useState } from 'react';
import { Alert, StyleSheet, Text } from 'react-native';
import api from '../services/api';
import { Button, Card, SectionTitle, colors } from './ui';
import { UpfrontBadge } from './UpfrontSlider';
import { errorText, naira } from '../utils/format';

export default function UpfrontCard({ orderId }) {
  const [pay, setPay] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const live = await api.getLiveOrder(orderId);
      setPay(live?.payment || null);
    } catch (e) {
      setPay(null);
    }
  }, [orderId]);
  useEffect(() => { load(); }, [load]);

  if (!pay?.upfront_required) return null;

  const confirm = async () => {
    setBusy(true);
    try {
      const res = await api.confirmUpfront(orderId);
      setPay((p) => ({ ...p, ...res, can_confirm_upfront: false }));
      Alert.alert('Upfront payment', 'Confirmed — the sender has been notified.');
    } catch (e) {
      Alert.alert('Upfront payment', errorText(e, 'Could not confirm'));
    } finally {
      setBusy(false);
    }
  };

  const rest = Number(pay.delivery_fee || 0) - Number(pay.upfront_amount || 0);
  return (
    <Card>
      <SectionTitle>Upfront payment</SectionTitle>
      <UpfrontBadge percent={pay.upfront_percent} amount={pay.upfront_amount} paid={pay.upfront_paid} />
      <Text style={styles.text}>
        {pay.upfront_paid
          ? `Received. Collect the remaining ${naira(rest)} on delivery.`
          : `The sender should pay you ${naira(pay.upfront_amount)} before pickup, and ${naira(rest)} on delivery.`}
      </Text>
      {pay.can_confirm_upfront ? (
        <Button variant="success" icon="checkmark-circle-outline" title="I've received the upfront payment" onPress={confirm} loading={busy} />
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  text: { fontSize: 13, color: colors.muted, marginTop: 8, marginBottom: 10, lineHeight: 19 },
});
