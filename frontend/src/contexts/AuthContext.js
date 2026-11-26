import { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import axios from 'axios';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const AuthContext = createContext(null);

// Roles a user can switch between in the app. The strapQ admin console is
// deliberately NOT offered anywhere in the UI (admins open /admin directly;
// AdminRoute + backend checks guard it).
const SWITCHABLE_ROLES = ['merchant', 'basic', 'driver', 'provider'];

export const ROLE_LABELS = {
    merchant: 'Business',
    basic: 'Personal sender',
    driver: 'Driver',
    provider: 'Logistics Provider',
};

export const useAuth = () => {
    const context = useContext(AuthContext);
    if (!context) {
        throw new Error('useAuth must be used within an AuthProvider');
    }
    return context;
};

export const AuthProvider = ({ children }) => {
    const [user, setUser] = useState(null);
    const [token, setToken] = useState(localStorage.getItem('strapq_token'));
    const [loading, setLoading] = useState(true);
    const tokenRef = useRef(token);
    tokenRef.current = token;

    const setAuthHeader = useCallback((authToken) => {
        if (authToken) {
            axios.defaults.headers.common['Authorization'] = `Bearer ${authToken}`;
        } else {
            delete axios.defaults.headers.common['Authorization'];
        }
    }, []);

    const logout = useCallback(() => {
        localStorage.removeItem('strapq_token');
        setToken(null);
        setUser(null);
        setAuthHeader(null);
    }, [setAuthHeader]);

    // An expired / revoked token logs the user out instead of leaving every page erroring
    useEffect(() => {
        const id = axios.interceptors.response.use(
            (res) => res,
            (error) => {
                const status = error?.response?.status;
                const url = error?.config?.url || '';
                const isAuthCall = url.includes('/auth/login') || url.includes('/auth/register');
                const sentToken = (error?.config?.headers?.Authorization || '').toString().startsWith('Bearer ');
                if (status === 401 && sentToken && !isAuthCall && tokenRef.current) {
                    logout();
                }
                return Promise.reject(error);
            }
        );
        return () => axios.interceptors.response.eject(id);
    }, [logout]);

    useEffect(() => {
        const initAuth = async () => {
            if (token) {
                setAuthHeader(token);
                try {
                    const response = await axios.get(`${API}/auth/me`);
                    setUser(response.data);
                } catch (error) {
                    console.error('Auth init error:', error);
                    localStorage.removeItem('strapq_token');
                    setToken(null);
                    setAuthHeader(null);
                }
            }
            setLoading(false);
        };
        initAuth();
    }, [token, setAuthHeader]);

    const login = async (email, password) => {
        const response = await axios.post(`${API}/auth/login`, { email: email.trim().toLowerCase(), password });
        const { access_token, user: userData } = response.data;

        localStorage.setItem('strapq_token', access_token);
        setToken(access_token);
        setAuthHeader(access_token);
        setUser(userData);

        return userData;
    };

    const register = async (userData) => {
        const response = await axios.post(`${API}/auth/register`, {
            ...userData,
            email: (userData.email || '').trim().toLowerCase(),
        });
        const { access_token, user: newUser, dva_setup_deferred } = response.data;

        localStorage.setItem('strapq_token', access_token);
        setToken(access_token);
        setAuthHeader(access_token);
        setUser(newUser);

        return { ...newUser, dva_setup_deferred };
    };

    /** Switch the active view to `targetRole` (granted on first use for self-service roles). */
    const switchRole = async (targetRole) => {
        if (!targetRole) throw new Error('switchRole requires a target role');
        const response = await axios.post(`${API}/auth/switch-role`, { role: targetRole });
        setUser(prev => ({
            ...prev,
            active_role: response.data.active_role,
            roles: response.data.roles
        }));
        return response.data.active_role;
    };

    const refreshUser = async () => {
        try {
            const response = await axios.get(`${API}/auth/me`);
            setUser(response.data);
        } catch {
            // Silent fail
        }
    };

    // Roles this user already holds that the UI may offer in the role switcher
    const heldRoles = (user?.roles || []).filter((r) => SWITCHABLE_ROLES.includes(r));

    const value = {
        user,
        token,
        loading,
        isAuthenticated: !!user,
        isMerchant: user?.active_role === 'merchant',
        isProvider: user?.active_role === 'provider',
        isDriver: user?.active_role === 'driver',
        isBasic: user?.active_role === 'basic',
        heldRoles,
        login,
        register,
        logout,
        switchRole,
        refreshUser,
    };

    return (
        <AuthContext.Provider value={value}>
            {children}
        </AuthContext.Provider>
    );
};
