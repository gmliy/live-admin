import os

import pytest
from httpx import ASGITransport, AsyncClient

# Always isolate tests from docker-compose Postgres (avoid asyncpg "operation in progress").
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ["JWT_SECRET"] = "test-jwt-secret"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "testpass"
os.environ.setdefault("CORS_ORIGINS", "http://test")
os.environ.setdefault("DOWNLOAD_SIGNING_KEY", "test-download-key")
os.environ.setdefault("PUBLIC_DOWNLOAD_BASE_URL", "https://s.gitxx.xyz")

from app.config import get_settings

get_settings.cache_clear()

from app import models  # noqa: F401
from app.db import Base, engine
from app.lifespan import ensure_admin
from app.main import app
from app.services.scanner import clear_watch_state


@pytest.fixture(autouse=True)
async def reset_db():
    from app.security import _login_attempts

    _login_attempts.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await ensure_admin()
    clear_watch_state()
    yield


@pytest.fixture
def tmp_recorder_paths(tmp_path, monkeypatch):
    config = tmp_path / "URL_config.ini"
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    config.write_text("", encoding="utf-8")
    monkeypatch.setenv("RECORDER_CONFIG_PATH", str(config))
    monkeypatch.setenv("RECORDINGS_DIR", str(downloads))
    get_settings.cache_clear()
    return config, downloads


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def auth_headers(client):
    resp = await client.post("/auth/login", json={"username": "admin", "password": "testpass"})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
