import pytest
import requests
import uuid
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestAPIKeys:
    def test_create_api_key(self, authenticated_client):
        payload = {"name": f"TEST_Key_{uuid.uuid4().hex[:6]}", "platform": "shopify"}
        response = authenticated_client.post(f"{BASE_URL}/api/api-keys", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == payload["name"]
        assert data["platform"] == "shopify"
        assert data["key"].startswith("stq_live_")
        assert data["is_active"] == True
        assert data["trusted_partners_only"] == False
        assert "id" in data

        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/api-keys/{data['id']}")

    def test_get_api_keys(self, authenticated_client):
        # Create first
        payload = {"name": f"TEST_GetKey_{uuid.uuid4().hex[:6]}", "platform": "woocommerce"}
        create_resp = authenticated_client.post(f"{BASE_URL}/api/api-keys", json=payload)
        key_id = create_resp.json()["id"]

        response = authenticated_client.get(f"{BASE_URL}/api/api-keys")
        assert response.status_code == 200
        keys = response.json()
        assert isinstance(keys, list)
        key_ids = [k["id"] for k in keys]
        assert key_id in key_ids

        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/api-keys/{key_id}")

    def test_toggle_trusted_partners(self, authenticated_client):
        payload = {"name": f"TEST_TrustedKey_{uuid.uuid4().hex[:6]}", "platform": "custom"}
        create_resp = authenticated_client.post(f"{BASE_URL}/api/api-keys", json=payload)
        key_id = create_resp.json()["id"]

        # Toggle to true
        response = authenticated_client.put(f"{BASE_URL}/api/api-keys/{key_id}/toggle-trusted")
        assert response.status_code == 200
        assert response.json()["trusted_partners_only"] == True

        # Toggle back to false
        response2 = authenticated_client.put(f"{BASE_URL}/api/api-keys/{key_id}/toggle-trusted")
        assert response2.status_code == 200
        assert response2.json()["trusted_partners_only"] == False

        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/api-keys/{key_id}")

    def test_delete_api_key(self, authenticated_client):
        payload = {"name": f"TEST_DeleteKey_{uuid.uuid4().hex[:6]}", "platform": "shopify"}
        create_resp = authenticated_client.post(f"{BASE_URL}/api/api-keys", json=payload)
        key_id = create_resp.json()["id"]

        delete_resp = authenticated_client.delete(f"{BASE_URL}/api/api-keys/{key_id}")
        assert delete_resp.status_code == 200

        # Verify deleted (key should not appear in list)
        keys_resp = authenticated_client.get(f"{BASE_URL}/api/api-keys")
        key_ids = [k["id"] for k in keys_resp.json()]
        assert key_id not in key_ids

    def test_api_key_isolation_between_users(self, api_client, registered_user, authenticated_client):
        """API keys should only be visible to their owner"""
        # Create key as user1
        payload = {"name": f"TEST_IsolKey_{uuid.uuid4().hex[:6]}", "platform": "shopify"}
        create_resp = authenticated_client.post(f"{BASE_URL}/api/api-keys", json=payload)
        key_id = create_resp.json()["id"]

        # Register user2
        ts = uuid.uuid4().hex[:6]
        user2_data = {
            "email": f"user2_{ts}@strapq.com",
            "password": "testpass123",
            "full_name": f"User2 {ts}",
            "phone": "08012345678"
        }
        reg_resp = api_client.post(f"{BASE_URL}/api/auth/register", json=user2_data)
        user2_token = reg_resp.json()["access_token"]
        user2_client = requests.Session()
        user2_client.headers.update({
            "Content-Type": "application/json",
            "Authorization": f"Bearer {user2_token}"
        })

        # User2 should not see user1's keys
        keys_resp = user2_client.get(f"{BASE_URL}/api/api-keys")
        key_ids = [k["id"] for k in keys_resp.json()]
        assert key_id not in key_ids

        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/api-keys/{key_id}")


class TestSmartPrompts:
    def test_get_prompts_merchant(self, authenticated_client):
        response = authenticated_client.get(f"{BASE_URL}/api/prompts")
        assert response.status_code == 200
        data = response.json()
        assert "prompts" in data
        assert "role" in data
        assert data["role"] == "merchant"
        assert isinstance(data["prompts"], list)

    def test_get_prompts_provider(self, authenticated_client):
        # Switch to provider
        authenticated_client.put(f"{BASE_URL}/api/auth/switch-role")
        
        response = authenticated_client.get(f"{BASE_URL}/api/prompts")
        assert response.status_code == 200
        data = response.json()
        assert data["role"] == "provider"

        # Switch back
        authenticated_client.put(f"{BASE_URL}/api/auth/switch-role")


class TestDashboardStats:
    def test_merchant_stats(self, authenticated_client):
        response = authenticated_client.get(f"{BASE_URL}/api/stats/merchant")
        assert response.status_code == 200
        data = response.json()
        assert "total_orders" in data
        assert "pending_orders" in data
        assert "in_transit" in data
        assert "total_spent" in data

    def test_provider_stats(self, authenticated_client):
        # Switch to provider mode
        authenticated_client.put(f"{BASE_URL}/api/auth/switch-role")
        
        response = authenticated_client.get(f"{BASE_URL}/api/stats/provider")
        assert response.status_code == 200
        data = response.json()
        assert "total_assets" in data
        assert "active_assets" in data
        assert "completed_jobs" in data
        assert "total_earnings" in data

        # Switch back
        authenticated_client.put(f"{BASE_URL}/api/auth/switch-role")
