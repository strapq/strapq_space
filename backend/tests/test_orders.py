import pytest
import requests
import uuid
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

SAMPLE_ORDER = {
    "order_type": "delivery",
    "items": [
        {"name": "Test Goods", "quantity": 50, "unit": "kg", "requires_refrigeration": False}
    ],
    "pickup_location": {
        "address": "123 Pickup Street",
        "city": "Lagos",
        "state": "Lagos",
        "lat": 6.5244,
        "lng": 3.3792
    },
    "delivery_location": {
        "address": "456 Delivery Ave",
        "city": "Abuja",
        "state": "FCT",
        "lat": 9.082,
        "lng": 7.491
    }
}


class TestOrders:
    def test_create_delivery_order(self, authenticated_client):
        order_data = {**SAMPLE_ORDER}
        response = authenticated_client.post(f"{BASE_URL}/api/orders", json=order_data)
        assert response.status_code == 200
        data = response.json()
        assert data["order_type"] == "delivery"
        assert data["status"] == "pending"
        assert "tracking_code" in data
        assert data["tracking_code"].startswith("STQ-")
        assert data["total_price"] > 0

    def test_create_storage_order(self, authenticated_client):
        order_data = {
            "order_type": "storage",
            "items": [{"name": "Rice", "quantity": 100, "unit": "bags", "requires_refrigeration": False}],
            "pickup_location": {
                "address": "Storage Location",
                "city": "Lagos",
                "state": "Lagos",
                "lat": 6.5,
                "lng": 3.3
            },
            "storage_duration_days": 7
        }
        response = authenticated_client.post(f"{BASE_URL}/api/orders", json=order_data)
        assert response.status_code == 200
        data = response.json()
        assert data["order_type"] == "storage"
        assert data["total_price"] > 0

    def test_get_orders(self, authenticated_client):
        # Create an order first
        create_resp = authenticated_client.post(f"{BASE_URL}/api/orders", json=SAMPLE_ORDER)
        assert create_resp.status_code == 200
        tracking_code = create_resp.json()["tracking_code"]

        response = authenticated_client.get(f"{BASE_URL}/api/orders")
        assert response.status_code == 200
        orders = response.json()
        assert isinstance(orders, list)
        tracking_codes = [o["tracking_code"] for o in orders]
        assert tracking_code in tracking_codes

    def test_get_order_by_id(self, authenticated_client):
        create_resp = authenticated_client.post(f"{BASE_URL}/api/orders", json=SAMPLE_ORDER)
        order_id = create_resp.json()["id"]

        response = authenticated_client.get(f"{BASE_URL}/api/orders/{order_id}")
        assert response.status_code == 200
        assert response.json()["id"] == order_id

    def test_track_order_by_code(self, api_client, authenticated_client):
        """Track order without auth using tracking code"""
        create_resp = authenticated_client.post(f"{BASE_URL}/api/orders", json=SAMPLE_ORDER)
        tracking_code = create_resp.json()["tracking_code"]

        response = api_client.get(f"{BASE_URL}/api/orders/track/{tracking_code}")
        assert response.status_code == 200
        data = response.json()
        assert data["tracking_code"] == tracking_code
        assert data["status"] == "pending"
        assert data["order_type"] == "delivery"

    def test_track_nonexistent_order(self, api_client):
        response = api_client.get(f"{BASE_URL}/api/orders/track/STQ-INVALID99")
        assert response.status_code == 404

    def test_filter_orders_by_status(self, authenticated_client):
        # Create an order
        authenticated_client.post(f"{BASE_URL}/api/orders", json=SAMPLE_ORDER)
        
        response = authenticated_client.get(f"{BASE_URL}/api/orders?status=pending")
        assert response.status_code == 200
        orders = response.json()
        for order in orders:
            assert order["status"] == "pending"


class TestHeuristicMatcher:
    def test_match_delivery_order(self, authenticated_client):
        """Match should return results (may be empty if no assets exist)"""
        order_data = {**SAMPLE_ORDER}
        response = authenticated_client.post(f"{BASE_URL}/api/match", json=order_data)
        assert response.status_code == 200
        data = response.json()
        assert "matches" in data
        assert "total_found" in data
        assert "query_params" in data
        assert isinstance(data["matches"], list)

    def test_match_returns_query_params(self, authenticated_client):
        order_data = {**SAMPLE_ORDER}
        response = authenticated_client.post(f"{BASE_URL}/api/match", json=order_data)
        assert response.status_code == 200
        params = response.json()["query_params"]
        assert params["order_type"] == "delivery"
        assert params["pickup_city"] == "Lagos"
        assert params["total_weight"] == 50  # 50 kg

    def test_match_bundled_order(self, authenticated_client):
        order_data = {
            "order_type": "bundled",
            "items": [{"name": "Electronics", "quantity": 10, "unit": "units", "requires_refrigeration": False}],
            "pickup_location": {"address": "", "city": "Lagos", "state": "Lagos", "lat": 6.5, "lng": 3.3},
            "delivery_location": {"address": "", "city": "Lagos", "state": "Lagos", "lat": 6.5, "lng": 3.3},
            "storage_duration_days": 3
        }
        response = authenticated_client.post(f"{BASE_URL}/api/match", json=order_data)
        assert response.status_code == 200
        data = response.json()
        assert "matches" in data
