from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import SettingsRow, User
from app.security import decrypt_secret, encrypt_secret, get_current_user

router = APIRouter(prefix="/settings", tags=["settings"])

SECRET_KEYS = frozenset({"douyin_cookie", "kuaishou_cookie", "r2_secret_access_key"})


class SettingPut(BaseModel):
    key: str
    value: str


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
    masked = "***" if body.key in SECRET_KEYS else body.value
    return {"key": body.key, "value": masked}
