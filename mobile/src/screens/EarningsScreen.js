import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  ScrollView,
  RefreshControl,
  StyleSheet,
  ActivityIndicator,
} from 'react-native';
import api from '../services/api';

export default function EarningsScreen() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const fetchStats = useCallback(async () => {
    try {
      const data = await api.getProviderStats();
      setStats(data);
    } catch (error) {
      console.error('Error fetching stats:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    fetchStats();
  }, [fetchStats]);

  const onRefresh = useCallback(() => {
    setRefreshing(true);
    fetchStats();
  }, [fetchStats]);

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color="#059669" />
        <Text style={styles.loadingText}>Loading earnings...</Text>
      </View>
    );
  }

  return (
    <ScrollView
      style={styles.container}
      refreshControl={
        <RefreshControl
          refreshing={refreshing}
          onRefresh={onRefresh}
          tintColor="#059669"
          colors={['#059669']}
        />
      }
    >
      {/* Main Earnings Card */}
      <View style={styles.earningsCard}>
        <Text style={styles.earningsLabel}>Total Earnings</Text>
        <Text style={styles.earningsValue}>
          {'\u20A6'}{(stats?.total_earnings || 0).toLocaleString()}
        </Text>
        <View style={styles.tierBadge}>
          <Text style={styles.tierText}>
            {(stats?.trust_tier || 'bronze').toUpperCase()} TIER
          </Text>
        </View>
      </View>

      {/* Stats Grid */}
      <View style={styles.statsGrid}>
        <View style={styles.statCard}>
          <Text style={styles.statValue}>{stats?.total_assets || 0}</Text>
          <Text style={styles.statLabel}>Total Assets</Text>
        </View>
        <View style={styles.statCard}>
          <Text style={[styles.statValue, { color: '#059669' }]}>
            {stats?.active_assets || 0}
          </Text>
          <Text style={styles.statLabel}>Active Assets</Text>
        </View>
        <View style={styles.statCard}>
          <Text style={[styles.statValue, { color: '#3b82f6' }]}>
            {stats?.completed_jobs || 0}
          </Text>
          <Text style={styles.statLabel}>Jobs Done</Text>
        </View>
        <View style={styles.statCard}>
          <View style={styles.ratingContainer}>
            <Text style={[styles.statValue, { color: '#f59e0b' }]}>
              {(stats?.rating || 0).toFixed(1)}
            </Text>
            <Text style={styles.starIcon}> ★</Text>
          </View>
          <Text style={styles.statLabel}>Rating</Text>
        </View>
      </View>

      {/* Performance Summary */}
      <View style={styles.card}>
        <Text style={styles.cardTitle}>Performance Summary</Text>
        
        <View style={styles.performanceRow}>
          <Text style={styles.performanceLabel}>Completion Rate</Text>
          <Text style={styles.performanceValue}>
            {stats?.completed_jobs > 0 ? '100%' : '-'}
          </Text>
        </View>
        
        <View style={styles.performanceRow}>
          <Text style={styles.performanceLabel}>Average Earnings/Job</Text>
          <Text style={styles.performanceValue}>
            {stats?.completed_jobs > 0 
              ? `\u20A6${Math.round((stats?.total_earnings || 0) / stats.completed_jobs).toLocaleString()}`
              : '-'
            }
          </Text>
        </View>

        <View style={styles.performanceRow}>
          <Text style={styles.performanceLabel}>Trust Tier</Text>
          <View style={[
            styles.tierIndicator,
            stats?.trust_tier === 'gold' && styles.tierGold,
            stats?.trust_tier === 'silver' && styles.tierSilver,
          ]}>
            <Text style={styles.tierIndicatorText}>
              {(stats?.trust_tier || 'bronze').toUpperCase()}
            </Text>
          </View>
        </View>
      </View>

      {/* Tips Card */}
      <View style={styles.tipsCard}>
        <Text style={styles.tipsTitle}>Tips to Earn More</Text>
        <View style={styles.tipItem}>
          <Text style={styles.tipIcon}>📍</Text>
          <Text style={styles.tipText}>Keep your location tracking on for better job matching</Text>
        </View>
        <View style={styles.tipItem}>
          <Text style={styles.tipIcon}>⭐</Text>
          <Text style={styles.tipText}>Complete deliveries on time to improve your rating</Text>
        </View>
        <View style={styles.tipItem}>
          <Text style={styles.tipIcon}>🏆</Text>
          <Text style={styles.tipText}>Upgrade to Gold tier for 20% more job visibility</Text>
        </View>
      </View>

      <View style={styles.bottomPadding} />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#f1f5f9',
  },
  centered: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#f1f5f9',
  },
  loadingText: {
    marginTop: 12,
    color: '#64748b',
    fontSize: 16,
  },
  earningsCard: {
    backgroundColor: '#0f172a',
    margin: 16,
    padding: 24,
    borderRadius: 16,
    alignItems: 'center',
  },
  earningsLabel: {
    fontSize: 14,
    color: '#94a3b8',
    marginBottom: 8,
  },
  earningsValue: {
    fontSize: 40,
    fontWeight: 'bold',
    color: '#10b981',
    marginBottom: 12,
  },
  tierBadge: {
    backgroundColor: 'rgba(16, 185, 129, 0.2)',
    paddingHorizontal: 16,
    paddingVertical: 6,
    borderRadius: 20,
  },
  tierText: {
    color: '#10b981',
    fontWeight: '600',
    fontSize: 12,
  },
  statsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    paddingHorizontal: 12,
  },
  statCard: {
    width: '50%',
    padding: 4,
  },
  statCardInner: {
    backgroundColor: '#ffffff',
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
  },
  statValue: {
    fontSize: 28,
    fontWeight: 'bold',
    color: '#0f172a',
  },
  statLabel: {
    fontSize: 13,
    color: '#64748b',
    marginTop: 4,
  },
  ratingContainer: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  starIcon: {
    fontSize: 24,
    color: '#f59e0b',
  },
  card: {
    backgroundColor: '#ffffff',
    marginHorizontal: 16,
    marginTop: 8,
    padding: 16,
    borderRadius: 12,
  },
  cardTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: '#64748b',
    marginBottom: 16,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  performanceRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#f1f5f9',
  },
  performanceLabel: {
    fontSize: 15,
    color: '#475569',
  },
  performanceValue: {
    fontSize: 15,
    fontWeight: '600',
    color: '#0f172a',
  },
  tierIndicator: {
    backgroundColor: '#fef3c7',
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 12,
  },
  tierSilver: {
    backgroundColor: '#e2e8f0',
  },
  tierGold: {
    backgroundColor: '#fef3c7',
  },
  tierIndicatorText: {
    fontSize: 12,
    fontWeight: '600',
    color: '#0f172a',
  },
  tipsCard: {
    backgroundColor: '#ecfdf5',
    margin: 16,
    padding: 16,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#a7f3d0',
  },
  tipsTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#065f46',
    marginBottom: 12,
  },
  tipItem: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    marginBottom: 10,
  },
  tipIcon: {
    fontSize: 16,
    marginRight: 10,
  },
  tipText: {
    flex: 1,
    fontSize: 14,
    color: '#047857',
    lineHeight: 20,
  },
  bottomPadding: {
    height: 50,
  },
});
