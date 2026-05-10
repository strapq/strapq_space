import pytest
import requests
import uuid
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestPushNotifications:
    def test_get_push_config_returns_vapid_key(self, api_client):
        """Push config endpoint returns valid VAPID key"""
        response = api_client.get(f"{BASE_URL}/api/push/config")
        assert response.status_code == 200
        data = response.json()
        assert "vapid_public_key" in data
        assert "enabled" in data
        assert data["enabled"] is True
        assert len(data["vapid_public_key"]) > 20  # VAPID keys are long

    def test_push_subscribe_requires_auth(self, api_client):
        """Subscribe endpoint requires authentication"""
        subscription_data = {
            "subscription": {
                "endpoint": "https://test.push.endpoint/test",
                "keys": {"p256dh": "test_key", "auth": "test_auth"}
            }
        }
        response = api_client.post(f"{BASE_URL}/api/push/subscribe", json=subscription_data)
        assert response.status_code == 401

    def test_push_subscribe_with_auth(self, authenticated_client):
        """Subscribe endpoint accepts and stores subscriptions"""
        ts = str(uuid.uuid4())[:8]
        subscription_data = {
            "subscription": {
                "endpoint": f"https://test.push.endpoint/{ts}",
                "keys": {"p256dh": f"test_p256dh_{ts}", "auth": f"test_auth_{ts}"}
            }
        }
        response = authenticated_client.post(f"{BASE_URL}/api/push/subscribe", json=subscription_data)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "Subscribed" in data["message"]

    def test_push_unsubscribe_with_auth(self, authenticated_client):
        """Unsubscribe endpoint removes subscription"""
        ts = str(uuid.uuid4())[:8]
        endpoint = f"https://test.push.endpoint/unsub_{ts}"
        
        # First subscribe
        subscription_data = {
            "subscription": {
                "endpoint": endpoint,
                "keys": {"p256dh": f"test_p256dh_{ts}", "auth": f"test_auth_{ts}"}
            }
        }
        sub_response = authenticated_client.post(f"{BASE_URL}/api/push/subscribe", json=subscription_data)
        assert sub_response.status_code == 200
        
        # Then unsubscribe
        unsub_response = authenticated_client.post(f"{BASE_URL}/api/push/unsubscribe", json={"endpoint": endpoint})
        assert unsub_response.status_code == 200
        data = unsub_response.json()
        assert data["success"] is True

    def test_push_send_requires_auth(self, api_client):
        """Send push endpoint requires authentication"""
        send_data = {
            "title": "Test Notification",
            "body": "This is a test"
        }
        response = api_client.post(f"{BASE_URL}/api/push/send", json=send_data)
        assert response.status_code == 401


class TestDriverJobs:
    def test_driver_jobs_requires_auth(self, api_client):
        """Driver jobs endpoint requires authentication"""
        response = api_client.get(f"{BASE_URL}/api/driver/jobs")
        assert response.status_code == 401

    def test_driver_jobs_returns_empty_for_new_user(self, authenticated_client):
        """Driver jobs returns empty list for user with no assets"""
        response = authenticated_client.get(f"{BASE_URL}/api/driver/jobs")
        assert response.status_code == 200
        data = response.json()
        assert "jobs" in data
        assert "stats" in data
        assert isinstance(data["jobs"], list)
        assert data["stats"]["total"] == 0

    def test_driver_jobs_with_asset_and_order(self, authenticated_client):
        """Driver jobs returns jobs when user has assets assigned to orders"""
        # Create an asset first
        asset_data = {
            "name": f"Test Truck {uuid.uuid4().hex[:6]}",
            "asset_type": "truck",
            "location": {
                "address": "123 Test St",
                "city": "Lagos",
                "state": "Lagos",
                "lat": 6.5244,
                "lng": 3.3792
            },
            "capacity": {
                "total_volume": 50,
                "available_volume": 50,
                "total_weight": 5000,
                "available_weight": 5000
            },
            "price_per_km": 100
        }
        asset_resp = authenticated_client.post(f"{BASE_URL}/api/assets", json=asset_data)
        assert asset_resp.status_code == 200
        asset_id = asset_resp.json()["id"]
        
        # Create an order
        order_data = {
            "order_type": "delivery",
            "items": [{"name": "Test Goods", "quantity": 50, "unit": "kg", "requires_refrigeration": False}],
            "pickup_location": {"address": "123 Pickup", "city": "Lagos", "state": "Lagos", "lat": 6.5, "lng": 3.3},
            "delivery_location": {"address": "456 Delivery", "city": "Abuja", "state": "FCT", "lat": 9.0, "lng": 7.4}
        }
        order_resp = authenticated_client.post(f"{BASE_URL}/api/orders", json=order_data)
        assert order_resp.status_code == 200
        order_id = order_resp.json()["id"]
        
        # Assign order to asset
        assign_resp = authenticated_client.put(f"{BASE_URL}/api/orders/{order_id}/assign?asset_id={asset_id}")
        assert assign_resp.status_code == 200
        
        # Now check driver jobs
        jobs_resp = authenticated_client.get(f"{BASE_URL}/api/driver/jobs")
        assert jobs_resp.status_code == 200
        data = jobs_resp.json()
        assert data["stats"]["total"] >= 1
        
        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/assets/{asset_id}")


