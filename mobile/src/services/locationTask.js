// Location plumbing shared by the foreground watcher (LocationProvider) and the background task.
//
// POST /api/driver/location is the ONLY location endpoint: it refreshes the driver's position for
// matching and trails every active order. Both sources go through postFix(), which throttles to one
// post per MIN_POST_INTERVAL_MS so foreground + background never double-post in the same JS runtime.
//
// TaskManager.defineTask must run at module load, so App.js imports this file at the top.
import * as Location from 'expo-location';
import * as TaskManager from 'expo-task-manager';
import api from './api';
import { getToken } from './tokenStorage';

export const LOCATION_TASK_NAME = 'strapq-background-location';
export const MIN_POST_INTERVAL_MS = 30000;
// While carrying a job, post more often so the recipient's tracking page is near real-time
export const ACTIVE_POST_INTERVAL_MS = 15000;

let lastPostAt = 0;
let carryingJob = false;

/** LocationProvider (and the background task) flag whether the driver carries an active job. */
export function setCarryingJob(value) {
  carryingJob = !!value;
}
let inFlight = null;
let lastFix = null;
const resultListeners = new Set();
const fixListeners = new Set();

/** expo-location object -> API fix (speed km/h; iOS reports -1 when unknown). */
export const toFix = (loc) => {
  const c = loc?.coords || {};
  return {
    lat: c.latitude,
    lng: c.longitude,
    speed: c.speed != null && c.speed >= 0 ? c.speed * 3.6 : null,
    heading: c.heading != null && c.heading >= 0 ? c.heading : null,
    accuracy: c.accuracy,
    timestamp: loc?.timestamp || Date.now(),
  };
};

export const getLastFix = () => lastFix;
export const getLastPostAt = () => lastPostAt;

export function publishFix(fix) {
  if (!fix || fix.lat == null || fix.lng == null) return;
  lastFix = fix;
  fixListeners.forEach((fn) => fn(fix));
}

export const onFix = (fn) => {
  fixListeners.add(fn);
  return () => fixListeners.delete(fn);
};

export const onLocationResult = (fn) => {
  resultListeners.add(fn);
  return () => resultListeners.delete(fn);
};

/**
 * Post a fix to /api/driver/location (throttled). `force` skips the throttle (manual "send now").
 * Returns the API response ({status, city, active_orders[...]}) or null when throttled.
 */
export async function postFix(fix, { force = false } = {}) {
  if (!fix || fix.lat == null || fix.lng == null) return null;
  publishFix(fix);
  if (inFlight) {
    if (!force) return null;
    try { await inFlight; } catch (e) { /* ignore, we retry below */ }
  }
  const minGap = carryingJob ? ACTIVE_POST_INTERVAL_MS : MIN_POST_INTERVAL_MS;
  if (!force && Date.now() - lastPostAt < minGap) return null;
  lastPostAt = Date.now();
  inFlight = api
    .postLocation(fix)
    .then((res) => {
      resultListeners.forEach((fn) => fn(res, fix));
      return res;
    })
    .finally(() => {
      inFlight = null;
    });
  return inFlight;
}

export function resetLocationState() {
  lastPostAt = 0;
  lastFix = null;
}

/** POST /driver/availability also stores the position: start the 30s throttle window from it. */
export function markPositionSent() {
  lastPostAt = Date.now();
}

/** Ask for foreground ("while using the app") permission if needed. Returns true when granted. */
export async function ensureForegroundPermission() {
  const current = await Location.getForegroundPermissionsAsync();
  if (current.status === 'granted') return true;
  if (current.status === 'denied' && !current.canAskAgain) return false;
  const { status } = await Location.requestForegroundPermissionsAsync();
  return status === 'granted';
}

/** One fresh GPS fix (used for every "go available" action and "send location now"). */
export async function getCurrentFix() {
  const granted = await ensureForegroundPermission();
  if (!granted) {
    const err = new Error('Location permission denied. Enable location access to go available.');
    err.code = 'LOCATION_DENIED';
    throw err;
  }
  const servicesOn = await Location.hasServicesEnabledAsync();
  if (!servicesOn) {
    const err = new Error('Location services are turned off. Turn on GPS and try again.');
    err.code = 'LOCATION_OFF';
    throw err;
  }
  try {
    const loc = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High });
    const fix = toFix(loc);
    publishFix(fix);
    return fix;
  } catch (e) {
    const known = await Location.getLastKnownPositionAsync({ maxAge: 120000 });
    if (known) {
      const fix = toFix(known);
      publishFix(fix);
      return fix;
    }
    throw new Error('Could not get your location. Move to an open area and try again.');
  }
}

export async function isBackgroundLocationRunning() {
  try {
    return await Location.hasStartedLocationUpdatesAsync(LOCATION_TASK_NAME);
  } catch (e) {
    return false;
  }
}

/** Start background updates (Android foreground service). Requires "Allow all the time". */
export async function startBackgroundLocation() {
  if (await isBackgroundLocationRunning()) return true;
  await Location.startLocationUpdatesAsync(LOCATION_TASK_NAME, {
    accuracy: Location.Accuracy.Balanced,
    timeInterval: 15000,
    distanceInterval: 30,
    deferredUpdatesInterval: 15000,
    pausesUpdatesAutomatically: false,
    activityType: Location.ActivityType.AutomotiveNavigation,
    showsBackgroundLocationIndicator: true,
    foregroundService: {
      notificationTitle: 'strapQ Driver: delivery in progress',
      notificationBody: 'Sharing your live location with the customer.',
      notificationColor: '#059669',
    },
  });
  return true;
}

export async function stopBackgroundLocation() {
  try {
    if (await isBackgroundLocationRunning()) {
      await Location.stopLocationUpdatesAsync(LOCATION_TASK_NAME);
    }
  } catch (e) {
    console.warn('strapQ: could not stop background location', e?.message);
  }
}

// ── Background task: runs while carrying an active delivery, even with the app closed ──
TaskManager.defineTask(LOCATION_TASK_NAME, async ({ data, error }) => {
  if (error) {
    console.warn('strapQ: background location error', error?.message);
    return;
  }
  const locations = data?.locations || [];
  const latest = locations[locations.length - 1];
  if (!latest) return;
  try {
    if (!(await getToken())) {
      // Logged out: never keep tracking
      await stopBackgroundLocation();
      return;
    }
    setCarryingJob(true); // this task only runs while carrying a delivery
    const res = await postFix(toFix(latest));
    if (res && Array.isArray(res.active_orders) && res.active_orders.length === 0) {
      // Nothing left to trail: background tracking is only for active deliveries
      setCarryingJob(false);
      await stopBackgroundLocation();
    }
  } catch (e) {
    if (e?.response?.status === 401) await stopBackgroundLocation();
    else console.warn('strapQ: background location post failed', e?.message);
  }
});
