"""Unit tests for services/storage_service.py.

R2 code paths are exercised against a stubbed S3 client (no network, no credentials needed).
Run:  cd backend && python -m pytest tests/test_storage_service.py -q
"""
import asyncio
import importlib
import os
import sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _load_storage(monkeypatch, tmp_path, backend):
    """Reload config + storage_service with a given backend configuration."""
    env = {
        "STORAGE_BACKEND": backend,
        "LOCAL_STORAGE_DIR": str(tmp_path),
        "API_PUBLIC_URL": "http://api.test",
        "R2_ACCOUNT_ID": "acct123",
        "R2_ACCESS_KEY_ID": "AKIATEST",
        "R2_SECRET_ACCESS_KEY": "secret",
        "R2_PRIVATE_BUCKET": "strapq-private",
        "R2_PUBLIC_BUCKET": "strapq-public",
        "R2_PUBLIC_BASE_URL": "https://cdn.strapq.test",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import config
    importlib.reload(config)
    from services import storage_service
    importlib.reload(storage_service)
    storage_service._s3.cache_clear()
    return storage_service


# ── Local backend ──

def test_local_private_upload_returns_ref_not_url(monkeypatch, tmp_path):
    s = _load_storage(monkeypatch, tmp_path, "local")
    res = asyncio.run(s.upload_bytes(b"pdfbytes", "user-1", "nin", "id card.pdf", "application/pdf"))
    assert res["ref"].startswith("private:user-1/nin/") and res["ref"].endswith(".pdf")
    assert res["access"] == "private"
    assert "/api/files/private?token=" in res["url"]
    assert s.owner_id_from_ref(res["ref"]) == "user-1"
    assert (tmp_path / "private" / res["key"]).read_bytes() == b"pdfbytes"


def test_local_public_upload_is_plain_url(monkeypatch, tmp_path):
    s = _load_storage(monkeypatch, tmp_path, "local")
    res = asyncio.run(s.upload_bytes(b"img", "user-2", "logos", "logo.png", "image/png"))
    assert res["ref"].startswith("http://api.test/api/files/public/user-2/logos/")
    assert res["url"] == res["ref"]
    assert s.owner_id_from_ref(res["ref"]) == "user-2"


def test_path_traversal_rejected(monkeypatch, tmp_path):
    s = _load_storage(monkeypatch, tmp_path, "local")
    with pytest.raises(ValueError):
        s.local_path("../../etc/passwd", private=True)


def test_can_access_owner_or_admin_only(monkeypatch, tmp_path):
    s = _load_storage(monkeypatch, tmp_path, "local")

    class U:
        def __init__(self, id, roles):
            self.id, self.roles = id, roles

    ref = "private:owner-1/nin/abc.jpg"
    assert s.can_access(ref, U("owner-1", ["driver"]))
    assert s.can_access(ref, U("someone", ["admin"]))
    assert not s.can_access(ref, U("someone", ["merchant"]))
    assert s.can_access("https://cdn.example/x.png", U("anyone", []))


# ── R2 backend (stubbed) ──

def test_r2_upload_and_signing(monkeypatch, tmp_path):
    s = _load_storage(monkeypatch, tmp_path, "r2")
    from botocore.stub import Stubber, ANY

    client = s._s3()
    with Stubber(client) as stub:
        stub.add_response("put_object", {}, {
            "Bucket": "strapq-private", "Key": ANY, "Body": b"data",
            "ContentType": "image/jpeg", "CacheControl": "private, no-store",
        })
        res = asyncio.run(s.upload_bytes(b"data", "u9", "licences", "lic.jpg", "image/jpeg"))
        stub.assert_no_pending_responses()

    assert res["ref"].startswith("private:u9/licences/")
    signed = urlparse(res["url"])
    assert signed.netloc == "acct123.r2.cloudflarestorage.com"
    assert signed.path.startswith("/strapq-private/u9/licences/")
    q = parse_qs(signed.query)
    assert q["X-Amz-Expires"] == ["600"] and "X-Amz-Signature" in q


def test_r2_public_upload_uses_cdn(monkeypatch, tmp_path):
    s = _load_storage(monkeypatch, tmp_path, "r2")
    from botocore.stub import Stubber, ANY

    with Stubber(s._s3()) as stub:
        stub.add_response("put_object", {}, {
            "Bucket": "strapq-public", "Key": ANY, "Body": b"img",
            "ContentType": "image/png", "CacheControl": "public, max-age=31536000, immutable",
        })
        res = asyncio.run(s.upload_bytes(b"img", "u9", "vehicles", "van.png", "image/png"))
    assert res["ref"].startswith("https://cdn.strapq.test/u9/vehicles/")
    assert s.key_from_ref(res["ref"]).startswith("u9/vehicles/")


def test_r2_presigned_put(monkeypatch, tmp_path):
    s = _load_storage(monkeypatch, tmp_path, "r2")
    p = s.presign_upload("u3", "videos", "tour.mp4", "video/mp4")
    assert p["method"] == "PUT" and p["access"] == "public"
    assert urlparse(p["upload_url"]).path.startswith("/strapq-public/u3/videos/")
    assert p["headers"] == {"Content-Type": "video/mp4"}
