import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import axios from 'axios';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const AuthContext = createContext(null);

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

    const setAuthHeader = useCallback((authToken) => {
        if (authToken) {
            axios.defaults.headers.common['Authorization'] = `Bearer ${authToken}`;
        } else {
            delete axios.defaults.headers.common['Authorization'];
        }
    }, []);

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
        const response = await axios.post(`${API}/auth/login`, { email, password });
        const { access_token, user: userData } = response.data;
        
        localStorage.setItem('strapq_token', access_token);
        setToken(access_token);
        setAuthHeader(access_token);
        setUser(userData);
        
        return userData;
    };

    const register = async (userData) => {
        const response = await axios.post(`${API}/auth/register`, userData);
        const { access_token, user: newUser, dva_setup_deferred } = response.data;
        
        localStorage.setItem('strapq_token', access_token);
        setToken(access_token);
        setAuthHeader(access_token);
        setUser(newUser);
        
        return { ...newUser, dva_setup_deferred };
    };

    const logout = () => {
        localStorage.removeItem('strapq_token');
        setToken(null);
        setUser(null);
        setAuthHeader(null);
    };

    const switchRole = async (targetRole) => {
        // If targetRole is provided, switch to it; otherwise toggle merchant↔provider (backward compat)
        const newRole = targetRole || (user?.active_role === 'merchant' ? 'provider' : 'merchant');
        const response = await axios.post(`${API}/auth/switch-role`, { role: newRole });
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

    const value = {
        user,
        token,
        loading,
        isAuthenticated: !!user,
        isMerchant: user?.active_role === 'merchant',
        isProvider: user?.active_role === 'provider',
        isDriver: user?.active_role === 'driver',
        isBasic: user?.active_role === 'basic',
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
