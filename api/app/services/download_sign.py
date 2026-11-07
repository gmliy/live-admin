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


def build_public_download_url(file_id: int, exp: int) -> str:
    base = get_settings().public_download_base_url.rstrip("/")
    sig = sign_download(file_id, exp)
    return f"{base}/api/files/{file_id}/download?exp={exp}&sig={sig}"


def expires_at_iso(exp: int) -> str:
    return datetime.fromtimestamp(exp, tz=timezone.utc).isoformat()
