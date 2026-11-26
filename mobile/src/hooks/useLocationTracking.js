// App-level location tracking (not tied to any screen).
//
//   Foreground watcher : runs while the app is open AND (driver is on shift OR carrying a job).
//   Background task    : runs while carrying an active job (survives app close / screen off).
//   Both post to /api/driver/location through postFix(), throttled to one post per 30s.
//   Everything stops on going offline with no active jobs, and on logout.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { Alert, Linking, Platform } from 'react-native';
import * as Location from 'expo-location';
import { useAuth } from './useAuth';
import { useDriver } from './useDriver';
import {
  MIN_POST_INTERVAL_MS,
  ensureForegroundPermission,
  getCurrentFix,
  getLastFix,
  isBackgroundLocationRunning,
  onFix,
  onLocationResult,
  postFix,
  resetLocationState,
  setCarryingJob,
  startBackgroundLocation,
  stopBackgroundLocation,
  toFix,
} from '../services/locationTask';

const HEARTBEAT_MS = 60000; // keep stationary drivers fresh (iOS only reports on movement)
const ACTIVE_HEARTBEAT_MS = 20000; // while carrying a job: near real-time tracking for the recipient
const STALE_FIX_MS = 120000;

const LocationContext = createContext(null);

export const useLocationTracking = () => {
  const ctx = useContext(LocationContext);
  if (!ctx) throw new Error('useLocationTracking must be used within a LocationProvider');
  return ctx;
};

const BACKGROUND_RATIONALE =
  Platform.OS === 'android'
    ? 'While you carry a delivery, strapQ shares your live location with the customer, even when the app is closed or the screen is off.\n\nOn the next screen choose "Allow all the time".'
    : 'While you carry a delivery, strapQ shares your live location with the customer, even when the app is in the background.\n\nWhen asked, choose "Change to Always Allow".';

