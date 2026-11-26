"""
Import / route smoke test — no database, network or env secrets required
beyond what config.py needs at import time.

Catches the class of bugs introduced by the server.py → routers/ split
(missing imports → NameError at request time) before they reach production.

Run:  python -m pytest tests/test_smoke_imports.py -q
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from audit_undefined_names import audit  # noqa: E402


def test_no_undefined_names_in_routers_or_services():
    problems = audit()
    assert not problems, "Undefined names found:\n" + "\n".join(problems)


def test_app_imports_and_registers_routes():
    from server import app

    # Newer FastAPI keeps included routers nested (app.routes holds router objects), so read
    # the registered paths from the OpenAPI schema — the same on every FastAPI version.
    paths = set(app.openapi()["paths"])
    assert len(paths) > 150, f"Only {len(paths)} routes registered — a router failed to mount"
    for critical in (
        "/api/auth/switch-role",
        "/api/payments/initialize",
        "/api/webhooks/paystack",
        "/api/driver/pending-jobs",
    ):
        assert critical in paths, f"missing route {critical}"
