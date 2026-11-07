"""Fetch anonymous session cookies from live.kuaishou.com (not a substitute for login Cookie)."""

from __future__ import annotations

import http.cookiejar
import logging
import urllib.request

logger = logging.getLogger("live_admin.kuaishou_cookie")

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def fetch_guest_kuaishou_cookie() -> str:
    """Return semicolon-joined cookies from visiting the live site (typically did/didv only)."""
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar),
        urllib.request.HTTPRedirectHandler(),
    )
    for url in ("https://live.kuaishou.com/", "https://www.kuaishou.com/"):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9"})
            opener.open(req, timeout=20)
        except Exception:
            logger.exception("guest cookie fetch failed for %s", url)
    parts = [f"{c.name}={c.value}" for c in jar]
    return "; ".join(parts)
