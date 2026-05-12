import pytest
import requests
import uuid
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestAuth:
    def test_register_new_user(self, api_client):
        ts = str(uuid.uuid4())[:8]
        payload = {
            "email": f"register_{ts}@strapq.com",
            "password": "testpass123",
            "full_name": f"Register Test {ts}",
            "phone": "08012345678"
        }
        response = api_client.post(f"{BASE_URL}/api/auth/register", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["user"]["email"] == payload["email"]
        assert data["user"]["active_role"] == "merchant"

    def test_register_duplicate_email(self, api_client, registered_user):
        """Registering with same email should fail"""
        creds = registered_user["credentials"]
        response = api_client.post(f"{BASE_URL}/api/auth/register", json=creds)
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"].lower()

    def test_login_success(self, api_client, registered_user):
        creds = registered_user["credentials"]
        response = api_client.post(f"{BASE_URL}/api/auth/login", json={
            "email": creds["email"],
            "password": creds["password"]
        })
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["user"]["email"] == creds["email"]

    def test_login_invalid_credentials(self, api_client):
        response = api_client.post(f"{BASE_URL}/api/auth/login", json={
            "email": "nonexistent@test.com",
            "password": "wrongpassword"
        })
        assert response.status_code == 401

    def test_get_me_authenticated(self, authenticated_client, registered_user):
        response = authenticated_client.get(f"{BASE_URL}/api/auth/me")
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == registered_user["credentials"]["email"]
        assert data["active_role"] == "merchant"

    def test_get_me_unauthenticated(self, api_client):
        response = api_client.get(f"{BASE_URL}/api/auth/me")
        assert response.status_code == 401

    def test_switch_role(self, authenticated_client):
        # Switch to provider
        response = authenticated_client.post(f"{BASE_URL}/api/auth/switch-role", json={"role": "provider"})
        assert response.status_code == 200
        data = response.json()
        assert data["active_role"] == "provider"

        # Switch back to merchant
        response2 = authenticated_client.post(f"{BASE_URL}/api/auth/switch-role", json={"role": "merchant"})
        assert response2.status_code == 200
        assert response2.json()["active_role"] == "merchant"
