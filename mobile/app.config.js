// Expo app config (replaces app.json so build-time env vars can be read).
//
// Env vars (put them in mobile/.env for `npx expo start`, or in eas.json / EAS secrets for builds):
//   EXPO_PUBLIC_API_URL         backend origin, e.g. https://api.strapq.com  (with or without trailing /api)
//   EXPO_PUBLIC_WEB_URL         web app origin for "Complete on web" links, e.g. https://app.strapq.com
//   EXPO_PUBLIC_EAS_PROJECT_ID  EAS project id (needed for Expo push tokens + EAS builds)
//   GOOGLE_SERVICES_JSON        optional path to google-services.json (default ./google-services.json)
const fs = require('fs');
const path = require('path');

const API_URL = (process.env.EXPO_PUBLIC_API_URL || '').trim();
const WEB_URL = (process.env.EXPO_PUBLIC_WEB_URL || '').trim();
const EAS_PROJECT_ID = (process.env.EXPO_PUBLIC_EAS_PROJECT_ID || '').trim();
const BUILD_PROFILE = process.env.EAS_BUILD_PROFILE || '';

// Store builds must talk to the API over https (Android release builds block cleartext anyway).
if (BUILD_PROFILE === 'production') {
  if (!/^https:\/\//i.test(API_URL)) {
    throw new Error('EXPO_PUBLIC_API_URL must be an https:// URL for production builds.');
  }
  if (WEB_URL && !/^https:\/\//i.test(WEB_URL)) {
    throw new Error('EXPO_PUBLIC_WEB_URL must be an https:// URL for production builds.');
  }
}

// FCM config is optional: only reference it when the file is actually present,
// otherwise `expo prebuild` / EAS fails on a missing file.
const googleServicesPath = process.env.GOOGLE_SERVICES_JSON || './google-services.json';
const hasGoogleServices = fs.existsSync(path.resolve(__dirname, googleServicesPath));

const LOCATION_WHEN_IN_USE =
  'strapQ uses your location to find delivery jobs near you and to show customers where their delivery is.';
const LOCATION_ALWAYS =
  'While you are carrying a delivery, strapQ keeps sharing your location with the customer even if the app is in the background or the screen is off.';

module.exports = () => ({
  expo: {
    name: 'strapQ Driver',
    slug: 'strapq-driver',
    scheme: 'strapqdriver',
    version: '1.0.0',
    orientation: 'portrait',
    icon: './assets/icon.png',
    userInterfaceStyle: 'light',
    splash: {
      image: './assets/splash.png',
      resizeMode: 'contain',
      backgroundColor: '#0f172a',
    },
    assetBundlePatterns: ['assets/*'],
    ios: {
      supportsTablet: false,
      bundleIdentifier: 'com.strapq.driver',
      infoPlist: {
        NSLocationWhenInUseUsageDescription: LOCATION_WHEN_IN_USE,
        NSLocationAlwaysAndWhenInUseUsageDescription: LOCATION_ALWAYS,
        NSLocationAlwaysUsageDescription: LOCATION_ALWAYS,
        UIBackgroundModes: ['location', 'fetch', 'remote-notification'],
      },
    },
    android: {
      package: 'com.strapq.driver',
      adaptiveIcon: {
        foregroundImage: './assets/adaptive-icon.png',
        backgroundColor: '#0f172a',
      },
      permissions: [
        'ACCESS_COARSE_LOCATION',
        'ACCESS_FINE_LOCATION',
        'ACCESS_BACKGROUND_LOCATION',
        'FOREGROUND_SERVICE',
        'FOREGROUND_SERVICE_LOCATION',
        'RECEIVE_BOOT_COMPLETED',
        'VIBRATE',
        'POST_NOTIFICATIONS',
      ],
      ...(hasGoogleServices ? { googleServicesFile: googleServicesPath } : {}),
    },
    plugins: [
      [
        'expo-location',
        {
          locationWhenInUsePermission: LOCATION_WHEN_IN_USE,
          locationAlwaysAndWhenInUsePermission: LOCATION_ALWAYS,
          locationAlwaysPermission: LOCATION_ALWAYS,
          isAndroidBackgroundLocationEnabled: true,
          isAndroidForegroundServiceEnabled: true,
        },
      ],
      [
        'expo-notifications',
        {
          icon: './assets/notification-icon.png',
          color: '#059669',
        },
      ],
    ],
    extra: {
      apiUrl: API_URL,
      webUrl: WEB_URL,
      hasGoogleServices,
      ...(EAS_PROJECT_ID ? { eas: { projectId: EAS_PROJECT_ID } } : {}),
    },
  },
});
