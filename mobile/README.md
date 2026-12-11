# strapQ Driver (Expo)

The native driver app for strapQ. It runs the full Phase-1 driver loop against the **same backend endpoints as the
web driver app** (`frontend/src/pages/DriverAppPage.js`):

| Tab | What it does | Endpoints |
| --- | --- | --- |
| **Home** | Go Available / Ready for New Trip / Go Offline, city, matchability issues (with "Complete on web"), orders-at-once, live-location status | `GET/POST /api/driver/availability`, `GET/PUT /api/driver/preferences` |
| **Offers** (badge) | Live offers with payout, distance, ETA, vehicle. Accept, reject with a reason, negotiate the price | `GET /api/driver/pending-jobs` (every 15 s while available + app open, and when a push arrives), `POST /api/driver/jobs/{id}/accept`, `POST /api/driver/jobs/{id}/reject`, `POST /api/orders/{id}/negotiate[/{nid}/accept\|decline]` |
| **Requests** | Delivery Requests: "Later" deliveries senders posted. Recommended when you are in the pickup or destination city and your vehicle fits; countdown until each request closes; area + landmark only (full address after you get the job); items as quantity + unit. Send an offer (max 5 drivers per request), counter up to 2 times | `GET /api/driver/board`, `POST /api/driver/board/{id}/offer`, negotiation endpoints |
| **Return Trips** (from Requests) | Any vehicle: post corridor availability (e.g. Lagos to Kano), cargo you accept, date/time, optional price; close a trip | `GET/POST /api/driver/return-trips`, `POST /api/driver/return-trips/{id}/close` |
| **Jobs → Job detail** | Pickup count → vendor confirmation → recipient code. Release before pickup. Legacy no-code shortcuts only when `require_delivery_code` is off | `GET /api/driver/jobs`, `GET /api/orders/{id}/handover`, `POST /api/orders/{id}/pickup`, `POST /api/orders/{id}/deliver`, `POST /api/driver/jobs/{id}/release`, `PUT /api/orders/{id}/status` (legacy) |
| **Earnings** | Net payout per job (`driver_payout` = fee − 2% commission), completion rate, rating, wallet + "Top up on web" | `GET /api/driver/stats`, `GET /api/driver/jobs`, `GET /api/auth/me` |
| **Settings** | Verification status, onboarding, vehicle, location/notification permissions, sign out | `GET /api/auth/me` |

Sign-in uses `POST /api/auth/login`. Accounts without the `driver` role get "This app is for strapQ drivers. Sign up
as a driver on the web.". Drivers whose `active_role` is something else get switched with `POST /api/auth/switch-role`.
Any 401 signs the driver out everywhere.

### Location
`POST /api/driver/location` with `{lat, lng, speed?, heading?}` is the **only** location endpoint. It refreshes the
driver's position for matching and adds a point to the trail of every active order. It is driven by the app-level
`LocationProvider` (`src/hooks/useLocationTracking.js`), not by any one screen:

- **Foreground:** a GPS watcher plus a 60 s heartbeat while the driver is available **or** carrying a job. Posts are
  throttled to one every 30 s.
- **Background:** an `expo-task-manager` task (`src/services/locationTask.js`, about every 45 s, Android foreground-service
  notification) runs only while carrying an active job. The app explains why first, then asks for "Allow all the time".
- Foreground and background share one throttle, so they never post twice. Tracking stops when the driver goes offline
  with no active jobs, and on sign-out.

## Environment variables

| Variable | Required | Example | Used for |
| --- | --- | --- | --- |
| `EXPO_PUBLIC_API_URL` | yes | `https://api.strapq.com` | Backend origin, with or without a trailing `/api`. Must be `https://` for production builds. |
| `EXPO_PUBLIC_WEB_URL` | recommended | `https://strapq.com` | "Complete on web" links: `/driver/onboarding`, `/verification`, `/wallet`. Falls back to the API origin. |
| `EXPO_PUBLIC_EAS_PROJECT_ID` | for push + EAS | `a1b2c3d4-…` | `getExpoPushTokenAsync({ projectId })` and EAS builds. Push registration is skipped (with a warning) when this is missing. |
| `GOOGLE_SERVICES_JSON` | optional | path | Where `google-services.json` is (default `./google-services.json`). Only added to the config when the file exists. |

