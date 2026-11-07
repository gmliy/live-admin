import shutil
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_db
from app.models import RecordingFile, Streamer, UploadJob, User
from app.models.entities import UploadStatus
from app.security import get_current_user

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/stats")
async def system_stats(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    settings = get_settings()
    root = Path(settings.recordings_dir)
    disk = shutil.disk_usage(root if root.exists() else Path("/"))
    streamers = await db.scalar(select(func.count()).select_from(Streamer))
    files = await db.scalar(select(func.count()).select_from(RecordingFile))
    uploads_pending = await db.scalar(
        select(func.count()).select_from(UploadJob).where(UploadJob.status == UploadStatus.pending)
    )
    uploads_failed = await db.scalar(
        select(func.count()).select_from(UploadJob).where(UploadJob.status == UploadStatus.failed)
    )
    return {
        "disk_total_bytes": disk.total,
        "disk_used_bytes": disk.used,
        "disk_free_bytes": disk.free,
        "streamers": streamers or 0,
        "files": files or 0,
        "uploads_pending": uploads_pending or 0,
        "uploads_failed": uploads_failed or 0,
    }
