# strapQ Logistics OS - Product Requirements Document

## Original Problem Statement
Build a logistics Operating System platform called strapQ that enables businesses or asset owners to digitize their assets (warehouses, dark stores, minivans, trucks, bikes, drones) which can be visible to businesses/MSMEs to access logistics seamlessly.

## User Personas
1. **Merchant (Business User)**: MSMEs who need to move/store goods
2. **Provider (Asset Owner)**: Owners of trucks, warehouses, bikes who want to earn
3. **Hybrid User**: Businesses that both ship and own assets

## Core Requirements
- Fluid Role Interface with Context Switcher
- E-Commerce API Integration
- Heuristic Matching Algorithm
- Trust Tier System (KYC, Insurance, Ratings)
- Real-time Asset Visibility
- Web Push Notifications
- Native Mobile App for Drivers

## Architecture
- **Frontend**: React 19 + Tailwind CSS + Shadcn/UI
- **Backend**: FastAPI + Motor (async MongoDB)
- **Database**: MongoDB
- **Maps**: OpenStreetMap + Leaflet (react-leaflet)
- **Auth**: JWT-based authentication
- **Push**: Web Push API with VAPID keys
- **Mobile**: React Native with Expo

## What's Been Implemented

### Backend (FastAPI) - COMPLETE
- [x] User registration/login with JWT
- [x] Role switching (merchant/provider)
- [x] Asset CRUD (warehouse, cold_storage, dark_store, truck, minivan, bike, drone, tanker)
- [x] Order/Booking management
- [x] Heuristic Matcher algorithm
- [x] API Key management for e-commerce
- [x] Smart prompts generation
- [x] Dashboard stats (merchant/provider)
- [x] Order tracking by code
- [x] Adaptive polling for location tracking
- [x] Paystack payment integration
- [x] Web Push notifications (VAPID keys, subscribe/unsubscribe)
- [x] Mobile device push token registration
- [x] Order assignment with notifications
- [x] Driver jobs endpoint

### Frontend (React) - COMPLETE
- [x] Landing page with features/pricing
- [x] Auth pages (login/register)
- [x] Dashboard with role-based views
- [x] Context switcher (merchant/provider toggle)
- [x] Asset management page
- [x] Order creation flow (3 steps)
- [x] API Keys management
- [x] Asset Map with OpenStreetMap
- [x] Order tracking page with adaptive polling
- [x] Smart prompts display
- [x] Driver App (web-based, mobile responsive)
- [x] Payment flow with Paystack
- [x] Push notification UI (banner + bell icon)
- [x] usePushNotifications hook integration

### Mobile App (React Native) - COMPLETE
- [x] LoginScreen - User authentication
- [x] JobsScreen - Job listing with pull-to-refresh
- [x] JobDetailScreen - Job details with location tracking
- [x] EarningsScreen - Earnings and stats display
- [x] SettingsScreen - User profile and app settings
- [x] useAuth hook - Authentication state management
- [x] useBackgroundLocation hook - GPS tracking (foreground + background)
- [x] API service - Backend communication
- [x] Bottom tab navigation
- [x] Expo push notification setup

## Prioritized Backlog

### P1 (High Priority) - NEXT
- [ ] E-commerce Integration (Shopify/WooCommerce webhooks)
- [ ] Job acceptance/rejection flow for drivers
- [ ] Driver rating system

### P2 (Medium Priority)
- [ ] Full PostGIS-based heuristic matcher
- [ ] QR code handshake verification
- [ ] Fleet management SaaS features
- [ ] Analytics dashboard
- [ ] Bulk order import

### P3 (Nice to Have)
- [ ] AI-powered demand forecasting
- [ ] Route optimization
- [ ] Fuel cost calculator
- [ ] Insurance marketplace integration
- [ ] SaaS & Premium fee billing

## Business Model
- Transaction Commission: 2% deliveries, 5% storage
- Trusted Partner Premium: Monthly fee for priority listing
- SaaS Fee: $2-5/month/vehicle for fleet management

## Technical Notes

### Push Notifications
- VAPID keys configured in backend/.env
- Web Push via pywebpush library
- Service worker at /public/sw.js
- Mobile push via Expo notifications

### Location Tracking
- Adaptive polling intervals based on distance:
  - < 1km: 90 seconds
  - ≤ 10km: 900 seconds (15 min)
  - ≤ 100km: 9000 seconds (2.5 hrs)
  - ≤ 500km: 120000 seconds (33 hrs)
  - > 500km: 1200000 seconds (333 hrs)
- Mobile app uses expo-location for background tracking
- No Google Maps API (uses device GPS only)

### Mobile App
- Location: /app/mobile/
- Stack: React Native + Expo
- Requires Expo CLI to run: `npx expo start`
- API URL configured in /app/mobile/src/services/api.js
