from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import RecordingFile, StoragePolicy
from app.models.entities import StorageLocation
from app.services.events import publish


def _recordings_size_gb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    return total / (1024**3)


async def _watermarks(db: AsyncSession) -> tuple[float, float]:
    result = await db.execute(select(StoragePolicy).where(StoragePolicy.is_default.is_(True)))
    pol = result.scalar_one_or_none()
    if pol:
        return pol.disk_high_watermark_gb, pol.disk_low_watermark_gb
    s = get_settings()
    return float(s.disk_high_watermark_gb), float(s.disk_low_watermark_gb)


async def enforce_disk_watermark(db: AsyncSession) -> int:
    settings = get_settings()
    root = Path(settings.recordings_dir)
    if not root.exists():
        return 0
    high, low = await _watermarks(db)
    freed = 0
    while _recordings_size_gb(root) > high:
        result = await db.execute(
            select(RecordingFile)
            .where(
                RecordingFile.sealed.is_(True),
                RecordingFile.storage_location.in_([StorageLocation.r2, StorageLocation.both]),
            )
            .order_by(RecordingFile.sealed_at.asc())
            .limit(1)
        )
        rec = result.scalar_one_or_none()
        if not rec:
            break
        path = Path(rec.path)
        if path.is_file():
            path.unlink(missing_ok=True)
            freed += 1
        if rec.storage_location == StorageLocation.both:
            rec.storage_location = StorageLocation.r2
        await db.commit()
        await publish("file.local_pruned", {"file_id": rec.id})
        if _recordings_size_gb(root) <= low:
            break
    return freed
