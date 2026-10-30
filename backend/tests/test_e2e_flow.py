"""
strapQ E2E Flow Test — Register → Login → Profile → WhatsApp → Wallet → Orders
Tests against a running backend at http://localhost:8001
"""
import httpx
import json
import sys
import uuid
import asyncio

BASE = "http://localhost:8001/api"

# Test credentials
TEST_EMAIL = f"test_{uuid.uuid4().hex[:6]}@strapq.com"
TEST_PASSWORD = "TestPass123!"
TEST_PHONE = "+2348012345678"
TEST_NAME = "strapQ Test User"

class TestResults:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.results = []
    
    def ok(self, name, detail=""):
        self.passed += 1
        self.results.append(("PASS", name, detail))
        print(f"  ✅ {name}{' — ' + detail if detail else ''}")
    
    def fail(self, name, detail=""):
        self.failed += 1
        self.results.append(("FAIL", name, detail))
        print(f"  ❌ {name}{' — ' + detail if detail else ''}")
    
    def check(self, condition, name, detail=""):
        if condition:
            self.ok(name, detail)
        else:
            self.fail(name, detail)
        return condition

    def summary(self):
        total = self.passed + self.failed
        print(f"\n{'='*60}")
        print(f"  Results: {self.passed}/{total} passed, {self.failed} failed")
        print(f"{'='*60}")
        return self.failed == 0

# Expected fields that must be in every UserResponse
REQUIRED_USER_FIELDS = {
    "id", "email", "full_name", "phone", "business_name",
    "roles", "active_role", "trust_tier", "kyc_verified",
    "rating", "wallet_balance",
    # These were missing from login/me before the fix:
    "dva_bank_name", "dva_account_number", "dva_account_name",
    "wallet_type", "current_debt", "debt_blocked",
    "verification_status", "whatsapp_number", "notification_preference",
}


