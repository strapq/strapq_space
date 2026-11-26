import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import api from '../services/api';
import { getToken, setToken, clearToken } from '../services/tokenStorage';
import { on, AUTH_EXPIRED } from '../services/events';
import { stopBackgroundLocation } from '../services/locationTask';
import { errorText } from '../utils/format';

export const DRIVER_ONLY_MESSAGE = 'This app is for strapQ drivers. Sign up as a driver on the web.';

const AuthContext = createContext(null);

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within an AuthProvider');
  return context;
};

class NotDriverError extends Error {
  constructor() {
    super(DRIVER_ONLY_MESSAGE);
    this.code = 'NOT_DRIVER';
  }
}

/** Refuse non-drivers; flip drivers whose active view is another role into the driver role. */
async function ensureDriver(user) {
  const roles = user?.roles || [];
  if (!roles.includes('driver')) throw new NotDriverError();
  if (user.active_role !== 'driver') return api.switchRole('driver');
  return user;
}

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [bootError, setBootError] = useState(null);

  const endSession = useCallback(async () => {
    await stopBackgroundLocation();
    await clearToken();
    setUser(null);
  }, []);

  const restore = useCallback(async () => {
    setLoading(true);
    setBootError(null);
    try {
      const token = await getToken();
      if (token) setUser(await ensureDriver(await api.getMe()));
    } catch (error) {
      if (error?.code === 'NOT_DRIVER' || error?.response?.status === 401) {
        await endSession();
      } else if (!error?.response) {
        // Offline / server unreachable: keep the token and let the driver retry
        setBootError(errorText(error, 'Could not reach strapQ.'));
      } else {
        console.warn('strapQ: session restore failed', error?.response?.status);
        await endSession();
      }
    } finally {
      setLoading(false);
    }
  }, [endSession]);

  useEffect(() => {
    restore();
  }, [restore]);

  // Any 401 from the API => global logout (token is already cleared by the interceptor)
  useEffect(() => on(AUTH_EXPIRED, () => {
    stopBackgroundLocation();
    setUser(null);
  }), []);

  const login = useCallback(async (email, password) => {
    const { access_token: accessToken, user: loggedIn } = await api.login(email, password);
    // Refuse before persisting anything for non-drivers
    if (!(loggedIn?.roles || []).includes('driver')) throw new NotDriverError();
    await setToken(accessToken);
    try {
      const driver = await ensureDriver(loggedIn);
      setUser(driver);
      return driver;
    } catch (error) {
      await clearToken();
      throw error;
    }
  }, []);

  const logout = useCallback(() => endSession(), [endSession]);

  // Re-read the profile (verification status, rating, wallet) e.g. when Settings gains focus
  const refreshUser = useCallback(async () => {
    try {
      const me = await api.getMe();
      setUser(me);
      return me;
    } catch (error) {
      return null;
    }
  }, []);

  const value = useMemo(
    () => ({ user, loading, bootError, isAuthenticated: !!user, login, logout, refreshUser, retry: restore }),
    [user, loading, bootError, login, logout, refreshUser, restore]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};
