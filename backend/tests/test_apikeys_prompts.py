import pytest
import requests
import uuid
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestAPIKeys:
    def test_create_api_key(self, authenticated_client):
        payload = {
            "name": f"TEST_Key_{uuid.uuid4().hex[:6]}",
            "platform": "shopify",
            "trusted_partners_only": False,
            "routing_priority": "cheapest_first",
            "delivery_cost_bearer": "customer"
        }
        response = authenticated_client.post(f"{BASE_URL}/api/api-keys", json=payload)
        assert response.status_code == 200
        data = response.json()
        # Response contains: id, key, message
        assert "id" in data
        assert "key" in data
        assert data["key"].startswith("stq_")
        assert data["message"] == "API key created"

        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/api-keys/{data['id']}")

    def test_get_api_keys(self, authenticated_client):
        # Create first
        payload = {
            "name": f"TEST_GetKey_{uuid.uuid4().hex[:6]}",
            "platform": "woocommerce",
            "routing_priority": "cheapest_first",
            "delivery_cost_bearer": "customer"
        }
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

    def test_delete_api_key(self, authenticated_client):
        payload = {
            "name": f"TEST_DeleteKey_{uuid.uuid4().hex[:6]}",
            "platform": "shopify",
            "routing_priority": "cheapest_first",
            "delivery_cost_bearer": "customer"
        }
        create_resp = authenticated_client.post(f"{BASE_URL}/api/api-keys", json=payload)
        key_id = create_resp.json()["id"]

        delete_resp = authenticated_client.delete(f"{BASE_URL}/api/api-keys/{key_id}")
        assert delete_resp.status_code == 200

        # Verify deleted (key should not appear in list)
        keys_resp = authenticated_client.get(f"{BASE_URL}/api/api-keys")
        key_ids = [k["id"] for k in keys_resp.json()]
        assert key_id not in key_ids


class TestSmartPrompts:
    def test_get_prompts_merchant(self, authenticated_client):
        response = authenticated_client.get(f"{BASE_URL}/api/prompts")
        assert response.status_code == 200
        data = response.json()
        assert "prompts" in data
        assert isinstance(data["prompts"], list)
        assert len(data["prompts"]) > 0
        # Check prompt structure
        prompt = data["prompts"][0]
        assert "id" in prompt
        assert "text" in prompt
        assert "action" in prompt

    def test_get_prompts_provider(self, authenticated_client):
        # Switch to provider role
        authenticated_client.post(f"{BASE_URL}/api/auth/switch-role", json={"role": "provider"})
        
        response = authenticated_client.get(f"{BASE_URL}/api/prompts")
        assert response.status_code == 200
        data = response.json()
        assert "prompts" in data
        assert isinstance(data["prompts"], list)
