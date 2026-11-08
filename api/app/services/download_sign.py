import hashlib
import hmac
import time
from datetime import datetime, timezone

from app.config import get_settings


def _key_bytes() -> bytes:
    secret = get_settings().download_signing_key or get_settings().jwt_secret
    return secret.encode()


def sign_download(file_id: int, exp: int, *, variant: str = "local") -> str:
    msg = f"{file_id}:{exp}:{variant}".encode()
    return hmac.new(_key_bytes(), msg, hashlib.sha256).hexdigest()


def _legacy_sig(file_id: int, exp: int) -> str:
    msg = f"{file_id}:{exp}".encode()
    return hmac.new(_key_bytes(), msg, hashlib.sha256).hexdigest()


def verify_download(file_id: int, exp: int, sig: str, *, variant: str = "local") -> bool:
    if exp < int(time.time()):
        return False
    if hmac.compare_digest(sig, sign_download(file_id, exp, variant=variant)):
        return True
    if variant == "local" and hmac.compare_digest(sig, _legacy_sig(file_id, exp)):
        return True
    return False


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


def build_relative_download_path(
    file_id: int,
    exp: int,
    sig: str,
    *,
    inline: bool = False,
    variant: str = "local",
) -> str:
    qs = f"exp={exp}&sig={sig}"
    if inline:
        qs += "&inline=true"
    if variant and variant != "local":
        qs += f"&variant={variant}"
    return f"/api/files/{file_id}/download?{qs}"


def build_public_download_url(
    file_id: int,
    exp: int,
    *,
    forwarded_proto: str | None = None,
    forwarded_host: str | None = None,
    inline: bool = False,
    variant: str = "local",
) -> str:
    base = public_base_url(forwarded_proto, forwarded_host).rstrip("/")
    sig = sign_download(file_id, exp, variant=variant)
    prefix = _api_prefix(forwarded_host)
    rel = build_relative_download_path(file_id, exp, sig, inline=inline, variant=variant)
    if prefix:
        return f"{base}{rel}"
    q = f"exp={exp}&sig={sig}"
    if inline:
        q += "&inline=true"
    if variant != "local":
        q += f"&variant={variant}"
    return f"{base}/files/{file_id}/download?{q}"


def expires_at_iso(exp: int) -> str:
    return datetime.fromtimestamp(exp, tz=timezone.utc).isoformat()
