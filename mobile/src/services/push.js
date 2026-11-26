// Expo push: register this device with the backend after login and route notification taps.
import { Platform } from 'react-native';
import * as Device from 'expo-device';
import * as Notifications from 'expo-notifications';
import api from './api';
import { EAS_PROJECT_ID } from '../config';

// Show pushes while the app is open (new offers matter most when the driver is looking at the app)
Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowAlert: true,
    shouldPlaySound: true,
    shouldSetBadge: false,
  }),
});

/** The backend sends with channelId "default" (dependencies._send_expo_push). */
async function ensureAndroidChannel() {
  if (Platform.OS !== 'android') return;
  await Notifications.setNotificationChannelAsync('default', {
    name: 'Jobs and deliveries',
    importance: Notifications.AndroidImportance.MAX,
    vibrationPattern: [0, 250, 250, 250],
    lightColor: '#059669',
    sound: 'default',
  });
}

/**
 * Ask permission, get the Expo push token and POST /api/push/register-device {token, platform}.
 * Skips gracefully (console warning) on simulators/web or when no EAS projectId is configured.
 */
export async function registerForPushNotifications() {
  if (Platform.OS === 'web') return null;
  if (!Device.isDevice) {
    console.warn('strapQ: push notifications need a physical device; skipping registration.');
    return null;
  }
  if (!EAS_PROJECT_ID) {
    console.warn('strapQ: EXPO_PUBLIC_EAS_PROJECT_ID / extra.eas.projectId is not set; skipping push registration.');
    return null;
  }
  try {
    await ensureAndroidChannel();
    let { status } = await Notifications.getPermissionsAsync();
    if (status !== 'granted') {
      ({ status } = await Notifications.requestPermissionsAsync());
    }
    if (status !== 'granted') {
      console.warn('strapQ: notification permission not granted; offers will only show while the app is open.');
      return null;
    }
    const { data: token } = await Notifications.getExpoPushTokenAsync({ projectId: EAS_PROJECT_ID });
    await api.registerPushDevice(token, Platform.OS);
    return token;
  } catch (e) {
    console.warn('strapQ: push registration failed', e?.message);
    return null;
  }
}

/**
 * Map a notification's data.url (web route, e.g. "/driver", "/orders/123") to an in-app screen.
 * Driver pushes (new offer, merchant counter, price agreed) point at "/driver" -> Offers tab.
 */
export function routeForUrl(url) {
  const u = String(url || '');
  if (u.startsWith('/driver') || u === '') return { tab: 'Offers' };
  if (u.startsWith('/wallet')) return { tab: 'Earnings' };
  if (u.startsWith('/verification')) return { tab: 'Settings' };
  return { tab: 'Jobs' };
}
