# strapQ — Deployment guide (lean MVP / Phase 1)

| Piece | Where | Config |
|---|---|---|
| API (FastAPI) | **Render** (Docker, Frankfurt) — or Cloud Run with the same image | [`render.yaml`](../render.yaml), [`backend/Dockerfile`](../backend/Dockerfile), [`backend/.env.example`](../backend/.env.example) |
| Web app (React) | **Vercel** | [`frontend/vercel.json`](../frontend/vercel.json), [`frontend/.env.example`](../frontend/.env.example) |
| Database | **Supabase** Postgres (schema via Alembic) | `DATABASE_URL`, `MIGRATIONS_DATABASE_URL` |
| Files | **Cloudflare R2**: public bucket (CDN) + private bucket (KYC/PII) | `R2_*` |
| Email | **ZeptoMail** | `ZEPTOMAIL_*` |
| Payments / wallets | **Paystack** (card top-up, Dedicated Virtual Accounts, transfers) | `PAYSTACK_*` |
| Driver app | Expo / EAS | [`mobile/.env.example`](../mobile/.env.example) |

Local development uses SQLite (`DATABASE_URL=sqlite:///./strapq.db`) and local file storage — no cloud accounts needed.

---

## 1. Supabase (database)

1. Create a project in an **EU region** (`eu-central-1` Frankfurt or `eu-west-2` London) — same side of the world as the Render region, so each query is a few ms rather than ~150 ms.
2. Settings → Database → Connection string:
   - **Transaction pooler (port 6543)** → `DATABASE_URL` (the app). The app already disables asyncpg statement caching and uses unique prepared-statement names, which the pooler requires.
   - **Session pooler / direct (port 5432)** → `MIGRATIONS_DATABASE_URL` (optional; if unset, Alembic rewrites `:6543` to `:5432` automatically).
   - `postgres://`, `postgresql://` and `postgresql+asyncpg://` are all accepted; SSL is forced for `*.supabase.co` / `*.pooler.supabase.com`.
3. Enable **Point-in-Time Recovery** (Pro plan) or at least daily backups before taking real money.
4. Do **not** expose the database through Supabase's auto REST API: the app doesn't use it. Turn off "Data API" or keep RLS enabled with no policies.

Migrations: `alembic upgrade head` (Render runs it as the `preDeployCommand`). Never use `create_all` in production — the app skips it when `ENVIRONMENT=production`.

### Moving from the test project to production

