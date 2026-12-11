// strapQ driver API client. Every endpoint the app uses lives here (same routes as the web driver app).
import axios from 'axios';
import { API_BASE_URL } from '../config';
import { getToken, clearToken } from './tokenStorage';
import { emit, AUTH_EXPIRED } from './events';

const client = axios.create({
  baseURL: API_BASE_URL, // `${origin}/api` — paths below are relative to /api
  timeout: 20000,
  headers: { 'Content-Type': 'application/json' },
});

// Attach the bearer token (also works inside the background location task, which has no React state).
client.interceptors.request.use(async (config) => {
  const token = await getToken();
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// 401 on an authenticated call => session is gone: clear the token and tell the app to log out.
client.interceptors.response.use(
  (response) => response,
  async (error) => {
    const status = error?.response?.status;
    const url = error?.config?.url || '';
    const sentToken = Boolean(error?.config?.headers?.Authorization);
    if (status === 401 && sentToken && !url.includes('/auth/login')) {
      await clearToken();
      emit(AUTH_EXPIRED);
    }
    return Promise.reject(error);
  }
);

const data = (p) => p.then((r) => r.data);

const api = {
  // ── Auth ──
  login: (email, password) => data(client.post('/auth/login', { email, password })),
  getMe: () => data(client.get('/auth/me')),
  switchRole: (role) => data(client.post('/auth/switch-role', { role })),

  // ── Config (require_delivery_code, features, vehicles) ──
  getPublicConfig: () => data(client.get('/config/public')),

  // ── Availability ──
  getAvailability: () => data(client.get('/driver/availability')),
  /** mode: 'available' | 'new_trip' | 'offline'; coords required unless offline */
  setAvailability: (mode, coords) => {
    const body = { mode };
    if (mode !== 'offline' && coords) {
      body.lat = coords.lat;
      body.lng = coords.lng;
    }
    return data(client.post('/driver/availability', body));
  },
  getPreferences: () => data(client.get('/driver/preferences')),
  updatePreferences: (maxActiveOrders) =>
    data(client.put('/driver/preferences', { max_active_orders: maxActiveOrders })),

  // ── Location: the ONE GPS endpoint (matching position + trail on every active order) ──
  postLocation: ({ lat, lng, speed, heading }) => {
    const body = { lat, lng };
    if (speed != null && Number.isFinite(speed) && speed >= 0) body.speed = speed;
    if (heading != null && Number.isFinite(heading) && heading >= 0) body.heading = heading;
    return data(client.post('/driver/location', body));
  },

  // ── Offers ──
  getPendingJobs: () => data(client.get('/driver/pending-jobs')),
  /** upfrontPercent > 0 → sent to the sender to agree ({status: 'awaiting_sender'}), else claimed ({status: 'accepted'}) */
  acceptJob: (orderId, upfrontPercent = 0) =>
    data(client.post(`/driver/jobs/${orderId}/accept`, { upfront_percent: upfrontPercent || 0 })),
  rejectJob: (orderId, reason) => data(client.post(`/driver/jobs/${orderId}/reject`, { reason: reason || null })),

  // ── Negotiation (mirrors web JobNegotiation) ──
  negotiate: (orderId, price, upfrontPercent) =>
    data(client.post(`/orders/${orderId}/negotiate`, upfrontPercent == null ? { price } : { price, upfront_percent: upfrontPercent })),
  acceptNegotiation: (orderId, negotiationId) =>
    data(client.post(`/orders/${orderId}/negotiate/${negotiationId}/accept`)),
  declineNegotiation: (orderId, negotiationId) =>
    data(client.post(`/orders/${orderId}/negotiate/${negotiationId}/decline`)),

  // ── Accepted jobs ──
  getDriverJobs: () => data(client.get('/driver/jobs')), // { jobs, stats }
  getDriverStats: () => data(client.get('/driver/stats')),

  // ── Handover ──
  getHandover: (orderId) => data(client.get(`/orders/${orderId}/handover`)),
  // Live order view (sender contact, recipient, payment method, chat state) + order chat
  getLiveOrder: (orderId) => data(client.get(`/orders/${orderId}/live`)),
  getChat: (orderId, since) => data(client.get(`/orders/${orderId}/chat`, { params: since ? { since } : {} })),
  sendChat: (orderId, message) => data(client.post(`/orders/${orderId}/chat`, { message })),
  declarePickup: (orderId, itemCount) => data(client.post(`/orders/${orderId}/pickup`, { item_count: itemCount })),
  deliverWithCode: (orderId, code) => data(client.post(`/orders/${orderId}/deliver`, { code })),
  releaseJob: (orderId, reason) => data(client.post(`/driver/jobs/${orderId}/release`, { reason: reason || null })),
  // Legacy status update — only valid while REQUIRE_DELIVERY_CODE is off
  updateOrderStatus: (orderId, status) =>
    data(client.put(`/orders/${orderId}/status`, null, { params: { new_status: status } })),

  // ── Push ──
  registerPushDevice: (token, platform) => data(client.post('/push/register-device', { token, platform })),

  // ── Delivery Requests ("Later" deliveries senders posted; same API as web) ──
  /** params: pickup_city, pickup_state, delivery_state, vehicle_type → { recommended, all, driver_city, can_offer } */
  getBoard: (params) => data(client.get('/driver/board', { params })),
  boardOffer: (orderId, price, upfrontPercent = 0) =>
    data(client.post(`/driver/board/${orderId}/offer`, { price, upfront_percent: upfrontPercent || 0 })),
  // Driver confirms the sender paid the agreed upfront amount
  confirmUpfront: (orderId) => data(client.post(`/orders/${orderId}/upfront-received`)),

  // ── Return trips (any vehicle) ──
  getMyReturnTrips: () => data(client.get('/driver/return-trips')), // { eligible, reason, cargo_options, trips }
  postReturnTrip: (body) => data(client.post('/driver/return-trips', body)),
  closeReturnTrip: (tripId) => data(client.post(`/driver/return-trips/${tripId}/close`)),
};

export default api;
