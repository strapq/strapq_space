// App-level driver data: public config, availability, live offers, accepted jobs, preferences.
// One source of truth shared by every tab, so screens never fire duplicate requests.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { AppState } from 'react-native';
import api from '../services/api';
import { getCurrentFix, markPositionSent } from '../services/locationTask';
import { useAuth } from './useAuth';
import { errorText, isOpenJob } from '../utils/format';

export const OFFER_POLL_MS = 15000; // same cadence as the web driver app
const FOCUS_MAX_AGE_MS = 5000; // a tab focus right after a fetch doesn't refetch

const DriverContext = createContext(null);

export const useDriver = () => {
  const ctx = useContext(DriverContext);
  if (!ctx) throw new Error('useDriver must be used within a DriverDataProvider');
  return ctx;
};

export function DriverDataProvider({ children }) {
  const { user } = useAuth();
  const [config, setConfig] = useState(null);
  const [availability, setAvailability] = useState(null);
  const [pendingJobs, setPendingJobs] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [jobStats, setJobStats] = useState(null);
  const [prefs, setPrefs] = useState(null);
  const [loaded, setLoaded] = useState({});
  const [errors, setErrors] = useState({});
  const [availabilityAction, setAvailabilityAction] = useState(null);
  const [appState, setAppState] = useState(AppState.currentState);

  const inflight = useRef({});
  const fetchedAt = useRef({});
  const userId = user?.id || null;

  // Single-flight + freshness guard per resource
  const load = useCallback((key, fetcher, apply, { maxAge = 0 } = {}) => {
    if (inflight.current[key]) return inflight.current[key];
    if (maxAge && Date.now() - (fetchedAt.current[key] || 0) < maxAge) return Promise.resolve(null);
    const p = fetcher()
      .then((d) => {
        fetchedAt.current[key] = Date.now();
        apply(d);
        setErrors((e) => (e[key] ? { ...e, [key]: null } : e));
        setLoaded((l) => (l[key] ? l : { ...l, [key]: true }));
        return d;
      })
      .catch((err) => {
        if (err?.response?.status !== 401) {
          console.warn(`strapQ: loading ${key} failed`, err?.message);
          setErrors((e) => ({ ...e, [key]: errorText(err, `Could not load ${key}`) }));
        }
        setLoaded((l) => (l[key] ? l : { ...l, [key]: true }));
        return null;
      })
      .finally(() => {
        delete inflight.current[key];
      });
    inflight.current[key] = p;
    return p;
  }, []);

  const refreshConfig = useCallback(
    (opts) => load('config', api.getPublicConfig, setConfig, opts),
    [load]
  );
  const refreshAvailability = useCallback(
    (opts) => load('availability', api.getAvailability, setAvailability, opts),
    [load]
  );
  const refreshPending = useCallback(
    (opts) => load('pending', api.getPendingJobs, (d) => setPendingJobs(d?.pending_jobs || []), opts),
    [load]
  );
  const refreshJobs = useCallback(
    (opts) =>
      load('jobs', api.getDriverJobs, (d) => {
        setJobs(d?.jobs || []);
        setJobStats(d?.stats || null);
      }, opts),
    [load]
  );
  const refreshPrefs = useCallback((opts) => load('prefs', api.getPreferences, setPrefs, opts), [load]);

  /** Things that change when an offer/negotiation/delivery moves (push received, app resumed). */
  const refreshLive = useCallback(
    () => Promise.all([refreshAvailability(), refreshPending(), refreshJobs()]),
    [refreshAvailability, refreshPending, refreshJobs]
  );

  // Initial load after login; wipe everything on logout
  useEffect(() => {
    if (!userId) {
      setConfig(null);
      setAvailability(null);
      setPendingJobs([]);
      setJobs([]);
      setJobStats(null);
      setPrefs(null);
      setLoaded({});
      setErrors({});
      fetchedAt.current = {};
      return;
    }
    refreshConfig();
    refreshLive();
    refreshPrefs();
  }, [userId, refreshConfig, refreshLive, refreshPrefs]);

  // App state: refresh when coming back to the foreground
  const appStateRef = useRef(AppState.currentState);
  useEffect(() => {
    const sub = AppState.addEventListener('change', (next) => {
      const prev = appStateRef.current;
      appStateRef.current = next;
      setAppState(next);
      if (userId && prev !== 'active' && next === 'active') refreshLive();
    });
    return () => sub.remove();
  }, [userId, refreshLive]);

  const status = availability?.status || 'offline';

  // While available and the app is open: poll for new offers (refills arrive when others reject)
  useEffect(() => {
    if (!userId || status !== 'online' || appState !== 'active') return undefined;
    const t = setInterval(() => refreshPending(), OFFER_POLL_MS);
    return () => clearInterval(t);
  }, [userId, status, appState, refreshPending]);

  /** Available / New Trip / Offline — every "go available" captures a fresh GPS fix. */
  const changeAvailability = useCallback(
    async (mode) => {
      setAvailabilityAction(mode);
      setErrors((e) => ({ ...e, availabilityAction: null }));
      try {
        const coords = mode === 'offline' ? null : await getCurrentFix();
        const res = await api.setAvailability(mode, coords);
        if (coords) markPositionSent();
        setAvailability(res);
        fetchedAt.current.availability = Date.now();
        if (mode === 'offline') setPendingJobs([]);
        else refreshPending();
        return res;
      } catch (err) {
        const message = errorText(err, 'Could not update availability');
        setErrors((e) => ({ ...e, availabilityAction: message }));
        throw Object.assign(new Error(message), { cause: err });
      } finally {
        setAvailabilityAction(null);
      }
    },
    [refreshPending]
  );

  const acceptJob = useCallback(
    async (job, upfrontPercent = 0) => {
      try {
        return await api.acceptJob(job.id, upfrontPercent);
      } finally {
        refreshLive();
      }
    },
    [refreshLive]
  );

  const rejectJob = useCallback(
    async (job, reason) => {
      try {
        return await api.rejectJob(job.id, reason);
      } finally {
        refreshPending();
      }
    },
    [refreshPending]
  );

  const savePrefs = useCallback(
    async (maxActiveOrders) => {
      const res = await api.updatePreferences(maxActiveOrders);
      setPrefs(res);
      refreshAvailability();
      return res;
    },
    [refreshAvailability]
  );

  /** Called after any handover step (pickup count, delivery, release). */
  const afterHandover = useCallback(() => {
    refreshJobs();
    refreshAvailability();
  }, [refreshJobs, refreshAvailability]);

  const activeJobs = useMemo(() => jobs.filter(isOpenJob), [jobs]);
  const activeCount = Math.max(availability?.active_count || 0, activeJobs.length);

  const value = useMemo(
    () => ({
      config,
      requireCode: config ? config.require_delivery_code !== false : true, // strict until config says otherwise
      vehicleLabels: config?.vehicles?.vehicle_labels || {},
      availability,
      status,
      activeCount,
      pendingJobs,
      jobs,
      activeJobs,
      jobStats,
      prefs,
      loaded,
      errors,
      appState,
      availabilityAction,
      refreshConfig,
      refreshAvailability,
      refreshPending,
      refreshJobs,
      refreshPrefs,
      refreshLive,
      changeAvailability,
      acceptJob,
      rejectJob,
      savePrefs,
      afterHandover,
      FOCUS_MAX_AGE_MS,
    }),
    [
      config, availability, status, activeCount, pendingJobs, jobs, activeJobs, jobStats, prefs, loaded, errors,
      appState, availabilityAction, refreshConfig, refreshAvailability, refreshPending, refreshJobs, refreshPrefs,
      refreshLive, changeAvailability, acceptJob, rejectJob, savePrefs, afterHandover,
    ]
  );

  return <DriverContext.Provider value={value}>{children}</DriverContext.Provider>;
}