export function LocationProvider({ children }) {
  const { user } = useAuth();
  const { status, activeCount, appState } = useDriver();
  const [permissions, setPermissions] = useState({ foreground: null, background: null });
  const [currentLocation, setCurrentLocation] = useState(getLastFix());
  const [lastResult, setLastResult] = useState(null);
  const [lastPostedAt, setLastPostedAt] = useState(null);
  const [backgroundActive, setBackgroundActive] = useState(false);
  const [error, setError] = useState(null);
  const askedBackground = useRef(false);

  const loggedIn = !!user;
  const foreground = appState === 'active';
  const shouldTrack = loggedIn && (status !== 'offline' || activeCount > 0);
  const needsBackground = loggedIn && activeCount > 0;
  const carrying = activeCount > 0;

  // Tighter post throttle (15s) while carrying a job; 30s when merely available
  useEffect(() => {
    setCarryingJob(loggedIn && carrying);
  }, [loggedIn, carrying]);

  const checkPermissions = useCallback(async () => {
    try {
      const [fg, bg] = await Promise.all([
        Location.getForegroundPermissionsAsync(),
        Location.getBackgroundPermissionsAsync(),
      ]);
      const next = { foreground: fg.status, background: bg.status, canAskBackground: bg.canAskAgain };
      setPermissions(next);
      return next;
    } catch (e) {
      return { foreground: null, background: null };
    }
  }, []);

  // Subscribe to fixes/results from any source (watcher, background task, availability changes)
  useEffect(() => onFix(setCurrentLocation), []);
  useEffect(
    () =>
      onLocationResult((res) => {
        setLastResult(res);
        setLastPostedAt(Date.now());
        setError(null);
      }),
    []
  );

  // Re-check permissions on launch and whenever the app returns (user may have changed Settings)
  useEffect(() => {
    if (foreground) checkPermissions();
  }, [foreground, checkPermissions]);

  // Logout: stop everything and forget the last position
  useEffect(() => {
    if (loggedIn) return;
    stopBackgroundLocation().then(() => setBackgroundActive(false));
    resetLocationState();
    setCurrentLocation(null);
    setLastResult(null);
    setLastPostedAt(null);
    askedBackground.current = false;
  }, [loggedIn]);

  // ── Foreground watcher + heartbeat ──
  useEffect(() => {
    if (!shouldTrack || !foreground) return undefined;
    let cancelled = false;
    let sub = null;

    const send = (fix) =>
      postFix(fix).catch((e) => {
        if (e?.response?.status !== 401) setError('Could not send your location. Retrying…');
      });

    (async () => {
      let perms = await checkPermissions();
      if (cancelled) return;
      if (perms.foreground !== 'granted') {
        // e.g. a job accepted on the web before this app ever asked
        await ensureForegroundPermission().catch(() => false);
        perms = await checkPermissions();
        if (cancelled) return;
      }
      if (perms.foreground !== 'granted') {
        setError('Location permission is off. strapQ cannot match you to jobs or track deliveries.');
        return;
      }
      try {
        sub = await Location.watchPositionAsync(
          { accuracy: Location.Accuracy.High, timeInterval: 15000, distanceInterval: 25 },
          (loc) => send(toFix(loc))
        );
        if (cancelled) sub.remove();
      } catch (e) {
        setError(e?.message || 'Could not start location updates.');
      }
    })();

    const heartbeat = setInterval(async () => {
      let fix = getLastFix();
      if (!fix || Date.now() - (fix.timestamp || 0) > STALE_FIX_MS) {
        try {
          fix = await getCurrentFix();
        } catch (e) {
          setError(e?.message);
          return;
        }
      }
      send(fix);
    }, carrying ? ACTIVE_HEARTBEAT_MS : HEARTBEAT_MS);

    return () => {
      cancelled = true;
      clearInterval(heartbeat);
      if (sub) sub.remove();
    };
  }, [shouldTrack, foreground, carrying, checkPermissions]);

  const requestBackground = useCallback(
    async ({ explain = true } = {}) => {
      const perms = await checkPermissions();
      if (perms.foreground !== 'granted') {
        const { status: fg } = await Location.requestForegroundPermissionsAsync();
        if (fg !== 'granted') return false;
      }
      if (perms.background === 'granted') return true;
      if (perms.background === 'denied' && perms.canAskBackground === false) {
        Alert.alert(
          'Background location is off',
          'Open Settings → Location and choose "Allow all the time" so customers can follow their delivery.',
          [
            { text: 'Not now', style: 'cancel' },
            { text: 'Open Settings', onPress: () => Linking.openSettings() },
          ]
        );
        return false;
      }
      if (explain) {
        const proceed = await new Promise((resolve) =>
          Alert.alert('Share location during deliveries', BACKGROUND_RATIONALE, [
            { text: 'Not now', style: 'cancel', onPress: () => resolve(false) },
            { text: 'Continue', onPress: () => resolve(true) },
          ], { cancelable: false })
        );
        if (!proceed) return false;
      }
      // Android 10+: separate prompt (Android 11+ opens the app's location settings page)
      const { status: bg } = await Location.requestBackgroundPermissionsAsync();
      await checkPermissions();
      return bg === 'granted';
    },
    [checkPermissions]
  );

  // ── Background task while carrying an active job ──
  useEffect(() => {
    if (!loggedIn) return undefined;
    let cancelled = false;
    (async () => {
      if (!needsBackground) {
        await stopBackgroundLocation();
        if (!cancelled) setBackgroundActive(false);
        return;
      }
      let perms = await checkPermissions();
      if (perms.background !== 'granted' && !askedBackground.current && foreground) {
        askedBackground.current = true; // ask once per session; Settings has a manual button
        await requestBackground();
        perms = await checkPermissions();
      }
      if (cancelled || perms.background !== 'granted') return;
      try {
        await startBackgroundLocation();
        if (!cancelled) setBackgroundActive(await isBackgroundLocationRunning());
      } catch (e) {
        // e.g. Expo Go on Android, or the OS refused the foreground service
        console.warn('strapQ: background location unavailable', e?.message);
        if (!cancelled) setBackgroundActive(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [loggedIn, needsBackground, foreground, checkPermissions, requestBackground]);

  /** Manual "send my location now" (bypasses the 30s throttle). */
  const sendNow = useCallback(async () => {
    const fix = await getCurrentFix();
    return postFix(fix, { force: true });
  }, []);

  const requestForeground = useCallback(async () => {
    const { status: fg } = await Location.requestForegroundPermissionsAsync();
    await checkPermissions();
    return fg === 'granted';
  }, [checkPermissions]);

  const trackingFor = useCallback(
    (orderId) => (lastResult?.active_orders || []).find((o) => o.order_id === orderId) || null,
    [lastResult]
  );

  const value = useMemo(
    () => ({
      permissions,
      currentLocation,
      lastResult,
      lastPostedAt,
      isTracking: shouldTrack && permissions.foreground === 'granted',
      shouldTrack,
      backgroundActive,
      needsBackground,
      error,
      sendNow,
      requestForeground,
      requestBackground,
      checkPermissions,
      trackingFor,
      MIN_POST_INTERVAL_MS,
    }),
    [
      permissions, currentLocation, lastResult, lastPostedAt, shouldTrack, backgroundActive, needsBackground, error,
      sendNow, requestForeground, requestBackground, checkPermissions, trackingFor,
    ]
  );

  return <LocationContext.Provider value={value}>{children}</LocationContext.Provider>;
}
