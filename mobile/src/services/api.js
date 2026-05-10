import axios from 'axios';
import AsyncStorage from '@react-native-async-storage/async-storage';

// Update this to your actual API URL
const API_BASE_URL = 'https://fluid-fulfillment.preview.emergentagent.com/api';

class ApiService {
  constructor() {
    this.client = axios.create({
      baseURL: API_BASE_URL,
      headers: {
        'Content-Type': 'application/json',
      },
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

  // Driver Jobs
  async getDriverJobs() {
    const response = await this.client.get('/driver/jobs');
    return response.data;
  }

  async getOrderTracking(orderId) {
    const response = await this.client.get(`/orders/${orderId}/tracking`);
    return response.data;
  }

  async updateOrderStatus(orderId, status) {
    const response = await this.client.put(`/orders/${orderId}/status?new_status=${status}`);
    return response.data;
  }

  async updateOrderLocation(orderId, location) {
    const response = await this.client.put(`/orders/${orderId}/location`, location);
    return response.data;
  }

  // Assets
  async getMyAssets() {
    const response = await this.client.get('/assets/my');
    return response.data;
  }

  // Stats
  async getProviderStats() {
    const response = await this.client.get('/stats/provider');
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

const api = new ApiService();
export default api;
