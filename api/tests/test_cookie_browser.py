import pytest

from app.services.cookie_browser import allowed_room_url, cookie_header, douyin_cookie_looks_logged_in, login_ready


def test_cookie_header_keeps_platform_domains_and_last_value_wins():
    cookies = [
        {"name": "did", "value": "old", "domain": ".kuaishou.com"},
        {"name": "did", "value": "new", "domain": "www.kuaishou.com"},
        {"name": "passToken", "value": "secret", "domain": ".gifshow.com"},
        {"name": "sid", "value": "nope", "domain": ".example.com"},
        {"name": "", "value": "skip", "domain": ".kuaishou.com"},
    ]
    header = cookie_header(cookies, ("kuaishou.com", "gifshow.com"))
    assert header == "did=new; passToken=secret"
    assert "example.com" not in header
    assert "nope" not in header


def test_room_url_stays_on_platform():
    assert allowed_room_url("kuaishou", "https://live.kuaishou.com/u/3363877757") == "https://live.kuaishou.com/u/3363877757"
    assert allowed_room_url("kuaishou", "") == ""
    try:
        allowed_room_url("kuaishou", "https://example.com/u/1")
        raise AssertionError("expected reject")
    except ValueError:
        pass


def test_login_detectors():
    assert douyin_cookie_looks_logged_in("foo=1; sessionid=abc")
    assert not douyin_cookie_looks_logged_in("did=1")
    guest = "did=abc; clientid=3; kpn=KUAISHOU_LIVE; client_key=xx; kwssectoken=" + ("z" * 500)
    assert not login_ready("kuaishou", guest)
    assert not login_ready("kuaishou", "did=1; passToken=abc")
    assert login_ready("kuaishou", "did=1; passToken=abc; userId=999")
    assert login_ready("kuaishou", "userId=123")
    assert login_ready("douyin", "uid_tt=1")
    assert not login_ready("bilibili", "sessionid=abc")


@pytest.mark.asyncio
async def test_cookie_browser_status_idle(client, auth_headers):
    resp = await client.get("/settings/cookie-browser", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["active"] is False
    assert body["phase"] == "idle"
    assert body["cookie_length"] == 0
    assert "cookie_header" not in body
    assert "passToken" not in resp.text


@pytest.mark.asyncio
async def test_cookie_browser_rejects_unknown_platform(client, auth_headers):
    resp = await client.post(
        "/settings/cookie-browser/start",
        headers=auth_headers,
        json={"platform": "nope"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_cookie_browser_click_and_save_without_session(client, auth_headers):
    click = await client.post(
        "/settings/cookie-browser/click",
        headers=auth_headers,
        json={"text": "登录"},
    )
    assert click.status_code == 409
    save = await client.post("/settings/cookie-browser/save", headers=auth_headers, json={})
    assert save.status_code == 409
    assert "passToken" not in save.text
