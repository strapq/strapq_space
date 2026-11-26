// Team permissions: which business the user is acting for, and what they may do there.
//
// - Loads GET /api/me/memberships (businesses the user is an active team member of).
// - `actingAs` (owner id) is persisted in localStorage 'strapq_act_as'.
// - An axios request interceptor adds `X-Act-As: <owner id>` to strapQ API calls
//   while acting for another business (never to third-party URLs).
// - Owners (not acting for anyone) can do everything: can() === true.
//
// Usage:
//   <AuthProvider><PermissionsProvider>…</PermissionsProvider></AuthProvider>
//   const { can, isOwner, actingAs, setActingAs, memberships } = usePermissions();
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { useAuth } from '@/contexts/AuthContext';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
export const ACT_AS_KEY = 'strapq_act_as';
const NOT_MEMBER = 'not an active team member';

// ── module-level header state (read synchronously by the interceptor, so requests
//    fired by child components on first render already carry the header) ──
const headerState = {
    actAs: (typeof window !== 'undefined' && window.localStorage.getItem(ACT_AS_KEY)) || null,
    userId: null,
};

function isStrapqApi(url = '') {
    const base = process.env.REACT_APP_BACKEND_URL || '';
    if (url.startsWith('/api')) return true;
    return !!base && url.startsWith(`${base}/api`);
}

let interceptorsInstalled = false;
function installInterceptors() {
    if (interceptorsInstalled) return;
    interceptorsInstalled = true;
    axios.interceptors.request.use((config) => {
        const { actAs, userId } = headerState;
        if (actAs && actAs !== userId && !config.skipActAs && isStrapqApi(config.url || '')) {
            config.headers = config.headers || {};
            if (typeof config.headers.set === 'function') config.headers.set('X-Act-As', actAs);
            else config.headers['X-Act-As'] = actAs;
        }
        return config;
    });
}
installInterceptors();

function writeActAs(ownerId) {
    headerState.actAs = ownerId || null;
    if (ownerId) window.localStorage.setItem(ACT_AS_KEY, ownerId);
    else window.localStorage.removeItem(ACT_AS_KEY);
}

const OWNER_VALUE = {
    memberships: [],
    actingAs: null,
    current: null,
    setActingAs: () => {},
    permissions: ['*'],
    can: () => true,
    isOwner: true,
    loading: false,
    refresh: async () => [],
};

const PermissionsContext = createContext(OWNER_VALUE);

export function PermissionsProvider({ children }) {
    const { user, token } = useAuth();
    const [memberships, setMemberships] = useState([]);
    const [actingAs, setActingAsState] = useState(headerState.actAs);
    const [loading, setLoading] = useState(false);
    const [loadedFor, setLoadedFor] = useState(null);

    headerState.userId = user?.id || null;

    const setActingAs = useCallback((ownerId) => {
        const value = ownerId && ownerId !== headerState.userId ? ownerId : null;
        writeActAs(value);
        setActingAsState(value);
    }, []);

    const refresh = useCallback(async () => {
        if (!token) {
            setMemberships([]);
            return [];
        }
        const forUser = headerState.userId;
        setLoading(true);
        try {
            // Never send X-Act-As here: memberships are always about the logged-in user.
            const res = await axios.get(`${API}/me/memberships`, { skipActAs: true });
            const list = Array.isArray(res.data) ? res.data : [];
            setMemberships(list);
            setLoadedFor(forUser);
            return list;
        } catch {
            // Network hiccup: keep the current state rather than kicking the user out of a business
            return null;
        } finally {
            setLoading(false);
        }
    }, [token]);

    // Load memberships for the logged-in user; forget acting-as on logout.
    useEffect(() => {
        if (!token) {
            setMemberships([]);
            if (headerState.actAs) setActingAs(null);
            return;
        }
        if (user) refresh();
    }, [token, user, refresh, setActingAs]);

    // Drop a stale acting-as (membership revoked / other account logged in) — only once
    // memberships for *this* user have actually been loaded.
    useEffect(() => {
        if (!user || !actingAs || loadedFor !== user.id) return;
        if (actingAs === user.id || !memberships.some((m) => m.owner_id === actingAs)) {
            setActingAs(null);
        }
    }, [memberships, actingAs, user, loadedFor, setActingAs]);

    // Membership revoked while in use → fall back to own account.
    useEffect(() => {
        const id = axios.interceptors.response.use(
            (r) => r,
            (error) => {
                const detail = error?.response?.data?.detail;
                if (error?.response?.status === 403 && typeof detail === 'string'
                    && detail.includes(NOT_MEMBER) && headerState.actAs) {
                    setActingAs(null);
                    toast.error('Your access to that business was removed. Switched back to your account.');
                    refresh();
                }
                return Promise.reject(error);
            },
        );
        return () => axios.interceptors.response.eject(id);
    }, [setActingAs, refresh]);

    const value = useMemo(() => {
        const current = actingAs ? memberships.find((m) => m.owner_id === actingAs) || null : null;
        const isOwner = !actingAs;
        const permissions = isOwner ? ['*'] : (current?.permissions || []);
        const can = (perm) => {
            if (isOwner || permissions.includes('*')) return true;
            if (permissions.includes(perm)) return true;
            const area = String(perm || '').split(':')[0];
            return permissions.includes(`${area}:*`);
        };
        return { memberships, actingAs, current, setActingAs, permissions, can, isOwner, loading, refresh };
    }, [memberships, actingAs, setActingAs, loading, refresh]);

    return <PermissionsContext.Provider value={value}>{children}</PermissionsContext.Provider>;
}

/** Works with or without a provider (without one, the user is treated as the owner). */
export function usePermissions() {
    return useContext(PermissionsContext);
}

export default usePermissions;
