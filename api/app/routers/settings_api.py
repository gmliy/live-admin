from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import SettingsRow, User
from app.security import decrypt_secret, encrypt_secret, get_current_user
from app.services.kuaishou_cookie_fetch import fetch_guest_kuaishou_cookie
from app.services.recorder_config_sync import cookie_status, kuaishou_cookie_looks_logged_in, sync_recorder_cookies
from app.services.r2_config import load_r2_settings, r2_public_status

router = APIRouter(prefix="/settings", tags=["settings"])

SECRET_KEYS = frozenset({"douyin_cookie", "kuaishou_cookie", "r2_secret_access_key"})

R2_KEYS = frozenset(
    {
        "r2_endpoint_url",
        "r2_access_key_id",
        "r2_secret_access_key",
        "r2_bucket_name",
        "r2_region",
    }
)


class SettingPut(BaseModel):
    key: str
    value: str


class R2SettingsPut(BaseModel):
    endpoint_url: str
    access_key_id: str
    secret_access_key: str
    bucket_name: str
    region: str = "auto"


@router.get("")
async def get_settings_masked(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    result = await db.execute(select(SettingsRow))
    rows = result.scalars().all()
    out = {}
    for r in rows:
        if r.key in SECRET_KEYS:
            out[r.key] = "***"
        else:
            out[r.key] = decrypt_secret(r.value_encrypted)
    return out


@router.get("/recorder-cookies")
async def recorder_cookie_status(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return await cookie_status(db)


@router.post("/fetch-kuaishou-guest-cookie")
async def fetch_kuaishou_guest_cookie(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """
    自动拉取访客 Cookie（did 等）。多数直播间仍需要登录后的完整 Cookie 才能录流。
    """
    guest = fetch_guest_kuaishou_cookie()
    if len(guest) < 20:
        return {"ok": False, "message": "未能获取访客 Cookie", "length": len(guest)}
    result = await db.execute(select(SettingsRow).where(SettingsRow.key == "kuaishou_cookie"))
    row = result.scalar_one_or_none()
    if row:
        existing = decrypt_secret(row.value_encrypted).strip()
        if existing and kuaishou_cookie_looks_logged_in(existing):
            return {
                "ok": False,
                "message": "已存在登录级 Cookie，未覆盖。请勿用访客 Cookie 替换。",
                "length": len(existing),
            }
        if existing:
            guest = existing if guest in existing else f"{guest}; {existing}"
    enc = encrypt_secret(guest)
    if row:
        row.value_encrypted = enc
    else:
        db.add(SettingsRow(key="kuaishou_cookie", value_encrypted=enc))
    await db.commit()
    sync = await sync_recorder_cookies(db)
    return {
        "ok": True,
        "length": len(guest),
        "note": "访客 Cookie 可能不足以录制；若仍提示等待直播，请浏览器登录后手动粘贴完整 Cookie",
        "sync": sync,
    }


@router.get("/r2")
async def get_r2_settings(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    cfg = await load_r2_settings(db)
    return r2_public_status(cfg)


@router.put("/r2")
async def put_r2_settings(
    body: R2SettingsPut,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    mapping = {
        "r2_endpoint_url": body.endpoint_url.strip(),
        "r2_access_key_id": body.access_key_id.strip(),
        "r2_secret_access_key": body.secret_access_key.strip(),
        "r2_bucket_name": body.bucket_name.strip(),
        "r2_region": (body.region or "auto").strip() or "auto",
    }
    for key, value in mapping.items():
        if not value:
            continue
        result = await db.execute(select(SettingsRow).where(SettingsRow.key == key))
        row = result.scalar_one_or_none()
        enc = encrypt_secret(value)
        if row:
            row.value_encrypted = enc
        else:
            db.add(SettingsRow(key=key, value_encrypted=enc))
    await db.commit()
    cfg = await load_r2_settings(db)
    return {"ok": True, **r2_public_status(cfg)}


@router.post("/sync-recorder-cookies")
async def sync_recorder_cookies_endpoint(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return await sync_recorder_cookies(db)


@router.put("")
async def put_settings(
    body: SettingPut,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    result = await db.execute(select(SettingsRow).where(SettingsRow.key == body.key))
    row = result.scalar_one_or_none()
    enc = encrypt_secret(body.value)
    if row:
        row.value_encrypted = enc
    else:
        db.add(SettingsRow(key=body.key, value_encrypted=enc))
    await db.commit()
    if body.key in ("douyin_cookie", "kuaishou_cookie"):
        await sync_recorder_cookies(db)
    masked = "***" if body.key in SECRET_KEYS else body.value
    return {"key": body.key, "value": masked}
