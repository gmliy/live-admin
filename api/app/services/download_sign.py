import hashlib
import hmac
import time
from datetime import datetime, timezone

from app.config import get_settings


def _key_bytes() -> bytes:
    secret = get_settings().download_signing_key or get_settings().jwt_secret
    return secret.encode()


def sign_download(file_id: int, exp: int) -> str:
    msg = f"{file_id}:{exp}".encode()
    return hmac.new(_key_bytes(), msg, hashlib.sha256).hexdigest()


def verify_download(file_id: int, exp: int, sig: str) -> bool:
    if exp < int(time.time()):
        return False
    expected = sign_download(file_id, exp)
    return hmac.compare_digest(expected, sig)


def public_base_url(forwarded_proto: str | None, forwarded_host: str | None) -> str:
    if forwarded_host:
        proto = (forwarded_proto or "https").split(",")[0].strip()
        host = forwarded_host.split(",")[0].strip()
        return f"{proto}://{host}"
    return get_settings().public_download_base_url.rstrip("/")


def _api_prefix(forwarded_host: str | None) -> str:
    """Nginx exposes /api/* but uvicorn serves /files at repo root — omit /api on direct :8000."""
    host = (forwarded_host or "").split(",")[0].strip().lower()
    if host.endswith(":8000") or host.startswith("localhost:8000") or host.startswith("127.0.0.1:8000"):
        return ""
    return "/api"


def build_public_download_url(
    file_id: int,
    exp: int,
    *,
    forwarded_proto: str | None = None,
    forwarded_host: str | None = None,
) -> str:
    base = public_base_url(forwarded_proto, forwarded_host).rstrip("/")
    sig = sign_download(file_id, exp)
    prefix = _api_prefix(forwarded_host)
    return f"{base}{prefix}/files/{file_id}/download?exp={exp}&sig={sig}"


def expires_at_iso(exp: int) -> str:
    return datetime.fromtimestamp(exp, tz=timezone.utc).isoformat()
