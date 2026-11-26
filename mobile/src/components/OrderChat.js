// Order chat for the driver app — polls GET /api/orders/{id}/chat?since=… every 5 s while mounted.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import api from '../services/api';
import { Card, SectionTitle, colors } from './ui';
import { errorText } from '../utils/format';

const POLL_MS = 5000;
const QUICK = ["I'm at the pickup", "I'm on my way", "I've arrived — please come out"];

export default function OrderChat({ orderId }) {
  const [messages, setMessages] = useState([]);
  const [closed, setClosed] = useState(null);
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState(null);
  const last = useRef(null);

  const poll = useCallback(async () => {
    try {
      const res = await api.getChat(orderId, last.current);
      setClosed(res.closed_reason || null);
      const fresh = res.messages || [];
      if (fresh.length) {
        last.current = fresh[fresh.length - 1].created_at;
        setMessages((prev) => {
          const seen = new Set(prev.map((m) => m.id));
          return [...prev, ...fresh.filter((m) => !seen.has(m.id))];
        });
      }
      setError(null);
    } catch (e) {
      setError(errorText(e, 'Chat unavailable'));
    } finally {
      setLoaded(true);
    }
  }, [orderId]);

  useEffect(() => {
    last.current = null;
    setMessages([]);
    poll();
    const id = setInterval(poll, POLL_MS);
    return () => clearInterval(id);
  }, [poll]);

  const send = async (body) => {
    const msg = (body ?? text).trim();
    if (!msg || sending) return;
    setSending(true);
    try {
      const m = await api.sendChat(orderId, msg);
      setMessages((prev) => (prev.some((x) => x.id === m.id) ? prev : [...prev, m]));
      last.current = m.created_at;
      setText('');
    } catch (e) {
      setError(errorText(e, 'Message not sent'));
    } finally {
      setSending(false);
    }
  };

  return (
    <Card>
      <SectionTitle>Chat with sender & recipient</SectionTitle>
      {!loaded ? <ActivityIndicator color={colors.violet} /> : null}
      {loaded && messages.length === 0 ? <Text style={styles.empty}>No messages yet.</Text> : null}
      {messages.slice(-30).map((m) => (
        m.is_system ? (
          <Text key={m.id} style={styles.system}>{m.message}</Text>
        ) : (
          <View key={m.id} style={[styles.bubble, m.mine ? styles.mine : styles.theirs]}>
            {!m.mine ? <Text style={styles.who}>{m.sender_name || m.sender_role}</Text> : null}
            <Text style={m.mine ? styles.mineText : styles.text}>{m.message}</Text>
          </View>
        )
      ))}
      {error ? <Text style={styles.error}>{error}</Text> : null}
      {closed ? (
        <Text style={styles.empty}>{closed}</Text>
      ) : (
        <>
          <View style={styles.quickRow}>
            {QUICK.map((q) => (
              <TouchableOpacity key={q} style={styles.quick} onPress={() => send(q)} disabled={sending}>
                <Text style={styles.quickText}>{q}</Text>
              </TouchableOpacity>
            ))}
          </View>
          <View style={styles.inputRow}>
            <TextInput
              style={styles.input}
              value={text}
              onChangeText={setText}
              placeholder="Type a message…"
              placeholderTextColor={colors.faint}
              maxLength={2000}
            />
            <TouchableOpacity style={styles.send} onPress={() => send()} disabled={sending || !text.trim()}>
              {sending ? <ActivityIndicator color="#fff" /> : <Ionicons name="send" size={18} color="#fff" />}
            </TouchableOpacity>
          </View>
        </>
      )}
    </Card>
  );
}

const styles = StyleSheet.create({
  empty: { color: colors.muted || '#64748b', fontSize: 13, marginVertical: 6 },
  system: { textAlign: 'center', color: colors.muted || '#64748b', fontSize: 11, marginVertical: 4 },
  bubble: { maxWidth: '82%', borderRadius: 14, paddingHorizontal: 12, paddingVertical: 7, marginVertical: 3 },
  mine: { alignSelf: 'flex-end', backgroundColor: colors.violet || '#7c3aed' },
  theirs: { alignSelf: 'flex-start', backgroundColor: '#f1f5f9' },
  who: { fontSize: 10, color: '#64748b', textTransform: 'capitalize' },
  text: { color: '#0f172a', fontSize: 14 },
  mineText: { color: '#fff', fontSize: 14 },
  error: { color: '#dc2626', fontSize: 12, marginTop: 4 },
  quickRow: { flexDirection: 'row', flexWrap: 'wrap', marginTop: 8 },
  quick: { borderWidth: 1, borderColor: '#e2e8f0', borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4, marginRight: 6, marginBottom: 6 },
  quickText: { fontSize: 12, color: '#334155' },
  inputRow: { flexDirection: 'row', alignItems: 'center', marginTop: 4 },
  input: { flex: 1, borderWidth: 1, borderColor: '#e2e8f0', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8, color: '#0f172a' },
  send: { marginLeft: 8, backgroundColor: colors.violet || '#7c3aed', borderRadius: 10, padding: 10 },
});

