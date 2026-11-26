// Auth token storage: expo-secure-store on iOS/Android, AsyncStorage on web (SecureStore is native-only).
// The token is cached in memory so the API interceptor doesn't hit the keychain on every request.
import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import AsyncStorage from '@react-native-async-storage/async-storage';

const TOKEN_KEY = 'strapq_token';
const LEGACY_ASYNC_KEY = 'strapq_token'; // older builds kept the token in AsyncStorage
const useSecureStore = Platform.OS !== 'web';

// AFTER_FIRST_UNLOCK lets the background location task read the token while the phone is locked.
const secureOpts = { keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK };

let cached; // undefined = not loaded yet, null = no token

export async function getToken() {
  if (cached !== undefined) return cached;
  try {
    if (useSecureStore) {
      let token = await SecureStore.getItemAsync(TOKEN_KEY, secureOpts);
      if (!token) {
        // One-time migration from AsyncStorage
        const legacy = await AsyncStorage.getItem(LEGACY_ASYNC_KEY);
        if (legacy) {
          await SecureStore.setItemAsync(TOKEN_KEY, legacy, secureOpts);
          await AsyncStorage.removeItem(LEGACY_ASYNC_KEY);
          token = legacy;
        }
      }
      cached = token || null;
    } else {
      cached = (await AsyncStorage.getItem(TOKEN_KEY)) || null;
    }
  } catch (e) {
    console.warn('strapQ: could not read auth token', e?.message);
    cached = null;
  }
  return cached;
}

export async function setToken(token) {
  cached = token || null;
  if (!token) return clearToken();
  if (useSecureStore) await SecureStore.setItemAsync(TOKEN_KEY, token, secureOpts);
  else await AsyncStorage.setItem(TOKEN_KEY, token);
  return undefined;
}

export async function clearToken() {
  cached = null;
  try {
    if (useSecureStore) await SecureStore.deleteItemAsync(TOKEN_KEY, secureOpts);
    await AsyncStorage.removeItem(LEGACY_ASYNC_KEY);
  } catch (e) {
    console.warn('strapQ: could not clear auth token', e?.message);
  }
}