Keep the test project for staging; create a **new** Supabase project for production (don't reuse test data).

1. **Create the prod project** (EU region, strong DB password — store it in your password manager).
2. **Copy two connection strings** (Project → Connect):
   - Transaction pooler, port **6543** → `DATABASE_URL`
   - Session pooler, port **5432** → `MIGRATIONS_DATABASE_URL`
3. **Put them in Render** (strapq-api → Environment). Never in `backend/.env` or git. The app reads Render's values; `backend/.env` stays on SQLite for local dev.
4. **Create the tables:** deploy. Render runs `alembic upgrade head` before the new version goes live (preDeployCommand).
5. **Create the super admin** — Render → strapq-api → **Shell**:
   ```bash
   python manage_admin.py bootstrap-super you@strapq.com
   # asks for full name, phone and a password (typed twice, hidden) if the account doesn't exist yet
   ```
   It prints the database host first (password masked) so you can confirm you're on prod.

**Alternative — run steps 4–5 from your own computer** (PowerShell, from `backend/`). Shell variables override `backend/.env` for that window only:
```powershell
$env:DATABASE_URL = "postgresql://postgres.<PROD_REF>:<PASSWORD>@aws-0-eu-central-1.pooler.supabase.com:6543/postgres"
$env:MIGRATIONS_DATABASE_URL = "postgresql://postgres.<PROD_REF>:<PASSWORD>@aws-0-eu-central-1.pooler.supabase.com:5432/postgres"
python -m alembic upgrade head
python manage_admin.py bootstrap-super you@strapq.com
Remove-Item Env:DATABASE_URL, Env:MIGRATIONS_DATABASE_URL     # back to local SQLite
```
Tip: run `alembic upgrade head` against the **test** project first — if it succeeds there on an empty schema, prod will too.

## 2. Cloudflare R2 (files and KYC documents)

| Bucket | Contents | Access |
|---|---|---|
| `strapq-private` | NIN slips, licences, CAC documents, selfies, certifications (PII) | **No public access, ever.** The API returns 10-minute presigned URLs (`PRIVATE_URL_TTL_SECONDS`) only to the owner or an admin. Admin views are written to the audit log. |
| `strapq-public` | Logos, vehicle photos, storage photos, item photos | Public through a **custom domain** (e.g. `cdn.strapq.com`) = Cloudflare CDN. Objects are written with `Cache-Control: public, max-age=31536000, immutable` (keys are unique), so they're served from the edge nearest the user (Lagos/Abuja PoPs). |

Steps:
1. Create both buckets. On the public bucket: Settings → Custom Domains → connect `cdn.strapq.com` (don't use the rate-limited `r2.dev` URL in production). Leave the private bucket with public access **disabled**.
2. Create an R2 API token with **Object Read & Write** limited to these two buckets → `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`. `R2_ACCOUNT_ID` is on the R2 overview page.
3. CORS on **both** buckets (browsers upload directly with presigned PUT URLs):
   ```json
   [{"AllowedOrigins": ["https://strapq.com", "https://www.strapq.com"],
     "AllowedMethods": ["GET", "PUT", "HEAD"], "AllowedHeaders": ["*"], "MaxAgeSeconds": 3600}]
   ```
4. Sensitive identifiers typed into forms (NIN, licence number, bank account number) are additionally **encrypted in the database** with `FIELD_ENCRYPTION_KEY` (Fernet) and masked in API responses.

## 3. Paystack

1. Use **live** keys in production: `PAYSTACK_SECRET_KEY`, `PAYSTACK_PUBLIC_KEY` (frontend: `REACT_APP_PAYSTACK_PUBLIC_KEY`).
2. Settings → API Keys & Webhooks → Webhook URL: `https://<api-domain>/api/webhooks/paystack`. Signatures are verified with the secret key (HMAC SHA-512). The webhook credits wallets for card top-ups and **DVA bank transfers** (`charge.success` with `dedicated_nuban`) and settles withdrawals (`transfer.*`).
3. **Dedicated Virtual Accounts** must be enabled on your Paystack business (contact Paystack support; requires a registered business). `PAYSTACK_DVA_BANK` = `wema-bank` or `titan-paystack` (`test-bank` in test mode).
4. Wallet endpoints: `GET /api/wallet`, `POST /api/wallet/dva` (create/retry account number), `POST /api/wallet/topup`, `GET /api/wallet/verify/{ref}`, `GET /api/wallet/banks`, `POST /api/wallet/bank-details`, `POST /api/wallet/withdraw`.

## 4. ZeptoMail

1. Add and verify the sending domain (SPF + DKIM records in Cloudflare DNS).
2. Mail Agent → SMTP/API → copy the **Send Mail token** → `ZEPTOMAIL_TOKEN` (with or without the `Zoho-enczapikey ` prefix — the code adds it if missing).
3. `ZEPTOMAIL_FROM_EMAIL` must be on the verified domain.

## 5. Secrets you generate yourself

```bash
# JWT signing key (rotating it logs everyone out)
python -c "import secrets; print(secrets.token_urlsafe(64))"
# Field-encryption key — STORE A COPY IN YOUR PASSWORD MANAGER. Losing it makes encrypted KYC fields unreadable.
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# Scheduler secret (render.yaml generates one automatically)
python -c "import secrets; print(secrets.token_urlsafe(32))"
# Web push keys
npx web-push generate-vapid-keys
```

## 6. Render (API)

1. New → **Blueprint** → select the repo. Render reads [`render.yaml`](../render.yaml) and creates:
   - `strapq-api` — Docker web service, health check `/api/health`, `alembic upgrade head` before every deploy.
   - `strapq-dispatch-cycle` — cron, every minute, `POST /api/scheduler/dispatch-cycle` with `X-Scheduler-Secret` (expires unanswered driver offers and re-offers open jobs).
2. Fill in every `sync: false` value (see [`backend/.env.example`](../backend/.env.example) for what each one is). Set `API_BASE` on the cron to the API's public URL.
   Tick them off in `backend/production.env` (gitignored tracker with every variable and its production value; web: `frontend/production.env`, mobile: `mobile/production.env`).
3. Custom domain: `api.strapq.com` → set `API_PUBLIC_URL` to it, and add the web origin(s) to `CORS_ORIGINS`.
4. The app **refuses to start** with `ENVIRONMENT=production` if `SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, `PAYSTACK_SECRET_KEY` or the R2 settings are missing. In production, localhost origins are never added to CORS.

**Cloud Run instead of Render:** build the same image (`docker build -t strapq-api ./backend`), deploy with `--region europe-west1`, set the same env vars (secrets via Secret Manager), run migrations as a Cloud Run Job (`alembic upgrade head`), and create a Cloud Scheduler job that POSTs to `/api/scheduler/dispatch-cycle` every minute with the `X-Scheduler-Secret` header.

## 7. Vercel (web app)

1. Import the repo → **Root Directory: `frontend`**. Framework preset: Create React App ([`vercel.json`](../frontend/vercel.json) sets install/build/output, SPA rewrites, long-cache headers for `/static/*` and security headers).
2. Environment variables (Production): `REACT_APP_BACKEND_URL=https://api.strapq.com`, `REACT_APP_PAYSTACK_PUBLIC_KEY=pk_live_…`. These are baked in at build time — **redeploy** after changing them.
3. Domains: `strapq.com` (+ `www`). Make sure the same origins are in the API's `CORS_ORIGINS` and `FRONTEND_URL`.

## 8. Super admin and admin team

The strapQ admin console (`/admin`) is not linked anywhere in the app. There is exactly **one super admin**, created once from a shell with the production env vars:

```bash
python manage_admin.py bootstrap-super you@strapq.com     # creates the account (asks name, phone, password) or promotes it; refuses if a super admin exists
python manage_admin.py list                               # admins, super admin flagged
python manage_admin.py transfer-super new-owner@strapq.com   # hand the seat over (old owner stays a normal admin)
python manage_admin.py set-password you@strapq.com        # new password without email (e.g. before ZeptoMail is set up)
# Render: Shell tab on strapq-api   ·   Docker: docker run --env-file .env strapq-api python manage_admin.py …
```

**Step by step — first super admin**

1. Deploy the API once so migrations have run on the production database.
2. Render → `strapq-api` → **Shell**, then run (it prompts for full name, phone and the password twice; the password is hidden while typing):
   ```bash
   python manage_admin.py bootstrap-super owner@example.com
   ```
   No prompts (e.g. no TTY): put the values in front of the command so they exist only for that run:
   ```bash
   STRAPQ_ADMIN_NAME="First Last" STRAPQ_ADMIN_PHONE="080XXXXXXXX" STRAPQ_ADMIN_PASSWORD='********' python manage_admin.py bootstrap-super owner@example.com
   ```
   From your PC instead (PowerShell, in `backend/`, venv active) — point it at the PRODUCTION database first; the command prints the DB host so you can check:
   ```powershell
   $env:DATABASE_URL = "postgresql://postgres.PRODREF:PASSWORD@aws-0-REGION.pooler.supabase.com:6543/postgres"
   python manage_admin.py bootstrap-super owner@example.com
   Remove-Item Env:DATABASE_URL
   ```
3. Sign in on the web app with that email and password, open `/admin`.
4. Change the password any time: **Profile → Change password** (admins need 10+ characters with letters and digits), or from the shell `python manage_admin.py set-password owner@example.com`.

Then sign in and open `https://strapq.com/admin`. The super admin adds and removes other admins under **Admin team** (`/admin/admins`); those admins can review verifications and storage listings, work the **Issue desk** and read the **Activity log**, but can't manage admins. Every admin action (including viewing KYC documents) is written to the activity log with the admin's email and IP.

## 9. Launch flags (Phase 1)

| Flag | Phase 1 value | Meaning |
|---|---|---|
| `REQUIRE_BUSINESS_VERIFICATION` | `true` | Businesses (and all API/bulk orders) must pass KYC before dispatching. Individuals are exempt. |
| `STORAGE_LISTINGS_ENABLED` | `true` | Storage owners can list space; listings appear only after admin approval. |
| `STORAGE_RENTER_FEE_RATE` | `0.03` | strapQ's 3% fee, paid by the renter on top of rent. |
| `PROVIDERS_ENABLED`, `STORAGE_ENABLED`, `FLEET_ENABLED`, `IOT_ENABLED` | `false` | Phase 2: logistics companies, warehouse booking flow, fleet management, telematics. |
| `WHATSAPP_ENABLED` | `false` | `#toggle` — turn on only when WhatsApp notification sending is implemented. |
| `REQUIRE_DELIVERY_CODE` | your call | `true` = recipient's 6-digit code required to complete delivery. |

Flags are environment variables: change them in Render, and the service restarts.

## 10. Data protection (NDPA 2023) checklist

- [ ] KYC files only in the private R2 bucket; no public access; presigned URLs ≤ 10 min.
- [ ] `FIELD_ENCRYPTION_KEY` set, backed up offline, and never committed.
- [ ] Supabase backups/PITR on; database password rotated after setup; Data API off.
- [ ] Admin access to KYC documents is logged (Admin → Activity log) — review it periodically.
- [ ] Privacy policy published (what's collected, why, retention, contact for deletion requests).
- [ ] Only people who need it are admins (super admin → Admin team); exactly one super admin.

## 11. Release checklist

1. `cd backend && python -m pytest tests -q` (unit tests; the live-HTTP tests need a running server) and `python tests/smoke_phase1.py`.
2. `cd frontend && CI=true npm run build`.
3. Merge to `main` → Render runs migrations then deploys; Vercel builds the web app.
4. Check `https://api.strapq.com/api/health`, sign up as an individual and as a business, submit KYC, approve it at `/admin`, create an order, accept it from the driver app, and complete it.
5. In Paystack test mode, check a card top-up and a DVA transfer credit the wallet (webhook) before switching to live keys.
