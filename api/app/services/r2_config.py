"""R2 credentials from DB settings with .env fallback."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import SettingsRow
from app.security import decrypt_secret

_R2_KEYS = (
    "r2_endpoint_url",
    "r2_access_key_id",
    "r2_secret_access_key",
    "r2_bucket_name",
    "r2_region",
)

_SECRET = frozenset({"r2_secret_access_key"})


@dataclass
class R2Config:
    endpoint_url: str
    access_key_id: str
    secret_access_key: str
    bucket_name: str
    region: str

    @property
    def configured(self) -> bool:
        return bool(self.endpoint_url and self.bucket_name and self.access_key_id and self.secret_access_key)


async def load_r2_settings(db: AsyncSession | None) -> R2Config:
    s = get_settings()
    vals = {
        "r2_endpoint_url": s.r2_endpoint_url,
        "r2_access_key_id": s.r2_access_key_id,
        "r2_secret_access_key": s.r2_secret_access_key,
        "r2_bucket_name": s.r2_bucket_name,
        "r2_region": s.r2_region or "auto",
    }
    if db is not None:
        result = await db.execute(select(SettingsRow).where(SettingsRow.key.in_(_R2_KEYS)))
        for row in result.scalars():
            plain = decrypt_secret(row.value_encrypted).strip()
            if plain:
                vals[row.key] = plain
    return R2Config(
        endpoint_url=vals["r2_endpoint_url"].strip(),
        access_key_id=vals["r2_access_key_id"].strip(),
        secret_access_key=vals["r2_secret_access_key"].strip(),
        bucket_name=vals["r2_bucket_name"].strip(),
        region=(vals["r2_region"] or "auto").strip() or "auto",
    )


def r2_public_status(cfg: R2Config) -> dict:
    return {
        "configured": cfg.configured,
        "endpoint_url": cfg.endpoint_url,
        "bucket_name": cfg.bucket_name,
        "region": cfg.region,
        "access_key_id": (cfg.access_key_id[:4] + "…") if len(cfg.access_key_id) > 4 else ("***" if cfg.access_key_id else ""),
        "has_secret": bool(cfg.secret_access_key),
    }
