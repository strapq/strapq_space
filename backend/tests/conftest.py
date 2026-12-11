import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

@pytest.fixture
def api_client():
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session

@pytest.fixture
def test_user_credentials():
    ts = str(uuid.uuid4())[:8]
    return {
        "email": f"testuser_{ts}@strapq.com",
        "password": "testpass123",
        "full_name": f"Test User {ts}",
        "phone": "08012345678",
        "business_name": "Test Business"
    }

@pytest.fixture
def registered_user(api_client, test_user_credentials):
    """Register a test user and return token + user data"""
    response = api_client.post(f"{BASE_URL}/api/auth/register", json=test_user_credentials)
    assert response.status_code == 200, f"Registration failed: {response.text}"
    data = response.json()
    token = data["access_token"]
    user = data["user"]
    
    yield {"token": token, "user": user, "credentials": test_user_credentials}
    # No cleanup needed for test users in this context

@pytest.fixture
def auth_headers(registered_user):
    return {"Authorization": f"Bearer {registered_user['token']}"}

@pytest.fixture
def authenticated_client(api_client, auth_headers):
    api_client.headers.update(auth_headers)
    return api_client

# ── Business-KYC gate ────────────────────────────────────────────────────────
# Most unit tests create merchants directly in the DB without going through KYC.
# The gate itself is covered in tests/test_mvp_launch_rules.py, which turns it back on.
@pytest.fixture(autouse=True)
def _business_verification_off_by_default(monkeypatch):
    try:
        import sys, pathlib
        root = str(pathlib.Path(__file__).resolve().parent.parent)
        if root not in sys.path:
            sys.path.insert(0, root)
        import config
    except Exception:  # live-HTTP tests may run without the backend importable
        return
    monkeypatch.setattr(config, "REQUIRE_BUSINESS_VERIFICATION", False, raising=False)


# Rate limits / response cache fall back to in-process stores: start every test empty.
@pytest.fixture(autouse=True)
def _reset_rate_limits():
    try:
        from services import rate_limit
        rate_limit.reset()
        from services import cache
        cache.clear_local()
    except Exception:
        pass
    yield
