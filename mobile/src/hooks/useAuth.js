import React, { createContext, useContext, useState, useEffect } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import api from '../services/api';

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
  const [token, setToken] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadStoredAuth();
  }, []);

  const loadStoredAuth = async () => {
    try {
      const storedToken = await AsyncStorage.getItem('strapq_token');
      if (storedToken) {
        setToken(storedToken);
        api.setAuthToken(storedToken);
        
        // Fetch user data
        const userData = await api.getMe();
        setUser(userData);
      }
    } catch (error) {
      console.error('Auth load error:', error);
      await AsyncStorage.removeItem('strapq_token');
    } finally {
      setLoading(false);
    }
  };

  const login = async (email, password) => {
    const response = await api.login(email, password);
    const { access_token, user: userData } = response;
    
    await AsyncStorage.setItem('strapq_token', access_token);
    setToken(access_token);
    api.setAuthToken(access_token);
    setUser(userData);
    
    return userData;
  };

  const logout = async () => {
    await AsyncStorage.removeItem('strapq_token');
    setToken(null);
    setUser(null);
    api.setAuthToken(null);
  };

  const value = {
    user,
    token,
    loading,
    isAuthenticated: !!user,
    login,
    logout,
  };

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
};
