import pytest


@pytest.mark.asyncio
async def test_login_and_me(client, auth_headers):
    resp = await client.get("/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["username"] == "admin"


@pytest.mark.asyncio
async def test_login_bad_password(client):
    resp = await client.post("/auth/login", json={"username": "admin", "password": "wrong"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_streamers_require_auth(client):
    resp = await client.get("/streamers")
    assert resp.status_code == 401
