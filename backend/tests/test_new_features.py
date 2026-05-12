import pytest
import requests
import uuid
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestSlotReference:
    """Test the 4-quadrant slot reference API"""
    
    def test_slot_reference_q1_agricultural_non_perishable(self, api_client):
        response = api_client.get(
            f"{BASE_URL}/api/slots/reference",
            params={"storage_category": "agricultural", "perishable_type": "non_perishable"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["quadrant"] == "Q1"
        assert data["category"] == "agricultural"
        assert data["perishable"] == "non_perishable"
        assert "Bags" in data["reference_text"]
        assert "Rice" in data["examples"]

    def test_slot_reference_q2_agricultural_perishable(self, api_client):
        response = api_client.get(
            f"{BASE_URL}/api/slots/reference",
            params={"storage_category": "agricultural", "perishable_type": "perishable"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["quadrant"] == "Q2"
        assert data["category"] == "agricultural"
        assert data["perishable"] == "perishable"
        assert "Crates" in data["reference_text"]
        assert "Tomatoes" in data["examples"]

    def test_slot_reference_q3_non_agricultural_non_perishable(self, api_client):
        response = api_client.get(
            f"{BASE_URL}/api/slots/reference",
            params={"storage_category": "non_agricultural", "perishable_type": "non_perishable"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["quadrant"] == "Q3"
        assert data["category"] == "non_agricultural"
        assert data["perishable"] == "non_perishable"
        assert "Carton" in data["reference_text"]
        assert "Electronics" in data["examples"]

    def test_slot_reference_q4_non_agricultural_perishable(self, api_client):
        response = api_client.get(
            f"{BASE_URL}/api/slots/reference",
            params={"storage_category": "non_agricultural", "perishable_type": "perishable"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["quadrant"] == "Q4"
        assert data["category"] == "non_agricultural"
        assert data["perishable"] == "perishable"
        assert "Cartons" in data["reference_text"]
        assert "Pharmaceuticals" in data["examples"]


class TestAssetSlotCalculation:
    """Test storage asset creation with 85% buffer slot calculation"""
    
    def test_create_warehouse_with_slot_calculation(self, authenticated_client):
        """Create warehouse and verify slot calculation with 85% buffer"""
        asset_data = {
            "name": f"TEST_Warehouse_{uuid.uuid4().hex[:6]}",
            "asset_type": "warehouse",
            "location": {
                "address": "Test Storage Lane",
                "city": "Lagos",
                "state": "Lagos",
                "lat": 6.5244,
                "lng": 3.3792
            },
            "length_m": 10.0,  # 10m x 10m x 3m = 300 cubic meters
            "width_m": 10.0,
            "height_m": 3.0,
            "storage_category": "agricultural",
            "perishable_type": "non_perishable",
            "price_per_slot": 500.0,
            "price_per_day": 5000.0
        }
        response = authenticated_client.post(f"{BASE_URL}/api/assets", json=asset_data)
        assert response.status_code == 200
        data = response.json()
        
        # 300 cubic meters / 0.1 = 3000 raw slots
        # 3000 * 0.85 = 2550 available slots
        assert data["total_slots"] == 3000
        assert data["available_slots"] == 2550
        assert data["storage_category"] == "agricultural"
        assert data["perishable_type"] == "non_perishable"
        
        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/assets/{data['id']}")

    def test_create_cold_storage_with_slots(self, authenticated_client):
        """Create cold storage with slot calculation"""
        asset_data = {
            "name": f"TEST_ColdStorage_{uuid.uuid4().hex[:6]}",
            "asset_type": "cold_storage",
            "location": {
                "city": "Lagos",
                "state": "Lagos"
            },
            "length_m": 5.0,  # 5m x 5m x 2.5m = 62.5 cubic meters
            "width_m": 5.0,
            "height_m": 2.5,
            "storage_category": "agricultural",
            "perishable_type": "perishable",
            "temperature": -18.0,
            "price_per_slot": 800.0
        }
        response = authenticated_client.post(f"{BASE_URL}/api/assets", json=asset_data)
        assert response.status_code == 200
        data = response.json()
        
        # 62.5 cubic meters / 0.1 = 625 raw slots
        # 625 * 0.85 = 531 available slots (rounded down)
        assert data["total_slots"] == 625
        assert data["available_slots"] == 531
        
        # Cleanup
        authenticated_client.delete(f"{BASE_URL}/api/assets/{data['id']}")


class TestDashboardStats:
    """Test dashboard stats endpoint"""
    
    def test_merchant_dashboard_stats(self, authenticated_client):
        response = authenticated_client.get(f"{BASE_URL}/api/dashboard/stats")
        assert response.status_code == 200
        data = response.json()
        # Merchant stats
        assert "total_orders" in data
        assert "active_orders" in data
        assert "wallet_balance" in data
        assert isinstance(data["total_orders"], int)
        assert isinstance(data["wallet_balance"], (int, float))

    def test_provider_dashboard_stats(self, authenticated_client):
        # Switch to provider role first
        switch_resp = authenticated_client.post(
            f"{BASE_URL}/api/auth/switch-role",
            json={"role": "provider"}
        )
        assert switch_resp.status_code == 200
        
        response = authenticated_client.get(f"{BASE_URL}/api/dashboard/stats")
        assert response.status_code == 200
        data = response.json()
        # Provider stats
        assert "total_assets" in data
        assert "active_assets" in data
        assert "rating" in data
        assert "trust_tier" in data


class TestWallet:
    """Test wallet endpoints"""
    
    def test_get_wallet_balance(self, authenticated_client):
        response = authenticated_client.get(f"{BASE_URL}/api/wallet")
        assert response.status_code == 200
        data = response.json()
        assert "balance" in data
        assert "transactions" in data
        assert isinstance(data["balance"], (int, float))
        assert isinstance(data["transactions"], list)

    def test_wallet_topup_minimum_amount(self, authenticated_client):
        """Test that minimum topup amount is enforced"""
        response = authenticated_client.post(
            f"{BASE_URL}/api/wallet/topup",
            json={"amount": 50}  # Below minimum of 100
        )
        assert response.status_code == 400
        assert "minimum" in response.json()["detail"].lower()


class TestLogisticsPartners:
    """Test logistics partner endpoints"""
    
    def test_list_logistics_partners(self, api_client):
        response = api_client.get(f"{BASE_URL}/api/logistics-partners")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    def test_register_logistics_partner(self, authenticated_client):
        partner_data = {
            "business_name": f"TEST_Logistics_{uuid.uuid4().hex[:6]}",
            "description": "Test logistics partner",
            "coverage_zones": [
                {
                    "origin_cities": ["Lagos", "Ikeja"],
                    "destination_cities": ["Abuja", "Kaduna"]
                }
            ],
            "pricing_model": "static",
            "static_rates": {"Lagos->Abuja": 5000, "Ikeja->Kaduna": 6000},
            "base_drop_fee": 1000,
            "price_per_km": 100
        }
        response = authenticated_client.post(
            f"{BASE_URL}/api/logistics-partners",
            json=partner_data
        )
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert data["message"] == "Logistics partner registered"


class TestHealthAndConfig:
    """Test health and configuration endpoints"""
    
    def test_health_endpoint(self, api_client):
        response = api_client.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["database"] == "postgresql"

    def test_push_config(self, api_client):
        response = api_client.get(f"{BASE_URL}/api/push/config")
        assert response.status_code == 200
        data = response.json()
        assert "vapid_public_key" in data
        assert "enabled" in data