class TestOrderAssignment:
    def test_assign_order_to_asset(self, authenticated_client):
        """Order assignment endpoint works with notification trigger"""
        # Create an asset
        asset_data = {
            "name": f"Assign Test Truck {uuid.uuid4().hex[:6]}",
            "asset_type": "truck",
            "location": {"address": "Test", "city": "Lagos", "state": "Lagos", "lat": 6.5, "lng": 3.3},
            "capacity": {"total_volume": 50, "available_volume": 50, "total_weight": 5000, "available_weight": 5000},
            "price_per_km": 100
        }
        asset_resp = authenticated_client.post(f"{BASE_URL}/api/assets", json=asset_data)
        assert asset_resp.status_code == 200
        asset_id = asset_resp.json()["id"]
        
        # Create an order
        order_data = {
            "order_type": "delivery",
            "items": [{"name": "Goods", "quantity": 10, "unit": "kg", "requires_refrigeration": False}],
            "pickup_location": {"address": "A", "city": "Lagos", "state": "Lagos", "lat": 6.5, "lng": 3.3},
            "delivery_location": {"address": "B", "city": "Abuja", "state": "FCT", "lat": 9.0, "lng": 7.4}
        }
        order_resp = authenticated_client.post(f"{BASE_URL}/api/orders", json=order_data)
        assert order_resp.status_code == 200
        order_id = order_resp.json()["id"]
        
        # Assign order
        assign_resp = authenticated_client.put(f"{BASE_URL}/api/orders/{order_id}/assign?asset_id={asset_id}")
        assert assign_resp.status_code == 200
        data = assign_resp.json()
        assert data["status"] == "matched"
        assert data["asset_id"] == asset_id
        
        # Verify order status changed
        order_check = authenticated_client.get(f"{BASE_URL}/api/orders/{order_id}")
        assert order_check.status_code == 200
        assert order_check.json()["status"] == "matched"
        
        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/assets/{asset_id}")

    def test_update_order_status(self, authenticated_client):
        """Order status update endpoint works"""
        # Create order
        order_data = {
            "order_type": "delivery",
            "items": [{"name": "Goods", "quantity": 10, "unit": "kg", "requires_refrigeration": False}],
            "pickup_location": {"address": "A", "city": "Lagos", "state": "Lagos", "lat": 6.5, "lng": 3.3},
            "delivery_location": {"address": "B", "city": "Abuja", "state": "FCT", "lat": 9.0, "lng": 7.4}
        }
        order_resp = authenticated_client.post(f"{BASE_URL}/api/orders", json=order_data)
        assert order_resp.status_code == 200
        order_id = order_resp.json()["id"]
        
        # Update status (merchant can update their own order)
        status_resp = authenticated_client.put(f"{BASE_URL}/api/orders/{order_id}/status?new_status=cancelled")
        assert status_resp.status_code == 200
        assert status_resp.json()["status"] == "cancelled"
        
        # Verify
        order_check = authenticated_client.get(f"{BASE_URL}/api/orders/{order_id}")
        assert order_check.json()["status"] == "cancelled"
