// Runtime configuration resolved from app.config.js `extra` (or EXPO_PUBLIC_* inlined at bundle time).
import Constants from 'expo-constants';

const extra = Constants.expoConfig?.extra || Constants.manifest?.extra || {};

/**
 * Normalise a backend origin: accept "https://host", "https://host/", "https://host/api" or
 * "https://host/api/" and return the origin without a trailing slash or /api suffix.
 * The API client then always calls `${API_ORIGIN}/api/...`.
 */
export function normaliseApiOrigin(raw) {
  let url = String(raw || '').trim();
  url = url.replace(/\/+$/, '');
  url = url.replace(/\/api$/i, '');
  return url.replace(/\/+$/, '');
}

const trimSlash = (u) => String(u || '').trim().replace(/\/+$/, '');

export const API_ORIGIN = normaliseApiOrigin(process.env.EXPO_PUBLIC_API_URL || extra.apiUrl);
export const API_BASE_URL = API_ORIGIN ? `${API_ORIGIN}/api` : '';
export const WEB_URL = trimSlash(process.env.EXPO_PUBLIC_WEB_URL || extra.webUrl) || API_ORIGIN;
export const EAS_PROJECT_ID =
  extra?.eas?.projectId || process.env.EXPO_PUBLIC_EAS_PROJECT_ID || Constants.easConfig?.projectId || null;

if (!API_ORIGIN) {
  console.warn('strapQ: API URL is not configured. Set EXPO_PUBLIC_API_URL (see mobile/README.md).');
} else if (!__DEV__ && !/^https:\/\//i.test(API_ORIGIN)) {
  // Release builds block cleartext traffic on Android; fail loudly instead of silently timing out.
  console.error(`strapQ: release builds must use an https API URL (got ${API_ORIGIN}).`);
}

// Web pages for flows that are not rebuilt natively in Phase 1
export const WEB_PATHS = {
  onboarding: '/driver/onboarding',
  verification: '/verification',
  wallet: '/wallet',
  driver: '/driver',
};

export const webUrl = (key) => `${WEB_URL}${WEB_PATHS[key] || key}`;
