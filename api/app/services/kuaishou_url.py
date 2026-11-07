"""Resolve Kuaishou share links to live.kuaishou.com/u/{userId} for DouyinLiveRecorder."""

from __future__ import annotations

import logging
import re
from urllib.parse import unquote, urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler

logger = logging.getLogger("live_admin.kuaishou")

_URL = re.compile(r"https?://[^\s,，]+", re.I)
_USER_ID = re.compile(r"(?:userId|shareObjectId)=(\d+)", re.I)
_LIVE_U = re.compile(r"live\.kuaishou\.com/u/([^/?#]+)", re.I)
_KS_NUM = re.compile(r"^\d{6,}$")


def _extract_url(raw: str) -> str:
    raw = raw.strip()
    m = _URL.search(raw)
    if m:
        return m.group(0)
    return raw


def resolve_kuaishou_target(raw: str) -> str:
    """
    Turn v.kuaishou.com short links, mobile share URLs, or bare user id into PC live URL.
    Falls back to cleaned https URL when resolution fails.
    """
    raw = (raw or "").strip()
    if _KS_NUM.fullmatch(raw):
        return f"https://live.kuaishou.com/u/{raw}"

    url = _extract_url(raw)
    if not url.startswith("http"):
        url = "https://" + url.lstrip("/")

    m = _LIVE_U.search(url)
    if m:
        return f"https://live.kuaishou.com/u/{unquote(m.group(1))}"

    host = (urlparse(url).netloc or "").lower()
    if "kuaishou" not in host and "chenzhongtech.com" not in host:
        return url.split("?")[0]

    uid = _USER_ID.search(url)
    if uid:
        return f"https://live.kuaishou.com/u/{uid.group(1)}"

    try:
        opener = build_opener(HTTPRedirectHandler())
        req = Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
            },
        )
        with opener.open(req, timeout=15) as resp:
            final = resp.geturl()
        uid = _USER_ID.search(final)
        if uid:
            return f"https://live.kuaishou.com/u/{uid.group(1)}"
        m = _LIVE_U.search(final)
        if m:
            return f"https://live.kuaishou.com/u/{unquote(m.group(1))}"
        logger.warning("kuaishou redirect had no userId: %s", final[:120])
    except Exception:
        logger.exception("kuaishou url resolve failed for %s", url[:80])

    return url.split("?")[0]
