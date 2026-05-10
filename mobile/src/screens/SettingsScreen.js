import React, { useState } from 'react';
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  StyleSheet,
  Switch,
  Alert,
  Linking,
} from 'react-native';
import { useAuth } from '../hooks/useAuth';
import { useBackgroundLocation } from '../hooks/useBackgroundLocation';

export default function SettingsScreen() {
  const { user, logout } = useAuth();
  const { permissionStatus, requestPermissions } = useBackgroundLocation();
  const [locationEnabled, setLocationEnabled] = useState(
    permissionStatus?.foreground === 'granted'
  );

  const handleLogout = () => {
    Alert.alert(
      'Sign Out',
      'Are you sure you want to sign out?',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Sign Out',
          style: 'destructive',
          onPress: logout,
        },
      ]
    );
  };

  const handleLocationToggle = async (value) => {
    if (value) {
      const granted = await requestPermissions();
      setLocationEnabled(granted);
      if (!granted) {
        Alert.alert(
          'Permission Required',
          'Please enable location access in your device settings.',
          [
            { text: 'Cancel', style: 'cancel' },
            { text: 'Open Settings', onPress: () => Linking.openSettings() }
          ]
        );
      }
    } else {
      Alert.alert(
        'Location Tracking',
        'Disabling location will affect your ability to accept and complete deliveries.',
        [
          { text: 'Keep Enabled', style: 'cancel' },
          { 
            text: 'Disable', 
            style: 'destructive',
            onPress: () => {
              setLocationEnabled(false);
              Linking.openSettings();
            }
          }
        ]
      );
    }
  };

  return (
    <ScrollView style={styles.container}>
      {/* Profile Section */}
      <View style={styles.profileCard}>
        <View style={styles.avatar}>
          <Text style={styles.avatarText}>
            {user?.full_name?.charAt(0)?.toUpperCase() || 'U'}
          </Text>
        </View>
        <Text style={styles.userName}>{user?.full_name || 'Driver'}</Text>
        <Text style={styles.userEmail}>{user?.email}</Text>
        <View style={styles.roleBadge}>
          <Text style={styles.roleText}>
            {user?.active_role?.toUpperCase() || 'PROVIDER'}
          </Text>
        </View>
      </View>

      {/* Settings Sections */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Delivery Settings</Text>
        
        <View style={styles.settingRow}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>Location Tracking</Text>
            <Text style={styles.settingDescription}>
              Required for accepting deliveries
            </Text>
          </View>
          <Switch
            value={locationEnabled}
            onValueChange={handleLocationToggle}
            trackColor={{ false: '#e2e8f0', true: '#a7f3d0' }}
            thumbColor={locationEnabled ? '#059669' : '#94a3b8'}
          />
        </View>

        <View style={styles.settingRow}>
          <View style={styles.settingInfo}>
            <Text style={styles.settingLabel}>Background Location</Text>
            <Text style={styles.settingDescription}>
              {permissionStatus?.background === 'granted' 
                ? 'Enabled - tracking works when app is closed'
                : 'Disabled - tracking only works when app is open'
              }
            </Text>
          </View>
          <View style={[
            styles.statusIndicator,
            permissionStatus?.background === 'granted' && styles.statusEnabled
          ]}>
            <Text style={[
              styles.statusText,
              permissionStatus?.background === 'granted' && styles.statusTextEnabled
            ]}>
              {permissionStatus?.background === 'granted' ? 'ON' : 'OFF'}
            </Text>
          </View>
        </View>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Account</Text>
        
        <TouchableOpacity style={styles.menuItem}>
          <Text style={styles.menuItemText}>Trust Tier</Text>
          <View style={styles.tierBadgeSmall}>
            <Text style={styles.tierBadgeText}>
              {(user?.trust_tier || 'bronze').toUpperCase()}
            </Text>
          </View>
        </TouchableOpacity>

        <TouchableOpacity style={styles.menuItem}>
          <Text style={styles.menuItemText}>KYC Status</Text>
          <Text style={[
            styles.menuItemValue,
            user?.kyc_verified && styles.verifiedText
          ]}>
            {user?.kyc_verified ? 'Verified' : 'Not Verified'}
          </Text>
        </TouchableOpacity>

        <TouchableOpacity 
          style={styles.menuItem}
          onPress={() => Alert.alert('Coming Soon', 'Phone number update will be available soon.')}
        >
          <Text style={styles.menuItemText}>Phone Number</Text>
          <Text style={styles.menuItemValue}>{user?.phone || '-'}</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Support</Text>
        
        <TouchableOpacity 
          style={styles.menuItem}
          onPress={() => Alert.alert('Help', 'Contact support@strapq.com for assistance.')}
        >
          <Text style={styles.menuItemText}>Help Center</Text>
          <Text style={styles.menuItemArrow}>→</Text>
        </TouchableOpacity>

        <TouchableOpacity 
          style={styles.menuItem}
          onPress={() => Linking.openURL('mailto:support@strapq.com')}
        >
          <Text style={styles.menuItemText}>Contact Support</Text>
          <Text style={styles.menuItemArrow}>→</Text>
        </TouchableOpacity>

        <TouchableOpacity style={styles.menuItem}>
          <Text style={styles.menuItemText}>App Version</Text>
          <Text style={styles.menuItemValue}>1.0.0</Text>
        </TouchableOpacity>
      </View>

      {/* Logout Button */}
      <TouchableOpacity style={styles.logoutButton} onPress={handleLogout}>
        <Text style={styles.logoutText}>Sign Out</Text>
      </TouchableOpacity>

      <View style={styles.footer}>
        <Text style={styles.footerText}>strapQ Driver v1.0.0</Text>
        <Text style={styles.footerText}>© 2026 strapQ Logistics</Text>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#f1f5f9',
  },
  profileCard: {
    backgroundColor: '#0f172a',
    padding: 24,
    alignItems: 'center',
    marginBottom: 8,
  },
  avatar: {
    width: 80,
    height: 80,
    borderRadius: 40,
    backgroundColor: '#059669',
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 12,
  },
  avatarText: {
    fontSize: 32,
    fontWeight: 'bold',
    color: '#ffffff',
  },
  userName: {
    fontSize: 20,
    fontWeight: '600',
    color: '#ffffff',
    marginBottom: 4,
  },
  userEmail: {
    fontSize: 14,
    color: '#94a3b8',
    marginBottom: 12,
  },
  roleBadge: {
    backgroundColor: 'rgba(16, 185, 129, 0.2)',
    paddingHorizontal: 16,
    paddingVertical: 6,
    borderRadius: 20,
  },
  roleText: {
    color: '#10b981',
    fontWeight: '600',
    fontSize: 12,
  },
  section: {
    backgroundColor: '#ffffff',
    marginTop: 8,
    paddingVertical: 8,
  },
  sectionTitle: {
    fontSize: 12,
    fontWeight: '600',
    color: '#64748b',
    textTransform: 'uppercase',
    letterSpacing: 0.5,
    paddingHorizontal: 16,
    paddingVertical: 12,
  },
  settingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: '#f1f5f9',
  },
  settingInfo: {
    flex: 1,
    marginRight: 16,
  },
  settingLabel: {
    fontSize: 16,
    color: '#0f172a',
    marginBottom: 2,
  },
  settingDescription: {
    fontSize: 13,
    color: '#64748b',
  },
  statusIndicator: {
    backgroundColor: '#fee2e2',
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 12,
  },
  statusEnabled: {
    backgroundColor: '#d1fae5',
  },
  statusText: {
    fontSize: 12,
    fontWeight: '600',
    color: '#991b1b',
  },
  statusTextEnabled: {
    color: '#065f46',
  },
  menuItem: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: '#f1f5f9',
  },
  menuItemText: {
    fontSize: 16,
    color: '#0f172a',
  },
  menuItemValue: {
    fontSize: 14,
    color: '#64748b',
  },
  menuItemArrow: {
    fontSize: 18,
    color: '#94a3b8',
  },
  verifiedText: {
    color: '#059669',
    fontWeight: '500',
  },
  tierBadgeSmall: {
    backgroundColor: '#fef3c7',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 8,
  },
  tierBadgeText: {
    fontSize: 11,
    fontWeight: '600',
    color: '#92400e',
  },
  logoutButton: {
    backgroundColor: '#ffffff',
    marginTop: 16,
    marginHorizontal: 16,
    paddingVertical: 16,
    borderRadius: 12,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#ef4444',
  },
  logoutText: {
    color: '#ef4444',
    fontSize: 16,
    fontWeight: '600',
  },
  footer: {
    alignItems: 'center',
    paddingVertical: 24,
    paddingBottom: 50,
  },
  footerText: {
    fontSize: 12,
    color: '#94a3b8',
    marginBottom: 4,
  },
});