async def run_tests():
    t = TestResults()
    token = None
    
    async with httpx.AsyncClient(timeout=15.0) as client:
        
        # ═══════════════════════════════════════════
        # 1. REGISTER
        # ═══════════════════════════════════════════
        print("\n📝 1. REGISTER")
        try:
            resp = await client.post(f"{BASE}/auth/register", json={
                "email": TEST_EMAIL,
                "password": TEST_PASSWORD,
                "full_name": TEST_NAME,
                "phone": TEST_PHONE,
                "business_name": "Test Business Ltd",
                "intended_role": "merchant"
            })
            t.check(resp.status_code == 200, "Register returns 200", f"Got {resp.status_code}")
            
            data = resp.json()
            t.check("access_token" in data, "Register returns access_token")
            t.check("user" in data, "Register returns user object")
            
            if "user" in data:
                user = data["user"]
                missing = REQUIRED_USER_FIELDS - set(user.keys())
                t.check(len(missing) == 0, "Register user has ALL required fields",
                       f"Missing: {missing}" if missing else f"All {len(REQUIRED_USER_FIELDS)} fields present")
                t.check(user.get("active_role") == "merchant", "Register role = merchant")
                t.check(user.get("wallet_balance") == 0, "Register wallet = 0")
                t.check(user.get("verification_status") == "pending", "Register verification = pending")
            
            token = data.get("access_token")
        except Exception as e:
            t.fail("Register endpoint", str(e))
        
        if not token:
            print("\n⛔ Cannot continue without token. Aborting.")
            t.summary()
            return False
        
        headers = {"Authorization": f"Bearer {token}"}
        
        # ═══════════════════════════════════════════
        # 2. LOGIN (re-login with credentials)
        # ═══════════════════════════════════════════
        print("\n🔐 2. LOGIN")
        try:
            resp = await client.post(f"{BASE}/auth/login", json={
                "email": TEST_EMAIL,
                "password": TEST_PASSWORD
            })
            t.check(resp.status_code == 200, "Login returns 200", f"Got {resp.status_code}")
            
            data = resp.json()
            t.check("access_token" in data, "Login returns access_token")
            
            if "user" in data:
                user = data["user"]
                missing = REQUIRED_USER_FIELDS - set(user.keys())
                t.check(len(missing) == 0, "Login user has ALL required fields",
                       f"Missing: {missing}" if missing else f"All {len(REQUIRED_USER_FIELDS)} fields present")
                t.check(user.get("email") == TEST_EMAIL, "Login email matches")
                t.check(user.get("wallet_type") is not None, "Login returns wallet_type")
                t.check("verification_status" in user, "Login returns verification_status")
                t.check("whatsapp_number" in user, "Login returns whatsapp_number field")
                t.check("notification_preference" in user, "Login returns notification_preference")
            
            token = data.get("access_token", token)
            headers = {"Authorization": f"Bearer {token}"}
        except Exception as e:
            t.fail("Login endpoint", str(e))
        
        # ═══════════════════════════════════════════
        # 3. AUTH/ME (token verification)
        # ═══════════════════════════════════════════
        print("\n👤 3. AUTH/ME")
        try:
            resp = await client.get(f"{BASE}/auth/me", headers=headers)
            t.check(resp.status_code == 200, "/auth/me returns 200", f"Got {resp.status_code}")
            
            user = resp.json()
            missing = REQUIRED_USER_FIELDS - set(user.keys())
            t.check(len(missing) == 0, "/auth/me has ALL required fields",
                   f"Missing: {missing}" if missing else f"All {len(REQUIRED_USER_FIELDS)} fields present")
            t.check(user.get("email") == TEST_EMAIL, "/auth/me email matches")
        except Exception as e:
            t.fail("/auth/me endpoint", str(e))
        
        # ═══════════════════════════════════════════
        # 4. PROFILE UPDATE (WhatsApp number)
        # ═══════════════════════════════════════════
        print("\n📱 4. PROFILE UPDATE (WhatsApp)")
        try:
            resp = await client.put(f"{BASE}/user/profile", headers=headers, json={
                "whatsapp_number": "+2349087654321",
                "notification_preference": "push_and_whatsapp"
            })
            t.check(resp.status_code == 200, "Profile update returns 200", f"Got {resp.status_code}")
            
            data = resp.json()
            t.check(data.get("whatsapp_number") == "+2349087654321", "WhatsApp number saved")
            t.check(data.get("notification_preference") == "push_and_whatsapp", "Notification pref saved")
        except Exception as e:
            t.fail("Profile update", str(e))
        
        # ═══════════════════════════════════════════
        # 5. NOTIFICATION CHANNEL CHECK
        # ═══════════════════════════════════════════
        print("\n🔔 5. NOTIFICATION CHANNEL")
        try:
            resp = await client.get(f"{BASE}/user/notification-channel", headers=headers)
            t.check(resp.status_code == 200, "Notification channel returns 200", f"Got {resp.status_code}")
            
            data = resp.json()
            t.check("primary_channel" in data, "Has primary_channel")
            t.check("available_channels" in data, "Has available_channels")
            t.check(data.get("whatsapp_number") == "+2349087654321", "WhatsApp number reflected")
            # Merchant (non-provider) should get whatsapp as primary
            t.check(data.get("primary_channel") == "whatsapp", "Merchant primary = whatsapp")
        except Exception as e:
            t.fail("Notification channel", str(e))
        
        # ═══════════════════════════════════════════
        # 6. SWITCH ROLE
        # ═══════════════════════════════════════════
        print("\n🔄 6. SWITCH ROLE")
        try:
            resp = await client.post(f"{BASE}/auth/switch-role", headers=headers, json={
                "role": "provider"
            })
            t.check(resp.status_code == 200, "Switch role returns 200", f"Got {resp.status_code}")
            
            user = resp.json()
            missing = REQUIRED_USER_FIELDS - set(user.keys())
            t.check(len(missing) == 0, "Switch-role has ALL required fields",
                   f"Missing: {missing}" if missing else f"All {len(REQUIRED_USER_FIELDS)} fields present")
            t.check(user.get("active_role") == "provider", "Role switched to provider")
            
            # Switch back to merchant
            await client.post(f"{BASE}/auth/switch-role", headers=headers, json={"role": "merchant"})
        except Exception as e:
            t.fail("Switch role", str(e))
        
        # ═══════════════════════════════════════════
        # 7. WALLET INIT (Paystack test)
        # ═══════════════════════════════════════════
        print("\n💰 7. WALLET TOP-UP (Paystack test)")
        try:
            resp = await client.post(f"{BASE}/wallet/topup", headers=headers, json={
                "amount": 5000
            })
            # Should return Paystack authorization URL (test mode)
            if resp.status_code == 200:
                data = resp.json()
                t.check("authorization_url" in data, "Wallet topup returns Paystack URL",
                       data.get("authorization_url", "")[:60] + "...")
                t.check("reference" in data, "Wallet topup returns reference")
            else:
                t.check(False, "Wallet topup returns 200", f"Got {resp.status_code}: {resp.text[:100]}")
        except Exception as e:
            t.fail("Wallet topup", str(e))
        
        # ═══════════════════════════════════════════
        # 8. CREATE ORDER
        # ═══════════════════════════════════════════
        print("\n📦 8. CREATE ORDER")
        try:
            resp = await client.post(f"{BASE}/orders", headers=headers, json={
                "order_type": "delivery",
                "pickup_location": {
                    "address": "123 Test St, Lagos",
                    "city": "Lagos",
                    "state": "Lagos",
                    "lat": 6.5244,
                    "lng": 3.3792
                },
                "delivery_location": {
                    "address": "456 Delivery Ave, Lagos",
                    "city": "Lagos",
                    "state": "Lagos",
                    "lat": 6.4541,
                    "lng": 3.3947
                },
                "items_description": "Test package - 2 cartons",
                "weight_kg": 5.0,
                "vehicle_preference": "bike"
            })
            if resp.status_code == 200:
                data = resp.json()
                t.check("tracking_code" in data, "Order has tracking code", data.get("tracking_code"))
                t.check(data.get("status") == "pending", "Order status = pending")
                t.ok("Order created successfully")
            else:
                t.check(False, "Order creation returns 200", f"Got {resp.status_code}: {resp.text[:200]}")
        except Exception as e:
            t.fail("Order creation", str(e))
        
        # ═══════════════════════════════════════════
        # 9. PASSWORD CHANGE
        # ═══════════════════════════════════════════
        print("\n🔑 9. PASSWORD CHANGE")
        try:
            resp = await client.put(f"{BASE}/user/password", headers=headers, json={
                "current_password": TEST_PASSWORD,
                "new_password": "NewTestPass456!"
            })
            t.check(resp.status_code == 200, "Password change returns 200", f"Got {resp.status_code}")
            
            # Login with new password
            resp2 = await client.post(f"{BASE}/auth/login", json={
                "email": TEST_EMAIL,
                "password": "NewTestPass456!"
            })
            t.check(resp2.status_code == 200, "Login with new password works")
            
            # Old password should fail
            resp3 = await client.post(f"{BASE}/auth/login", json={
                "email": TEST_EMAIL,
                "password": TEST_PASSWORD
            })
            t.check(resp3.status_code == 401, "Old password rejected", f"Got {resp3.status_code}")
        except Exception as e:
            t.fail("Password change", str(e))
    
    return t.summary()


if __name__ == "__main__":
    print("=" * 60)
    print("  strapQ E2E Flow Test")
    print(f"  Backend: {BASE}")
    print("=" * 60)
    
    success = asyncio.run(run_tests())
    sys.exit(0 if success else 1)