For local development, copy `.env.example` to `.env`. For EAS builds, the values come from the profile `env` blocks in
`eas.json` (override them there or with EAS environment variables/secrets).

## Run locally

```bash
cd mobile
npm install            # or: npx expo install  (keeps native module versions aligned with SDK 50)
cp .env.example .env   # then edit the URLs
npx expo start         # press a (Android) / i (iOS), or scan the QR code with a dev build
```

- **Android emulator:** use `http://10.0.2.2:8001` for the backend.
- **Physical phone:** use your computer's LAN IP, for example `http://192.168.1.20:8001`.
- **Expo Go** works for the core screens. Background location and remote push on Android need a **development build**
  (`eas build --profile development`), because Expo Go can't run them.

## EAS builds

```bash
npm install -g eas-cli
eas login
eas init                      # creates the project. Put the id in EXPO_PUBLIC_EAS_PROJECT_ID (eas.json env or EAS env vars)
eas build --profile development --platform android   # dev client APK, debug, cleartext http allowed
eas build --profile preview --platform android       # internal APK against staging
eas build --profile production --platform all        # store builds (AAB / IPA), https enforced
eas submit --profile production
```

| Profile | Distribution | API | Notes |
| --- | --- | --- | --- |
| `development` | internal (APK / iOS simulator) | `http://10.0.2.2:8001` | Dev client. Change the URL for a physical device. |
| `preview` | internal APK | `https://staging-api.strapq.com` | QA builds |
| `production` | store (AAB / IPA) | `https://api.strapq.com` | `app.config.js` fails the build if the API URL isn't https. `autoIncrement` versionCode/buildNumber (remote). |

Config lives in `app.config.js`. There is no `app.json`. Icons and the splash screen are in `assets/` (placeholders made
by `scripts/generate_assets.py`; replace them with designed artwork before a store release).

## Push notifications

1. Set `EXPO_PUBLIC_EAS_PROJECT_ID`. Without it the app skips push registration and keeps working.
2. **Android (FCM):** create a Firebase project with package `com.strapq.driver` and download `google-services.json`:
   - local/prebuild: put it at `mobile/google-services.json` (it's git-ignored), **or**
   - EAS: upload it as a *file* environment variable named `GOOGLE_SERVICES_JSON`
     (`eas env:create --name GOOGLE_SERVICES_JSON --type file --value ./google-services.json`).

   Then upload the FCM V1 service-account key: `eas credentials` → Android → Push Notifications.
3. **iOS:** `eas credentials` → iOS → Push Notifications (APNs key). EAS can create it for you.
4. After login, the app requests notification permission, gets an Expo push token and calls
   `POST /api/push/register-device` with `{token, platform}`. The backend sends Expo pushes on Android channel `default`
   (the app creates it). A notification with `data.url` starting with `/driver` opens the **Offers** tab. Any push that
   arrives while the app is open refreshes offers and jobs.

## Project layout

```
App.js                         providers + navigation + push bridge
app.config.js / eas.json       build config
src/config.js                  API/web URL normalisation, EAS project id, web deep links
src/services/api.js            every backend call (axios, bearer token, 401 -> global logout)
src/services/tokenStorage.js   SecureStore (AsyncStorage on web / legacy migration)
src/services/events.js         tiny event emitter (auth expired)
src/services/locationTask.js   background task + throttled POST /api/driver/location
src/services/push.js           Expo push registration + notification routing
src/hooks/useAuth.js           session, driver-role check, switch-role
src/hooks/useDriver.js         shared driver data (config, availability, offers, jobs, prefs)
src/hooks/useLocationTracking.js  app-level LocationProvider
src/components/                ui kit, IssuesList, JobNegotiation, CapacityStepper
src/screens/                   Login, Home, Offers, Requests, ReturnTrips, Jobs, JobDetail, Earnings, Settings
```
