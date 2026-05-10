import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  StyleSheet,
  Alert,
  ActivityIndicator,
  Linking,
  Platform,
} from 'react-native';
import { useBackgroundLocation } from '../hooks/useBackgroundLocation';
import api from '../services/api';

const statusColors = {
  pending: { bg: '#fef3c7', text: '#92400e' },
  matched: { bg: '#dbeafe', text: '#1e40af' },
  in_transit: { bg: '#d1fae5', text: '#065f46' },
  delivered: { bg: '#e0e7ff', text: '#3730a3' },
  cancelled: { bg: '#fee2e2', text: '#991b1b' },
};

export default function JobDetailScreen({ route, navigation }) {
  const { job: initialJob } = route.params;
  const [job, setJob] = useState(initialJob);
  const [updating, setUpdating] = useState(false);
  const [trackingInfo, setTrackingInfo] = useState(null);
  
  const {
    isTracking,
    currentLocation,
    error: locationError,
    permissionStatus,
    requestPermissions,
    startTracking,
    stopTracking,
    sendLocationNow,
  } = useBackgroundLocation();

  const statusStyle = statusColors[job.status] || statusColors.pending;

  // Fetch tracking info
  const fetchTrackingInfo = useCallback(async () => {
    try {
      const data = await api.getOrderTracking(job.id);
      setTrackingInfo(data);
    } catch (error) {
      console.log('No tracking info available');
    }
  }, [job.id]);

  useEffect(() => {
    fetchTrackingInfo();
  }, [fetchTrackingInfo]);

  // Update location when tracking
  useEffect(() => {
    if (isTracking && currentLocation && job.status === 'in_transit') {
      api.updateOrderLocation(job.id, {
        lat: currentLocation.lat,
        lng: currentLocation.lng,
        speed: currentLocation.speed,
        heading: currentLocation.heading,
      }).catch(console.error);
    }
  }, [isTracking, currentLocation, job.id, job.status]);

  const updateStatus = async (newStatus) => {
    Alert.alert(
      'Confirm Status Change',
      `Are you sure you want to mark this job as "${newStatus.replace('_', ' ')}"?`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Confirm',
          onPress: async () => {
            setUpdating(true);
            try {
              await api.updateOrderStatus(job.id, newStatus);
              setJob({ ...job, status: newStatus });
              
              if (newStatus === 'in_transit') {
                // Start location tracking
                const started = await startTracking(job.id);
                if (!started) {
                  Alert.alert(
                    'Location Permission',
                    'Enable location to track your delivery. Would you like to open settings?',
                    [
                      { text: 'No', style: 'cancel' },
                      { text: 'Open Settings', onPress: () => Linking.openSettings() }
                    ]
                  );
                }
              } else if (newStatus === 'delivered') {
                // Stop tracking
                await stopTracking();
              }
              
              Alert.alert('Success', 'Job status updated');
            } catch (error) {
              Alert.alert('Error', error.response?.data?.detail || 'Failed to update status');
            } finally {
              setUpdating(false);
            }
          },
        },
      ]
    );
  };

  const handleStartTracking = async () => {
    if (!permissionStatus?.foreground || permissionStatus.foreground !== 'granted') {
      const granted = await requestPermissions();
      if (!granted) {
        Alert.alert(
          'Permission Required',
          'Location permission is required to track deliveries.',
          [
            { text: 'Cancel', style: 'cancel' },
            { text: 'Open Settings', onPress: () => Linking.openSettings() }
          ]
        );
        return;
      }
    }
    
    const started = await startTracking(job.id);
    if (started) {
      Alert.alert('Tracking Started', 'Your location is now being tracked for this delivery.');
    }
  };

  const handleSendLocation = async () => {
    try {
      const result = await sendLocationNow(job.id);
      Alert.alert(
        'Location Sent',
        `Distance to destination: ${result.distance_km} km\nETA: ${result.eta_minutes ? `${result.eta_minutes} min` : 'Calculating...'}`
      );
    } catch (error) {
      Alert.alert('Error', 'Failed to send location');
    }
  };

  const openMaps = (location) => {
    const scheme = Platform.select({ ios: 'maps:0,0?q=', android: 'geo:0,0?q=' });
    const latLng = `${location.lat},${location.lng}`;
    const label = location.address || 'Location';
    const url = Platform.select({
      ios: `${scheme}${label}@${latLng}`,
      android: `${scheme}${latLng}(${label})`
    });
    
    Linking.openURL(url);
  };

  return (
    <ScrollView style={styles.container}>
      {/* Header Card */}
      <View style={styles.headerCard}>
        <View style={styles.headerTop}>
          <Text style={styles.trackingCode}>{job.tracking_code}</Text>
          <View style={[styles.statusBadge, { backgroundColor: statusStyle.bg }]}>
            <Text style={[styles.statusText, { color: statusStyle.text }]}>
              {job.status.replace('_', ' ').toUpperCase()}
            </Text>
          </View>
        </View>
        <Text style={styles.orderType}>{job.order_type?.toUpperCase()} ORDER</Text>
        <Text style={styles.price}>{'\u20A6'}{job.total_price?.toLocaleString() || '0'}</Text>
      </View>

      {/* Locations */}
      <View style={styles.card}>
        <Text style={styles.cardTitle}>Locations</Text>
        
        <TouchableOpacity 
          style={styles.locationItem}
          onPress={() => job.pickup_location && openMaps(job.pickup_location)}
        >
          <View style={styles.locationIcon}>
            <View style={styles.dotGreen} />
          </View>
          <View style={styles.locationContent}>
            <Text style={styles.locationLabel}>Pickup</Text>
            <Text style={styles.locationAddress}>
              {job.pickup_location?.address || 'Address not specified'}
            </Text>
            <Text style={styles.locationCity}>
              {job.pickup_location?.city}, {job.pickup_location?.state}
            </Text>
          </View>
          <Text style={styles.openMap}>Open</Text>
        </TouchableOpacity>

        {job.delivery_location && (
          <TouchableOpacity 
            style={styles.locationItem}
            onPress={() => openMaps(job.delivery_location)}
          >
            <View style={styles.locationIcon}>
              <View style={styles.dotRed} />
            </View>
            <View style={styles.locationContent}>
              <Text style={styles.locationLabel}>Delivery</Text>
              <Text style={styles.locationAddress}>
                {job.delivery_location?.address || 'Address not specified'}
              </Text>
              <Text style={styles.locationCity}>
                {job.delivery_location?.city}, {job.delivery_location?.state}
              </Text>
            </View>
            <Text style={styles.openMap}>Open</Text>
          </TouchableOpacity>
        )}
      </View>

      {/* Tracking Info */}
      {job.status === 'in_transit' && (
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Live Tracking</Text>
          
          <View style={styles.trackingStatus}>
            <View style={[styles.trackingIndicator, isTracking && styles.trackingActive]} />
            <Text style={styles.trackingText}>
              {isTracking ? 'Tracking Active' : 'Tracking Inactive'}
            </Text>
          </View>

          {currentLocation && (
            <View style={styles.locationInfo}>
              <Text style={styles.locationInfoText}>
                Current: {currentLocation.lat.toFixed(5)}, {currentLocation.lng.toFixed(5)}
              </Text>
              {currentLocation.speed && (
                <Text style={styles.locationInfoText}>
                  Speed: {currentLocation.speed.toFixed(1)} km/h
                </Text>
              )}
            </View>
          )}

          {trackingInfo && (
            <View style={styles.etaInfo}>
              {trackingInfo.distance_km && (
                <Text style={styles.etaText}>
                  Distance: {trackingInfo.distance_km} km
                </Text>
              )}
              {trackingInfo.eta_minutes && (
                <Text style={styles.etaText}>
                  ETA: {trackingInfo.eta_minutes} minutes
                </Text>
              )}
            </View>
          )}

          <View style={styles.trackingButtons}>
            {!isTracking ? (
              <TouchableOpacity 
                style={styles.trackButton}
                onPress={handleStartTracking}
              >
                <Text style={styles.trackButtonText}>Start Tracking</Text>
              </TouchableOpacity>
            ) : (
              <>
                <TouchableOpacity 
                  style={[styles.trackButton, styles.sendButton]}
                  onPress={handleSendLocation}
                >
                  <Text style={styles.trackButtonText}>Send Location Now</Text>
                </TouchableOpacity>
                <TouchableOpacity 
                  style={[styles.trackButton, styles.stopButton]}
                  onPress={stopTracking}
                >
                  <Text style={styles.trackButtonText}>Stop Tracking</Text>
                </TouchableOpacity>
              </>
            )}
          </View>

          {locationError && (
            <Text style={styles.errorText}>{locationError}</Text>
          )}
        </View>
      )}

      {/* Items */}
      {job.items && job.items.length > 0 && (
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Items</Text>
          {job.items.map((item, index) => (
            <View key={index} style={styles.itemRow}>
              <Text style={styles.itemName}>{item.name}</Text>
              <Text style={styles.itemQuantity}>
                {item.quantity} {item.unit}
              </Text>
            </View>
          ))}
        </View>
      )}

      {/* Notes */}
      {job.notes && (
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Notes</Text>
          <Text style={styles.notesText}>{job.notes}</Text>
        </View>
      )}

      {/* Action Buttons */}
      <View style={styles.actionsCard}>
        {job.status === 'matched' && (
          <TouchableOpacity
            style={[styles.actionButton, styles.primaryButton]}
            onPress={() => updateStatus('in_transit')}
            disabled={updating}
          >
            {updating ? (
              <ActivityIndicator color="#fff" />
            ) : (
              <Text style={styles.primaryButtonText}>Start Delivery</Text>
            )}
          </TouchableOpacity>
        )}

        {job.status === 'in_transit' && (
          <TouchableOpacity
            style={[styles.actionButton, styles.successButton]}
            onPress={() => updateStatus('delivered')}
            disabled={updating}
          >
            {updating ? (
              <ActivityIndicator color="#fff" />
            ) : (
              <Text style={styles.primaryButtonText}>Mark as Delivered</Text>
            )}
          </TouchableOpacity>
        )}

        {(job.status === 'pending' || job.status === 'matched') && (
          <TouchableOpacity
            style={[styles.actionButton, styles.dangerButton]}
            onPress={() => updateStatus('cancelled')}
            disabled={updating}
          >
            <Text style={styles.dangerButtonText}>Cancel Job</Text>
          </TouchableOpacity>
        )}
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
  headerCard: {
    backgroundColor: '#0f172a',
    padding: 20,
    margin: 16,
    marginBottom: 8,
    borderRadius: 16,
  },
  headerTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  trackingCode: {
    fontSize: 20,
    fontWeight: 'bold',
    color: '#ffffff',
  },
  statusBadge: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 12,
  },
  statusText: {
    fontSize: 12,
    fontWeight: '600',
  },
  orderType: {
    fontSize: 12,
    color: '#94a3b8',
    marginBottom: 4,
  },
  price: {
    fontSize: 28,
    fontWeight: 'bold',
    color: '#10b981',
  },
  card: {
    backgroundColor: '#ffffff',
    padding: 16,
    marginHorizontal: 16,
    marginTop: 8,
    borderRadius: 12,
  },
  cardTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: '#64748b',
    marginBottom: 12,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  locationItem: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#f1f5f9',
  },
  locationIcon: {
    width: 32,
    alignItems: 'center',
    paddingTop: 4,
  },
  dotGreen: {
    width: 12,
    height: 12,
    borderRadius: 6,
    backgroundColor: '#22c55e',
  },
  dotRed: {
    width: 12,
    height: 12,
    borderRadius: 6,
    backgroundColor: '#ef4444',
  },
  locationContent: {
    flex: 1,
  },
  locationLabel: {
    fontSize: 12,
    color: '#64748b',
    marginBottom: 4,
  },
  locationAddress: {
    fontSize: 16,
    fontWeight: '500',
    color: '#0f172a',
    marginBottom: 2,
  },
  locationCity: {
    fontSize: 14,
    color: '#64748b',
  },
  openMap: {
    color: '#3b82f6',
    fontWeight: '600',
    fontSize: 14,
  },
  trackingStatus: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  trackingIndicator: {
    width: 12,
    height: 12,
    borderRadius: 6,
    backgroundColor: '#e2e8f0',
    marginRight: 8,
  },
  trackingActive: {
    backgroundColor: '#22c55e',
  },
  trackingText: {
    fontSize: 14,
    color: '#475569',
    fontWeight: '500',
  },
  locationInfo: {
    backgroundColor: '#f8fafc',
    padding: 12,
    borderRadius: 8,
    marginBottom: 12,
  },
  locationInfoText: {
    fontSize: 13,
    color: '#64748b',
    marginBottom: 4,
  },
  etaInfo: {
    marginBottom: 12,
  },
  etaText: {
    fontSize: 14,
    color: '#0f172a',
    marginBottom: 4,
  },
  trackingButtons: {
    gap: 8,
  },
  trackButton: {
    backgroundColor: '#0f172a',
    paddingVertical: 12,
    paddingHorizontal: 16,
    borderRadius: 8,
    alignItems: 'center',
    marginBottom: 8,
  },
  sendButton: {
    backgroundColor: '#3b82f6',
  },
  stopButton: {
    backgroundColor: '#64748b',
  },
  trackButtonText: {
    color: '#ffffff',
    fontWeight: '600',
    fontSize: 14,
  },
  errorText: {
    color: '#ef4444',
    fontSize: 13,
    marginTop: 8,
  },
  itemRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#f1f5f9',
  },
  itemName: {
    fontSize: 15,
    color: '#0f172a',
    flex: 1,
  },
  itemQuantity: {
    fontSize: 15,
    color: '#64748b',
    fontWeight: '500',
  },
  notesText: {
    fontSize: 15,
    color: '#475569',
    lineHeight: 22,
  },
  actionsCard: {
    padding: 16,
    marginHorizontal: 16,
    marginTop: 8,
  },
  actionButton: {
    paddingVertical: 16,
    borderRadius: 12,
    alignItems: 'center',
    marginBottom: 12,
  },
  primaryButton: {
    backgroundColor: '#0f172a',
  },
  successButton: {
    backgroundColor: '#059669',
  },
  dangerButton: {
    backgroundColor: '#fff',
    borderWidth: 1,
    borderColor: '#ef4444',
  },
  primaryButtonText: {
    color: '#ffffff',
    fontSize: 16,
    fontWeight: '600',
  },
  dangerButtonText: {
    color: '#ef4444',
    fontSize: 16,
    fontWeight: '600',
  },
  bottomPadding: {
    height: 50,
  },
});
