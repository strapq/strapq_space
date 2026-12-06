"""CORS: production-style origins (trailing slash, quotes, www/apex) must pass preflight, every
response (incl. 4xx and unhandled 500) must carry Access-Control-Allow-Origin, and a wrong origin
gets 400 — with the reason logged."""
import asyncio
import importlib
import pathlib
import sys

import httpx
from fastapi import FastAPI

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))


def _load_config(monkeypatch, cors, frontend="", regex=""):
    monkeypatch.setenv("CORS_ORIGINS", cors)
    monkeypatch.setenv("FRONTEND_URL", frontend)
    monkeypatch.setenv("CORS_ORIGIN_REGEX", regex)
    import config
    return importlib.reload(config)


def test_origins_are_normalised(monkeypatch):
    cfg = _load_config(monkeypatch, ' "https://StrapQ.com/" , https://strapq-web.vercel.app/ ;',
                       frontend="https://app.strapq.com/")
    o = cfg.get_cors_origins()
    assert "https://strapq.com" in o and "https://www.strapq.com" in o          # apex + www
    assert "https://strapq-web.vercel.app" in o                                  # slash stripped
    assert "https://www.strapq-web.vercel.app" not in o                          # no www for vercel
    assert "https://app.strapq.com" in o
    assert all(not x.endswith("/") for x in o)
    assert cfg.FRONTEND_URL == "https://app.strapq.com"


def _app_with(cfg):
    """Mount the same middleware stack server.py uses on a tiny app."""
    import server
    importlib.reload(server)          # picks up the reloaded config
    app = FastAPI()

    @app.post("/api/auth/register")
    async def reg():
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="Email already registered")

    @app.get("/api/config/public")
    async def pub():
        return {"ok": True}

    @app.get("/api/boom")
    async def boom():
        raise RuntimeError("kaboom")

    app.add_middleware(server.CatchAllErrorsMiddleware)
    app.add_middleware(server.LoggingCORSMiddleware, allow_origins=cfg.get_cors_origins(),
                       allow_origin_regex=cfg.CORS_ORIGIN_REGEX, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
                       allow_headers=["*"], max_age=86400)
    return app


def test_preflight_and_headers_on_errors(monkeypatch):
    cfg = _load_config(monkeypatch, "https://strapq-web.vercel.app/",
                       regex=r"https://strapq-web(-[a-z0-9-]+)?\.vercel\.app")
    app = _app_with(cfg)
    origin = "https://strapq-web.vercel.app"
    pre = {"Origin": origin, "Access-Control-Request-Method": "POST",
           "Access-Control-Request-Headers": "content-type,authorization"}

    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://api") as c:
            r = await c.options("/api/auth/register", headers=pre)
            assert r.status_code == 200 and r.headers["access-control-allow-origin"] == origin
            assert r.headers["access-control-max-age"] == "86400"
            # real 400 from the endpoint still carries CORS headers (browser shows the message)
            r = await c.post("/api/auth/register", headers={"Origin": origin}, json={})
            assert r.status_code == 400 and r.headers["access-control-allow-origin"] == origin
            r = await c.get("/api/config/public", headers={"Origin": origin})
            assert r.headers["access-control-allow-origin"] == origin
            # unhandled crash → JSON 500 WITH CORS headers (not a fake "CORS error")
            r = await c.get("/api/boom", headers={"Origin": origin})
            assert r.status_code == 500 and r.headers.get("access-control-allow-origin") == origin
            # Vercel preview deploy allowed by the regex
            prev = "https://strapq-web-git-main-team.vercel.app"
            r = await c.options("/api/auth/register", headers={**pre, "Origin": prev})
            assert r.status_code == 200 and r.headers["access-control-allow-origin"] == prev
            # unknown origin → 400 Disallowed CORS origin
            r = await c.options("/api/auth/register", headers={**pre, "Origin": "https://evil.example"})
            assert r.status_code == 400
    asyncio.run(go())

