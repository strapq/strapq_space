# strapQ Test Credentials

## Test Accounts
- **Email:** test@strapq.com
- **Password:** Test123!

## Notes
- The Supabase database (PostgreSQL) is currently experiencing connection issues
- Error: `tenant/user not found` - This typically occurs when:
  1. The Supabase project is paused (free tier pauses after inactivity)
  2. The database credentials are incorrect
  3. The project has been deleted

## To Fix Database Connection
1. Log into Supabase Dashboard: https://supabase.com/dashboard
2. Select the project: `ugccvsqyscjdsoiltlhy`
3. If paused, click "Restore project"
4. Verify connection string in Settings > Database > Connection string

## Environment Variables
- Backend: `/app/backend/.env`
  - DATABASE_URL: Transaction Pooler connection (port 6543)
