"""Deploy guards + public vehicle details.

- Alembic: every revision id is unique and there is exactly one head (a duplicate id makes
  `alembic upgrade head` fail with "Cycle is detected", the container refuses to start and the
  browser only shows a CORS error).
- '//api/...' (frontend base URL saved with a trailing slash) still reaches the route, with CORS.
- Vehicles: colour required, trucks must say open / closed, details are public on offers.
"""
import asyncio
import pathlib
import re
import sys

import httpx
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def test_alembic_revisions_unique_and_single_head():
    revs, downs = {}, set()
    for f in (ROOT / "alembic" / "versions").glob("*.py"):
        src = f.read_text(encoding="utf-8-sig")
        rev = re.search(r"^revision(?:\s*:\s*str)?\s*=\s*['\"]([0-9a-f]+)['\"]", src, re.M).group(1)
        down = re.search(r"^down_revision[^=]*=\s*(.+)$", src, re.M).group(1)
        assert rev not in revs, f"duplicate alembic revision {rev}: {revs.get(rev)} and {f.name}"
        revs[rev] = f.name
        downs.update(re.findall(r"['\"]([0-9a-f]+)['\"]", down))
    heads = set(revs) - downs
    assert len(heads) == 1, f"expected one alembic head, got {sorted(heads)}"
    assert downs <= set(revs), f"down_revision points at unknown revisions: {sorted(downs - set(revs))}"


def test_double_slash_path_reaches_route_with_cors(monkeypatch):
    from fastapi import FastAPI
    import server
    app = FastAPI()

    @app.post("/api/auth/login")
    async def login():
        return {"ok": True}

    app.add_middleware(server.CollapseSlashesMiddleware)
    app.add_middleware(server.LoggingCORSMiddleware, allow_origins=["https://www.strapq.com"],
                       allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            r = await c.post("http://t//api/auth/login", headers={"Origin": "https://www.strapq.com"})
            assert r.status_code == 200 and r.json() == {"ok": True}
            assert r.headers["access-control-allow-origin"] == "https://www.strapq.com"
    asyncio.run(go())


def test_vehicle_body_and_colour_rules():
    from services.vehicle_class import normalize_body_type, normalize_color
    assert normalize_body_type("truck", "Flatbed") == "open"
    assert normalize_body_type("truck", "closed") == "closed"
    with pytest.raises(ValueError):
        normalize_body_type("truck", None)
    assert normalize_body_type("reefer_truck", None) == "closed"
    assert normalize_body_type("bus", None) == "closed"
    assert normalize_body_type("motorcycle", "open") is None
    assert normalize_color("car", "  dark   blue ") == "Dark Blue"
    with pytest.raises(ValueError):
        normalize_color("van", "")
    assert normalize_color("bicycle", "") is None


def test_public_vehicle_summary():
    from types import SimpleNamespace as N
    from services.vehicle_public import public_vehicle
    truck = N(vehicle_type="truck", vehicle_make="DAF", vehicle_model_name="CF", vehicle_color="White",
              vehicle_plate="LND-123AB", vehicle_fuel_type="diesel", vehicle_seats=None,
              vehicle_body_type="open", vehicle_wheels=6)
    v = public_vehicle(truck)
    assert v["plate"] == "LND-123AB" and v["color"] == "White" and v["body_type"] == "open"
    assert v["summary"] == "White DAF CF · Truck · Open body · Diesel"
    bus = N(vehicle_type="bus", vehicle_make="Toyota", vehicle_model_name="Coaster", vehicle_color="Blue",
            vehicle_plate="ABC-1", vehicle_fuel_type="cng", vehicle_seats=30, vehicle_body_type="closed", vehicle_wheels=6)
    assert public_vehicle(bus)["summary"] == "Blue Toyota Coaster · Bus · 30 seats · CNG (gas)"
    # asset values win over the profile
    asset = N(asset_type="van", registration_number="FLEET-9", fuel_type="electric", seat_count=None,
              vehicle_make=None, vehicle_model=None, wheeler_type=4)
    v = public_vehicle(truck, asset)
    assert v["type"] == "van" and v["plate"] == "FLEET-9" and v["fuel_type"] == "electric"
