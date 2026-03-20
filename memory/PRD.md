# strapQ Logistics OS - Product Requirements Document

## Original Problem Statement
Build a logistics Operating system platform called strapQ that enables businesses or asset owners to digitize their assets like warehouse, dark stores, minivans, trucks, bikes, drones which can be visible to businesses MSMEs to access logistics seamlessly.

## User Personas
1. **Merchant (Business User)**: MSMEs who need to move/store goods
2. **Provider (Asset Owner)**: Owners of trucks, warehouses, bikes who want to earn
3. **Hybrid User**: Businesses that both ship and own assets

## Core Requirements (Static)
- Fluid Role Interface with Context Switcher
- E-Commerce API Integration
- Heuristic Matching Algorithm
- Trust Tier System (KYC, Insurance, Ratings)
- Real-time Asset Visibility

## Architecture
- **Frontend**: React 19 + Tailwind CSS + Shadcn/UI
- **Backend**: FastAPI + Motor (async MongoDB)
- **Database**: MongoDB
- **Maps**: OpenStreetMap + Leaflet (react-leaflet)
- **Auth**: JWT-based authentication

## What's Been Implemented (March 2026)
### Backend (FastAPI)
- [x] User registration/login with JWT
- [x] Role switching (merchant/provider)
- [x] Asset CRUD (warehouse, cold_storage, dark_store, truck, minivan, bike, drone)
- [x] Order/Booking management
- [x] Heuristic Matcher algorithm
- [x] API Key management for e-commerce
- [x] Smart prompts generation
- [x] Dashboard stats (merchant/provider)
- [x] Order tracking by code

### Frontend (React)
- [x] Landing page with features/pricing
- [x] Auth pages (login/register)
- [x] Dashboard with role-based views
- [x] Context switcher (merchant/provider toggle)
- [x] Asset management page
- [x] Order creation flow (3 steps)
- [x] API Keys management
- [x] Asset Map with OpenStreetMap
- [x] Order tracking page
- [x] Smart prompts display

## Prioritized Backlog
### P0 (Critical - Next Sprint)
- [ ] Real-time tracking with WebSockets
- [ ] QR-code handoff confirmation
- [ ] Email notifications

### P1 (High Priority)
- [ ] Payment integration (Stripe/Paystack)
- [ ] Mobile-responsive PWA
- [ ] Driver/Vehicle live location updates
- [ ] Rating & review system

### P2 (Medium Priority)
- [ ] Fleet management SaaS features
- [ ] Analytics dashboard
- [ ] Bulk order import
- [ ] Webhook notifications to e-commerce

### P3 (Nice to Have)
- [ ] AI-powered demand forecasting
- [ ] Route optimization
- [ ] Fuel cost calculator
- [ ] Insurance marketplace integration

## Business Model
- Transaction Commission: 2% deliveries, 5% storage
- Trusted Partner Premium: Monthly fee for priority listing
- SaaS Fee: $2-5/month/vehicle for fleet management
