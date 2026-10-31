import axios from 'axios';
import Constants from 'expo-constants';
import AsyncStorage from '@react-native-async-storage/async-storage';

// API base comes from app.json → expo.extra.apiUrl (or EXPO_PUBLIC_API_URL at build time).
// No hard-coded host: a build without a configured URL fails loudly instead of
// silently talking to a stale preview server.
const extra = Constants.expoConfig?.extra || Constants.manifest?.extra || {};
const API_BASE_URL = (process.env.EXPO_PUBLIC_API_URL || extra.apiUrl || '').replace(/\/+$/, '');
if (!API_BASE_URL) {
  console.warn('strapQ: API URL is not configured (set expo.extra.apiUrl in app.json).');
}

class ApiService {
  constructor() {
    this.client = axios.create({
      baseURL: API_BASE_URL,
      timeout: 20000,
      headers: {
        'Content-Type': 'application/json',
      },
    });

    // Background location tasks run without the in-memory auth header; read it from storage.
    this.client.interceptors.request.use(async (config) => {
      if (!config.headers?.Authorization) {
        const token = await AsyncStorage.getItem('strapq_token');
        if (token) config.headers = { ...config.headers, Authorization: `Bearer ${token}` };
      }
      return config;
    });

    // Add response interceptor for error handling
    this.client.interceptors.response.use(
      (response) => response,
      async (error) => {
        if (error.response?.status === 401) {
          // Token expired, clear auth
          await AsyncStorage.removeItem('strapq_token');
        }
        return Promise.reject(error);
      }
    );
  }

  setAuthToken(token) {
    if (token) {
      this.client.defaults.headers.common['Authorization'] = `Bearer ${token}`;
    } else {
      delete this.client.defaults.headers.common['Authorization'];
    }
  }

  // Auth
  async login(email, password) {
    const response = await this.client.post('/auth/login', { email, password });
    return response.data;
  }

  async getMe() {
    const response = await this.client.get('/auth/me');
    return response.data;
  }

  // Public feature flags (REQUIRE_DELIVERY_CODE etc.)
  async getPublicConfig() {
    const response = await this.client.get('/config/public');
    return response.data;
  }

  // Driver Jobs → { jobs, stats }; each job carries a `handover` summary
  async getDriverJobs() {
    const response = await this.client.get('/driver/jobs');
    return response.data;
  }

  // Handover state for one order (viewer role + which step applies)
  async getHandover(orderId) {
    const response = await this.client.get(`/orders/${orderId}/handover`);
    return response.data;
  }

  // Step 1: driver declares the item count at the vendor
  async declarePickup(orderId, itemCount) {
    const response = await this.client.post(`/orders/${orderId}/pickup`, { item_count: itemCount });
    return response.data;
  }

  // Step 2: driver enters the recipient's 6-digit code to complete delivery
  async deliverWithCode(orderId, code) {
    const response = await this.client.post(`/orders/${orderId}/deliver`, { code });
    return response.data;
  }

  // Hand an accepted job back before pickup (replaces driver cancel)
  async releaseJob(orderId, reason) {
    const response = await this.client.post(`/driver/jobs/${orderId}/release`, { reason: reason || null });
    return response.data;
  }

  // Legacy status update — only valid while REQUIRE_DELIVERY_CODE is off
  async updateOrderStatus(orderId, status) {
    const response = await this.client.put(`/orders/${orderId}/status`, null, { params: { new_status: status } });
    return response.data;
  }

  // Live trip location → { distance_km, eta_minutes }
  async updateOrderLocation(orderId, location) {
    const { lat, lng, speed, heading } = location;
    const params = { lat, lng };
    if (speed != null) params.speed = speed;
    if (heading != null) params.heading = heading;
    const response = await this.client.post(`/track/${orderId}/location`, null, { params });
    return response.data;
  }

  // Stats (earnings, jobs, rating, assets)
  async getProviderStats() {
    const response = await this.client.get('/driver/stats');
    return response.data;
  }

  // Push Notifications
  async registerPushToken(token, platform) {
    const response = await this.client.post('/push/register-device', {
      token,
      platform,
    });
    return response.data;
  }
}

export const apiBaseUrl = API_BASE_URL;
const api = new ApiService();
export default api;
