// strapQ Driver — app entry.
//
// Provider order matters:
//   AuthProvider        token + user (driver-role check, global logout on 401)
//   DriverDataProvider  config / availability / offers / jobs — one source of truth, no duplicate calls
//   LocationProvider    app-level GPS -> POST /api/driver/location (foreground + background task)
//
// The background location task must be defined at module load, before anything renders.
import './src/services/locationTask';
import React, { useCallback, useEffect, useRef } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import { NavigationContainer, createNavigationContainerRef } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import * as Notifications from 'expo-notifications';
import { Ionicons } from '@expo/vector-icons';

import { AuthProvider, useAuth } from './src/hooks/useAuth';
import { DriverDataProvider, useDriver } from './src/hooks/useDriver';
import { LocationProvider } from './src/hooks/useLocationTracking';
import { registerForPushNotifications, routeForUrl } from './src/services/push';
import { Button, colors } from './src/components/ui';

import LoginScreen from './src/screens/LoginScreen';
import HomeScreen from './src/screens/HomeScreen';
import OffersScreen from './src/screens/OffersScreen';
import JobsScreen from './src/screens/JobsScreen';
import RequestsScreen from './src/screens/RequestsScreen';
import ReturnTripsScreen from './src/screens/ReturnTripsScreen';
import JobDetailScreen from './src/screens/JobDetailScreen';
import EarningsScreen from './src/screens/EarningsScreen';
import SettingsScreen from './src/screens/SettingsScreen';

const Stack = createNativeStackNavigator();
const Tab = createBottomTabNavigator();
const navigationRef = createNavigationContainerRef();

const headerOptions = {
  headerStyle: { backgroundColor: colors.navy },
  headerTintColor: '#ffffff',
  headerTitleStyle: { fontWeight: '700' },
  headerShadowVisible: false,
};

const TAB_ICONS = {
  Home: ['home', 'home-outline'],
  Offers: ['notifications', 'notifications-outline'],
  Requests: ['file-tray-full', 'file-tray-full-outline'],
  Jobs: ['cube', 'cube-outline'],
  Earnings: ['wallet', 'wallet-outline'],
  Settings: ['settings', 'settings-outline'],
};

function MainTabs() {
  const { pendingJobs } = useDriver();
  const offerCount = pendingJobs.length;

  return (
    <Tab.Navigator
      screenOptions={({ route }) => ({
        ...headerOptions,
        tabBarActiveTintColor: colors.emerald,
        tabBarInactiveTintColor: colors.faint,
        tabBarIcon: ({ focused, color, size }) => {
          const [on, off] = TAB_ICONS[route.name] || ['ellipse', 'ellipse-outline'];
          return <Ionicons name={focused ? on : off} size={size} color={color} />;
        },
      })}
    >
      <Tab.Screen name="Home" component={HomeScreen} options={{ title: 'strapQ Driver', tabBarLabel: 'Home' }} />
      <Tab.Screen
        name="Offers"
        component={OffersScreen}
        options={{
          title: 'Job Offers',
          tabBarLabel: 'Offers',
          tabBarBadge: offerCount > 0 ? offerCount : undefined,
          tabBarBadgeStyle: { backgroundColor: colors.red },
        }}
      />
      <Tab.Screen name="Requests" component={RequestsScreen} options={{ title: 'Delivery Requests', tabBarLabel: 'Requests' }} />
      <Tab.Screen name="Jobs" component={JobsScreen} options={{ title: 'My Jobs', tabBarLabel: 'Jobs' }} />
      <Tab.Screen name="Earnings" component={EarningsScreen} options={{ title: 'Earnings' }} />
      <Tab.Screen name="Settings" component={SettingsScreen} options={{ title: 'Settings' }} />
    </Tab.Navigator>
  );
}

function Splash({ message, children }) {
  return (
    <View style={styles.splash}>
      <View style={styles.logo}>
        <Text style={styles.logoText}>S</Text>
      </View>
      {message ? <Text style={styles.splashText}>{message}</Text> : <ActivityIndicator color={colors.emerald} size="large" />}
      {children}
    </View>
  );
}

