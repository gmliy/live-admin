from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import StoragePolicy, User
from app.models.entities import StorageLocation
from app.security import get_current_user

router = APIRouter(prefix="/storage-policies", tags=["storage"])


class PolicyIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    location: StorageLocation
    disk_high_watermark_gb: float = 50.0
    disk_low_watermark_gb: float = 40.0
    is_default: bool = False


@router.get("")
async def list_policies(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    result = await db.execute(select(StoragePolicy).order_by(StoragePolicy.id))
    pols = result.scalars().all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "location": p.location.value,
            "disk_high_watermark_gb": p.disk_high_watermark_gb,
            "disk_low_watermark_gb": p.disk_low_watermark_gb,
            "is_default": p.is_default,
        }
        for p in pols
    ]


@router.post("", status_code=201)
async def create_policy(
    body: PolicyIn,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if body.is_default:
        await db.execute(update(StoragePolicy).values(is_default=False))
    pol = StoragePolicy(**body.model_dump())
    db.add(pol)
    await db.commit()
    await db.refresh(pol)
    return {"id": pol.id, **body.model_dump(), "location": body.location.value}


@router.post("/ensure-default")
async def ensure_default_policy(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    result = await db.execute(select(StoragePolicy).where(StoragePolicy.is_default.is_(True)))
    if result.scalar_one_or_none():
        return {"ok": True}
    from app.config import get_settings

    s = get_settings()
    pol = StoragePolicy(
        name="default",
        location=StorageLocation(s.default_storage_policy),
        disk_high_watermark_gb=float(s.disk_high_watermark_gb),
        disk_low_watermark_gb=float(s.disk_low_watermark_gb),
        is_default=True,
    )
    db.add(pol)
    await db.commit()
    return {"ok": True, "id": pol.id}
