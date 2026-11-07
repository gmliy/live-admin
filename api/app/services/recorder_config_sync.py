"""Sync Douyin / Kuaishou cookies between DB, .env, and DouyinLiveRecorder config.ini."""

from __future__ import annotations

import logging
from configparser import ConfigParser, RawConfigParser
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import SettingsRow
from app.security import decrypt_secret, encrypt_secret

logger = logging.getLogger("live_admin.recorder_sync")

_DB_KEYS = ("douyin_cookie", "kuaishou_cookie")

_INI_MAP = {
    "douyin_cookie": ("Cookie", "抖音cookie"),
    "kuaishou_cookie": ("Cookie", "快手cookie"),
}


def _recorder_config_ini() -> Path:
    return Path(get_settings().recorder_config_path).parent / "config.ini"


def _parser() -> RawConfigParser:
    cp = RawConfigParser()
    cp.optionxform = str  # 保留中文键名
    return cp


def _read_ini_cookies() -> dict[str, str]:
    path = _recorder_config_ini()
    if not path.exists():
        return {}
    cp = _parser()
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            cp.read(path, encoding=enc)
            break
        except UnicodeDecodeError:
            continue
    if not cp.has_section("Cookie"):
        return {}
    out: dict[str, str] = {}
    for db_key, (_, ini_key) in _INI_MAP.items():
        if cp.has_option("Cookie", ini_key):
            out[db_key] = (cp.get("Cookie", ini_key) or "").strip()
    return out


def _local_cookie_files() -> dict[str, str]:
    root = _recorder_config_ini().parent
    out: dict[str, str] = {}
    mapping = {
        "douyin_cookie": root / "douyin_cookie.local",
        "kuaishou_cookie": root / "kuaishou_cookie.local",
    }
    for key, path in mapping.items():
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="ignore").strip()
            if text and not text.startswith("#"):
                out[key] = text
    return out


def _env_cookies() -> dict[str, str]:
    s = get_settings()
    out: dict[str, str] = {}
    if getattr(s, "douyin_cookie", "").strip():
        out["douyin_cookie"] = s.douyin_cookie.strip()
    if getattr(s, "kuaishou_cookie", "").strip():
        out["kuaishou_cookie"] = s.kuaishou_cookie.strip()
    return out


async def _upsert_setting(db: AsyncSession, key: str, plain: str) -> None:
    plain = plain.strip()
    if not plain:
        return
    result = await db.execute(select(SettingsRow).where(SettingsRow.key == key))
    row = result.scalar_one_or_none()
    enc = encrypt_secret(plain)
    if row:
        row.value_encrypted = enc
    else:
        db.add(SettingsRow(key=key, value_encrypted=enc))


async def bootstrap_cookies_from_disk_and_env(db: AsyncSession) -> dict[str, int]:
    """Import config.ini / .env into DB when DB row missing; returns plain lengths (not values)."""
    ini = _read_ini_cookies()
    env = _env_cookies()
    lengths: dict[str, int] = {}
    for key in _DB_KEYS:
        result = await db.execute(select(SettingsRow).where(SettingsRow.key == key))
        row = result.scalar_one_or_none()
        if row:
            lengths[key] = len(decrypt_secret(row.value_encrypted).strip())
            continue
        plain = env.get(key) or _local_cookie_files().get(key) or ini.get(key) or ""
        if plain:
            await _upsert_setting(db, key, plain)
            lengths[key] = len(plain)
        else:
            lengths[key] = 0
    await db.commit()
    return lengths


def _write_ini(cookies: dict[str, str]) -> list[str]:
    path = _recorder_config_ini()
    if not path.exists():
        logger.warning("recorder config.ini missing: %s", path)
        return []
    cp = _parser()
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            cp.read(path, encoding=enc)
            break
        except UnicodeDecodeError:
            cp.read(path, encoding="utf-8", errors="replace")
            break
    if not cp.has_section("Cookie"):
        cp.add_section("Cookie")
    updated: list[str] = []
    for db_key, (section, ini_key) in _INI_MAP.items():
        val = (cookies.get(db_key) or "").strip()
        if not val:
            continue
        cp.set(section, ini_key, val)
        updated.append(ini_key)
    with path.open("w", encoding="utf-8") as fh:
        cp.write(fh)
    return updated


async def collect_cookie_values(db: AsyncSession) -> dict[str, str]:
    values: dict[str, str] = {}
    values.update(_read_ini_cookies())
    values.update(_local_cookie_files())
    values.update(_env_cookies())
    result = await db.execute(select(SettingsRow).where(SettingsRow.key.in_(_DB_KEYS)))
    for row in result.scalars():
        plain = decrypt_secret(row.value_encrypted).strip()
        if plain:
            values[row.key] = plain
    return values


async def sync_recorder_cookies(db: AsyncSession) -> dict[str, object]:
    await bootstrap_cookies_from_disk_and_env(db)
    merged = await collect_cookie_values(db)
    written = _write_ini(merged)
    status = {k: len(merged.get(k, "")) for k in _DB_KEYS}
    logger.info("recorder cookies synced lengths=%s written=%s", status, written)
    return {"lengths": status, "written_ini_keys": written}


def kuaishou_cookie_looks_logged_in(cookie: str) -> bool:
    """Login cookies are usually long and include session tokens, not only did=."""
    c = (cookie or "").strip()
    if len(c) < 400:
        return False
    markers = (
        "passToken=",
        "kws=",
        "clientid=",
        "userId=",
        "token=",
        "kuaishou.server.web_st",
        "kpn=",
        "client_key=",
    )
    return any(m in c for m in markers)


async def cookie_status(db: AsyncSession) -> dict[str, object]:
    merged = await collect_cookie_values(db)
    ini = _read_ini_cookies()
    ks = merged.get("kuaishou_cookie", "")
    return {
        "douyin_configured": len(merged.get("douyin_cookie", "")) > 0,
        "kuaishou_configured": len(ks) > 0,
        "kuaishou_login_ready": kuaishou_cookie_looks_logged_in(ks),
        "douyin_length": len(merged.get("douyin_cookie", "")),
        "kuaishou_length": len(ks),
        "ini_douyin_length": len(ini.get("douyin_cookie", "")),
        "ini_kuaishou_length": len(ini.get("kuaishou_cookie", "")),
    }