/**
 * Push plumbing (needs auth + driver data + navigation):
 *  - registers the Expo push token with POST /api/push/register-device after login
 *  - refreshes offers/jobs when a push arrives while the app is open
 *  - routes taps (data.url, e.g. "/driver") to the matching tab, including cold starts
 */
function PushBridge({ navReady }) {
  const { user } = useAuth();
  const { refreshLive } = useDriver();
  const userId = user?.id || null;
  const handledResponse = useRef(null);

  useEffect(() => {
    if (userId) registerForPushNotifications();
  }, [userId]);

  const openFromNotification = useCallback(
    (response) => {
      const id = response?.notification?.request?.identifier;
      if (!response || handledResponse.current === id) return;
      handledResponse.current = id;
      const data = response.notification.request.content.data || {};
      const { tab } = routeForUrl(data.url);
      refreshLive();
      if (navigationRef.isReady()) navigationRef.navigate('Main', { screen: tab });
    },
    [refreshLive]
  );

  useEffect(() => {
    if (!userId) return undefined;
    const received = Notifications.addNotificationReceivedListener(() => refreshLive());
    const tapped = Notifications.addNotificationResponseReceivedListener(openFromNotification);
    return () => {
      received.remove();
      tapped.remove();
    };
  }, [userId, refreshLive, openFromNotification]);

  // App opened by tapping a notification while it was closed
  useEffect(() => {
    if (!userId || !navReady) return;
    Notifications.getLastNotificationResponseAsync()
      .then((response) => response && openFromNotification(response))
      .catch(() => {});
  }, [userId, navReady, openFromNotification]);

  return null;
}

function AppNavigator() {
  const { isAuthenticated, loading, bootError, retry, logout } = useAuth();

  if (loading) return <Splash />;
  if (bootError && !isAuthenticated) {
    return (
      <Splash message={bootError}>
        <Button title="Try again" variant="success" icon="refresh" onPress={retry} style={styles.splashButton} />
        <Button title="Sign out" variant="ghost" onPress={logout} style={styles.splashButtonSmall} />
      </Splash>
    );
  }

  return (
    <Stack.Navigator screenOptions={{ headerShown: false }}>
      {!isAuthenticated ? (
        <Stack.Screen name="Login" component={LoginScreen} />
      ) : (
        <>
          <Stack.Screen name="Main" component={MainTabs} />
          <Stack.Screen
            name="JobDetail"
            component={JobDetailScreen}
            options={{ ...headerOptions, headerShown: true, title: 'Job Details', headerBackTitle: 'Back' }}
          />
          <Stack.Screen
            name="ReturnTrips"
            component={ReturnTripsScreen}
            options={{ ...headerOptions, headerShown: true, title: 'Return Trips', headerBackTitle: 'Back' }}
          />
        </>
      )}
    </Stack.Navigator>
  );
}

export default function App() {
  const [navReady, setNavReady] = React.useState(false);

  return (
    <SafeAreaProvider>
      <AuthProvider>
        <DriverDataProvider>
          <LocationProvider>
            <NavigationContainer ref={navigationRef} onReady={() => setNavReady(true)}>
              <StatusBar style="light" />
              <PushBridge navReady={navReady} />
              <AppNavigator />
            </NavigationContainer>
          </LocationProvider>
        </DriverDataProvider>
      </AuthProvider>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  splash: { flex: 1, backgroundColor: colors.navy, alignItems: 'center', justifyContent: 'center', padding: 24 },
  logo: {
    width: 80,
    height: 80,
    borderRadius: 18,
    backgroundColor: colors.emerald,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 24,
  },
  logoText: { color: '#fff', fontSize: 36, fontWeight: '800' },
  splashText: { color: '#e2e8f0', fontSize: 15, textAlign: 'center', lineHeight: 22, marginBottom: 20 },
  splashButton: { alignSelf: 'stretch' },
  splashButtonSmall: { alignSelf: 'stretch', marginTop: 8 },
});
