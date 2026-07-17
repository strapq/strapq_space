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
- Price Alerts for storage deals

## Architecture
- **Frontend**: React 19 + Tailwind CSS + Shadcn/UI
- **Backend**: FastAPI + SQLAlchemy (async)
- **Database**: Supabase PostgreSQL
- **Maps**: OpenStreetMap + Leaflet (react-leaflet)
- **Auth**: JWT-based authentication
- **Push**: Web Push API with VAPID keys
- **Mobile**: React Native with Expo
- **Theme**: Blue (#0952b5)

## What's Been Implemented (as of July 2026)

### Slot System - SQUARE METERS (1 Slot = 1m²)
**Baseline:** 1 strapQ Slot = 1 square meter (1m²) of floor space
**Benchmark:** 1 Slot (1m²) safely holds 2 standard 50kg bags of rice tightly stacked

### Comprehensive Slot Matrix

#### Quadrant 1: Agricultural + Non-Perishable
| Item | Slot Value | Reference |
|------|------------|-----------|
| 50kg Bag of Rice | 0.5 slots | 1 Slot (1m²) holds 2 Bags |
| 25L Jerrycan (Palm Oil) | 0.5 slots | 1 Slot (1m²) holds 2 Jerrycans |
| Large Sack of Watermelons/Oranges | 2.5 slots | 2.5 Slots holds 1 Large Sack |

#### Quadrant 2: Agricultural + Perishable
| Item | Slot Value | Reference |
|------|------------|-----------|
| Standard Plastic Crate (Tomatoes) | 0.33 slots | 1 Slot (1m²) holds 3 Crates |

#### Quadrant 3: Non-Agricultural + Non-Perishable
| Item | Slot Value | Reference |
|------|------------|-----------|
| Solar Panel (400W/500W) | 0.2 slots | 1 Slot (1m²) holds 5 Solar Panels |
| Small Inverter & Battery | 0.3 slots | 1 Slot (1m²) holds 3 Small Inverters |
| Small Carton (Laptop, Blender) | 0.3 slots | 1 Slot (1m²) holds 3 Small Cartons |
| Medium Carton | 0.5 slots | 1 Slot (1m²) holds 2 Medium Cartons |
| Large Inverter & Battery | 0.5 slots | 1 Slot (1m²) holds 2 Large Inverters |
| Large Carton (Tiger Gen) | 1.0 slots | 1 Slot (1m²) holds 1 Large Carton |

#### Quadrant 4: Non-Agricultural + Perishable
| Item | Slot Value | Reference |
|------|------------|-----------|
| Medium Skincare/Pharma Carton | 0.5 slots | 1 Slot (1m²) holds 2 Medium Cartons |

### Visual Proxy Fallback (For Unlisted Items)
| Size Comparison | Slot Value | Items per Slot |
|-----------------|------------|----------------|
| Half the size of a rice bag | 0.25 | 4 items |
| Exactly the same size | 0.5 | 2 items |
| Twice as big | 1.0 | 1 item |
| Five times as big | 2.5 | 0.4 items |

### Warehouse Slot Calculation
- **Input**: Length (m) × Width (m) = Floor Area (m²)
- **Raw Slots**: Floor Area in m² (1 slot = 1 sqm)
- **Available Slots**: Raw Slots × 0.85 (85% buffer for aisles, accessibility)

Example: 10m × 8m = 80m² → 80 raw slots → 68 available slots

### Backend (FastAPI + PostgreSQL) - COMPLETE
- [x] User registration/login with JWT
- [x] Role switching (merchant/provider/logistics)
- [x] Asset CRUD with square meter slot calculation
- [x] Order/Booking management with quadrant filtering
- [x] Comprehensive Slot Matrix API (/api/slots/matrix)
- [x] Slot Calculation API (/api/slots/calculate)
- [x] Visual Proxy for unlisted items
- [x] Heuristic Matcher with quadrant filtering
- [x] API Key management for e-commerce
- [x] Dashboard stats (merchant/provider)
- [x] Order tracking with adaptive polling
- [x] Paystack payment integration
- [x] Web Push notifications
- [x] Driver jobs endpoint
- [x] Logistics partner registration & connections
- [x] E-commerce routing API
- [x] Wallet system with top-up
- [x] Price Alerts system (create/toggle/delete/check)
- [x] Smart Recommendations engine

### Frontend (React) - COMPLETE
- [x] Blue theme (#0952b5) implementation
- [x] New strapQ logo
- [x] Auth pages (login/register)
- [x] Dashboard with role-based views
- [x] Context switcher (merchant/provider toggle)
- [x] Storage booking with item matrix selection
- [x] Visual proxy fallback UI
- [x] Dynamic slot calculation display
- [x] Smart Recommendations section
- [x] Asset Map with OpenStreetMap
- [x] Order tracking with adaptive polling
- [x] Driver App (web-based, mobile responsive)
- [x] Payment flow with Paystack
- [x] Push notification UI
- [x] **Carrier Roster Page** - Full UI for managing logistics partners
- [x] **Partner Onboarding Wizard** - 4-step wizard for logistics business registration
- [x] **Price Alerts Page** - Create, view, toggle, and delete price alerts

### E-Commerce Routing Logic - COMPLETE
- [x] Logistics partner coverage zones (city-based)
- [x] Pricing models (static flat rate / dynamic)
- [x] Partner connection requests
- [x] Automated routing with coverage filter
- [x] Routing priority (cheapest_first / preferred_sequence)
- [x] Delivery cost bearer (business wallet / customer)
- [x] Wallet balance management
- [x] **Carrier Roster Page** - Merchants can view, connect, and manage logistics partners
- [x] **Carrier Roster Priority** - Drag to reorder partners for preferred sequence routing
- [x] **API Key Routing Settings** - Configure routing priority and cost bearer per API key

### Price Alerts - COMPLETE
- [x] Create alerts for specific locations/categories
- [x] Set max price threshold per slot
- [x] Toggle alerts on/off
- [x] Automatic checking and notification trigger
- [x] Track trigger count and last triggered time

## API Endpoints

### Carrier Roster (NEW)
- GET `/api/carrier-roster` - Get business's connected partners
- DELETE `/api/carrier-roster/{connection_id}` - Remove partner from roster
- PUT `/api/carrier-roster/{connection_id}/priority` - Reorder partner priority
- PUT `/api/api-keys/{key_id}/settings` - Update routing settings for API key

### Logistics Partners
- GET `/api/logistics-partners` - List available partners
- POST `/api/logistics-partners` - Register as logistics partner
- POST `/api/logistics-partners/{partner_id}/connect` - Request connection
- PUT `/api/logistics-partners/connections/{connection_id}` - Approve/reject connection

### Slot System
- GET `/api/slots/reference` - Get slot reference for quadrant
- GET `/api/slots/matrix` - Get full slot matrix with all items
- POST `/api/slots/calculate` - Calculate slots needed for items

### Price Alerts
- GET `/api/price-alerts` - List user's alerts
- POST `/api/price-alerts` - Create new alert
- DELETE `/api/price-alerts/{id}` - Delete alert
- PUT `/api/price-alerts/{id}/toggle` - Toggle alert status
- POST `/api/price-alerts/check` - Check and trigger matching alerts

### Smart Recommendations
- POST `/api/recommendations/storage` - Get storage recommendations
- GET `/api/recommendations/transport` - Get transport recommendations

## Business Model
- Transaction Commission: 2% deliveries, 5% storage
- Trusted Partner Premium: Monthly fee for priority listing
- SaaS Fee: $2-5/month/vehicle for fleet management

## Prioritized Backlog

### P1 (Next Sprint)
- [x] **QR code handshake verification** - COMPLETE
- [x] **Driver rating system** - COMPLETE
- [x] **Job acceptance/rejection flow** - COMPLETE
- [ ] Business Wallet dedicated page with top-up history

### P2 (Future)
- [ ] PostGIS for spatial queries
- [ ] Route optimization
- [x] **Analytics dashboard** - COMPLETE (integrated into Dashboard)
- [ ] E-commerce webhooks (Shopify/WooCommerce)

## Test Accounts
- Email: test_blue_1778567266@example.com
- Password: password123

## Technical Notes
- Database: Supabase PostgreSQL (Transaction Pooler port 6543)
- Theme: #0952b5 (Blue)
- Logo: /public/strapq-logo.png
- **Slot Unit**: 1 slot = 1 square meter (m²)
- **Warehouse Capacity**: Floor area × 0.85 buffer

## Known Issues
- **CRITICAL**: Supabase database connection failing with "tenant/user not found" error
  - The user's Supabase project may be paused or credentials invalid
  - Resolution: User needs to unpause project in Supabase Dashboard

## Last Updated
- March 2026 - Implemented Analytics Dashboard and QR Handshake Verification
- March 2026 - Implemented Driver Rating System and Job Acceptance Flow
- March 2026 - Added Partner Onboarding Wizard (4-step) and Price Alerts UI
- March 2026 - Added Carrier Roster feature with full UI for managing logistics partners
