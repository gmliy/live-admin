import pytest

pytestmark = pytest.mark.usefixtures()  # no DB

from app.services.kuaishou_url import resolve_kuaishou_target  # noqa: E402


def test_bare_user_id():
    assert resolve_kuaishou_target("5434722900") == "https://live.kuaishou.com/u/5434722900"


def test_v_kuaishou_short_link():
    url = resolve_kuaishou_target("https://v.kuaishou.com/K0kEfTHJ")
    assert url == "https://live.kuaishou.com/u/5434722900"


def test_live_url_passthrough():
    assert (
        resolve_kuaishou_target("https://live.kuaishou.com/u/5434722900?foo=1")
        == "https://live.kuaishou.com/u/5434722900"
    )
