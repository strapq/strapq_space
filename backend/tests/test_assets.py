import pytest
import requests
import uuid
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

SAMPLE_ASSET = {
    "name": f"TEST_Asset_{uuid.uuid4().hex[:6]}",
    "asset_type": "truck",
    "location": {
        "address": "123 Test Street",
        "city": "Lagos",
        "state": "Lagos",
        "lat": 6.5244,
        "lng": 3.3792
    },
    "capacity": {
        "total_volume": 50.0,
        "available_volume": 50.0,
        "total_weight": 1000.0,
        "available_weight": 1000.0
    },
    "price_per_km": 150.0,
    "features": ["gps_tracking"]
}


class TestAssets:
    def test_create_asset(self, authenticated_client):
        asset_data = {**SAMPLE_ASSET, "name": f"TEST_Truck_{uuid.uuid4().hex[:6]}"}
        response = authenticated_client.post(f"{BASE_URL}/api/assets", json=asset_data)
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == asset_data["name"]
        assert data["asset_type"] == "truck"
        assert data["status"] == "available"
        assert "id" in data

        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/assets/{data['id']}")

    def test_create_warehouse_asset(self, authenticated_client):
        asset_data = {
            "name": f"TEST_Warehouse_{uuid.uuid4().hex[:6]}",
            "asset_type": "warehouse",
            "location": {
                "address": "456 Storage Lane",
                "city": "Abuja",
                "state": "FCT",
                "lat": 9.082,
                "lng": 7.491
            },
            "capacity": {
                "total_volume": 500.0,
                "available_volume": 500.0,
                "total_weight": 5000.0,
                "available_weight": 5000.0
            },
            "price_per_day": 5000.0
        }
        response = authenticated_client.post(f"{BASE_URL}/api/assets", json=asset_data)
        assert response.status_code == 200
        data = response.json()
        assert data["asset_type"] == "warehouse"
        
        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/assets/{data['id']}")

    def test_get_assets_includes_created(self, authenticated_client):
        # Create an asset first
        asset_data = {**SAMPLE_ASSET, "name": f"TEST_MyAsset_{uuid.uuid4().hex[:6]}"}
        create_resp = authenticated_client.post(f"{BASE_URL}/api/assets", json=asset_data)
        assert create_resp.status_code == 200
        asset_id = create_resp.json()["id"]

        # Verify in all assets list
        response = authenticated_client.get(f"{BASE_URL}/api/assets")
        assert response.status_code == 200
        assets = response.json()
        asset_ids = [a["id"] for a in assets]
        assert asset_id in asset_ids

        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/assets/{asset_id}")

    def test_get_all_assets(self, authenticated_client):
        response = authenticated_client.get(f"{BASE_URL}/api/assets")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_get_asset_by_id(self, authenticated_client):
        asset_data = {**SAMPLE_ASSET, "name": f"TEST_GetAsset_{uuid.uuid4().hex[:6]}"}
        create_resp = authenticated_client.post(f"{BASE_URL}/api/assets", json=asset_data)
        asset_id = create_resp.json()["id"]

        response = authenticated_client.get(f"{BASE_URL}/api/assets/{asset_id}")
        assert response.status_code == 200
        assert response.json()["id"] == asset_id

        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/assets/{asset_id}")

    def test_delete_asset(self, authenticated_client):
        asset_data = {**SAMPLE_ASSET, "name": f"TEST_DeleteAsset_{uuid.uuid4().hex[:6]}"}
        create_resp = authenticated_client.post(f"{BASE_URL}/api/assets", json=asset_data)
        asset_id = create_resp.json()["id"]

        delete_resp = authenticated_client.delete(f"{BASE_URL}/api/assets/{asset_id}")
        assert delete_resp.status_code == 200

        # Verify deletion
        get_resp = authenticated_client.get(f"{BASE_URL}/api/assets/{asset_id}")
        assert get_resp.status_code == 404

    def test_update_asset_status(self, authenticated_client):
        asset_data = {**SAMPLE_ASSET, "name": f"TEST_StatusAsset_{uuid.uuid4().hex[:6]}"}
        create_resp = authenticated_client.post(f"{BASE_URL}/api/assets", json=asset_data)
        asset_id = create_resp.json()["id"]

        response = authenticated_client.put(f"{BASE_URL}/api/assets/{asset_id}/status?new_status=busy")
        assert response.status_code == 200
        assert response.json()["status"] == "busy"

        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/assets/{asset_id}")

    def test_filter_assets_by_city(self, authenticated_client):
        response = authenticated_client.get(f"{BASE_URL}/api/assets?city=Lagos")
        assert response.status_code == 200
        assets = response.json()
        for asset in assets:
            assert "lagos" in asset["location"]["city"].lower()
