# strapQ Logistics OS - Product Requirements Document

## Original Problem Statement
Build a logistics Operating System platform called strapQ that enables businesses or asset owners to digitize their assets (warehouses, dark stores, minivans, trucks, bikes, drones) which can be visible to businesses/MSMEs to access logistics seamlessly.

## User Personas
1. **Merchant (Business User)**: MSMEs who need to move/store goods
2. **Provider (Asset Owner)**: Owners of trucks, warehouses, bikes who want to earn
3. **Logistics Business**: B2B logistics companies offering services to e-commerce platforms
4. **Hybrid User**: Businesses that both ship and own assets

## Core Requirements
- Fluid Role Interface with Context Switcher
- E-Commerce API Integration with automated routing
- Storage Slot Converter Engine with 85% buffer and 4-quadrant categorization
- Trust Tier System (KYC, Insurance, Ratings)
- Real-time Asset Visibility
- Web Push Notifications
- Native Mobile App for Drivers
- Wallet system for business delivery cost management

## Architecture
- **Frontend**: React 19 + Tailwind CSS + Shadcn/UI
- **Backend**: FastAPI + SQLAlchemy (async)
- **Database**: Supabase PostgreSQL
- **Maps**: OpenStreetMap + Leaflet (react-leaflet)
- **Auth**: JWT-based authentication
- **Push**: Web Push API with VAPID keys
- **Mobile**: React Native with Expo
- **Theme**: Blue (#0952b5)

## What's Been Implemented (as of March 2026)

### Backend (FastAPI + PostgreSQL) - COMPLETE
- [x] User registration/login with JWT
- [x] Role switching (merchant/provider/logistics)
- [x] Asset CRUD with storage slot calculation (85% buffer)
- [x] Order/Booking management with quadrant filtering
- [x] 4-Quadrant Storage Slot Reference API
- [x] Heuristic Matcher algorithm with quadrant filtering
- [x] API Key management for e-commerce
- [x] Smart prompts generation
- [x] Dashboard stats (merchant/provider)
- [x] Order tracking by code
- [x] Adaptive polling for location tracking
- [x] Paystack payment integration
- [x] Web Push notifications (VAPID keys)
- [x] Mobile device push token registration
- [x] Order assignment with notifications
- [x] Driver jobs endpoint
- [x] Logistics partner registration & connections
- [x] E-commerce routing API (/api/external/quote, /api/external/order)
- [x] Wallet system with top-up via Paystack

### Frontend (React) - COMPLETE
- [x] Landing page with blue theme (#0952b5)
- [x] New strapQ logo implementation
- [x] Auth pages (login/register)
- [x] Dashboard with role-based views
- [x] Context switcher (merchant/provider toggle)
- [x] Asset management page
- [x] Order creation flow with 4-quadrant categorization
- [x] Storage slot booking with dynamic reference
- [x] API Keys management
- [x] Asset Map with OpenStreetMap
- [x] Order tracking page with adaptive polling
- [x] Smart prompts display
- [x] Driver App (web-based, mobile responsive)
- [x] Payment flow with Paystack
- [x] Push notification UI (banner + bell icon)
- [x] Wallet page for businesses

### Storage Converter Engine - COMPLETE
The 85% buffer rule and 4-quadrant categorization:

**Slot Calculation:**
- Total Volume = Length × Width × Height (m³)
- Raw Slots = Total Volume / 0.1m³
- Available Slots = Raw Slots × 0.85 (85% buffer)

**4-Quadrant System:**
| Quadrant | Category | Type | Reference |
|----------|----------|------|-----------|
| Q1 | Agricultural | Non-Perishable | 1 Slot = 2 × 50kg Bags |
| Q2 | Agricultural | Perishable | 1 Slot = 3 Plastic Crates |
| Q3 | Non-Agricultural | Non-Perishable | 1 Slot = 1 Large Carton |
| Q4 | Non-Agricultural | Perishable | 1 Slot = 2 Medium Cartons |

### Smart Recommendations - COMPLETE (March 2026)
- [x] Storage recommendations based on 4-quadrant matching
- [x] Proximity scoring (same city > same state > other)
- [x] Availability scoring (high > medium)
- [x] Trusted partner bonus scoring
- [x] Price competitiveness scoring
- [x] Match score calculation (0-100%)
- [x] Match reasons display (top 3)
- [x] Quick selection to proceed with booking
- [x] Real-time recommendations refresh on slot change
- [x] Transport recommendations endpoint (pickup city based)

### E-Commerce Routing Logic - COMPLETE
- [x] Logistics partner coverage zones (city-based)
- [x] Pricing models (static flat rate / dynamic distance-based)
- [x] Partner connection requests
- [x] Automated routing with coverage filter
- [x] Price fetch from connected partners
- [x] Routing priority (cheapest_first / preferred_sequence)
- [x] Delivery cost bearer (business wallet / customer checkout)
- [x] Wallet balance deduction for business-paid deliveries

### Mobile App (React Native) - Structure Complete
- [x] LoginScreen - User authentication
- [x] JobsScreen - Job listing with pull-to-refresh
- [x] JobDetailScreen - Job details with location tracking
- [x] EarningsScreen - Earnings and stats display
- [x] SettingsScreen - User profile and app settings
- [x] useAuth hook - Authentication state management
- [x] useBackgroundLocation hook - GPS tracking (no Google Maps)
- [x] API service - Backend communication
- **Note**: Requires Expo CLI (`npx expo start`) to run

## Database Schema (PostgreSQL)

### Core Tables
- `users` - User accounts with roles, wallet balance, ratings
- `assets` - Logistics assets with slot calculations
- `orders` - Orders with quadrant categorization
- `api_keys` - E-commerce integration keys with routing settings
- `payments` - Payment records for orders and wallet top-ups
- `wallet_transactions` - Wallet transaction history

### New Tables for Routing
- `logistics_partners` - B2B logistics service providers
- `partner_connections` - Business-to-partner connections
- `storage_bookings` - Individual slot booking records

## API Endpoints

### Auth
- POST `/api/auth/register` - User registration
- POST `/api/auth/login` - User login
- GET `/api/auth/me` - Get current user
- POST `/api/auth/switch-role` - Switch user role

### Assets
- GET/POST `/api/assets` - List/Create assets
- GET/PUT/DELETE `/api/assets/{id}` - Asset CRUD

### Orders
- GET/POST `/api/orders` - List/Create orders
- POST `/api/orders/match` - Find matching assets (with quadrant filter)
- PUT `/api/orders/{id}/status` - Update order status
- PUT `/api/orders/{id}/assign` - Assign asset to order

### Storage Slots
- GET `/api/slots/reference` - Get slot reference for quadrant

### E-Commerce Integration
- POST `/api/external/quote` - Get delivery quote (for checkout)
- POST `/api/external/order` - Create order from e-commerce

### Logistics Partners
- POST `/api/logistics-partners` - Register as logistics partner
- GET `/api/logistics-partners` - List partners
- POST `/api/logistics-partners/{id}/connect` - Connect to partner
- PUT `/api/logistics-partners/connections/{id}` - Approve/reject connection

### Wallet
- GET `/api/wallet` - Get wallet balance and transactions
- POST `/api/wallet/topup` - Initiate wallet top-up
- GET `/api/wallet/verify/{reference}` - Verify top-up payment

## Business Model
- Transaction Commission: 2% deliveries, 5% storage
- Trusted Partner Premium: Monthly fee for priority listing
- SaaS Fee: $2-5/month/vehicle for fleet management

## Prioritized Backlog

### P1 (Next Sprint)
- [ ] QR code handshake verification for pickup/delivery
- [ ] Driver rating system post-delivery
- [ ] Job acceptance/rejection flow

### P2 (Future)
- [ ] PostGIS for advanced spatial queries
- [ ] Route optimization
- [ ] Analytics dashboard
- [ ] Bulk order import for businesses

### P3 (Nice to Have)
- [ ] AI-powered demand forecasting
- [ ] Insurance marketplace integration
- [ ] SaaS subscription billing

## Test Accounts
- Email: test_blue_1778567266@example.com
- Password: password123

## Technical Notes
- Database: Supabase PostgreSQL (Transaction Pooler on port 6543)
- Theme color: #0952b5 (Blue)
- Logo: /public/strapq-logo.png
- VAPID keys configured for push notifications
- Adaptive polling intervals based on distance (90s to 1200000s)
