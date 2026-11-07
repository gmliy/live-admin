from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import UploadJob, User
from app.models.entities import UploadStatus
from app.security import get_current_user
from app.services.upload import process_upload_job

router = APIRouter(prefix="/uploads", tags=["uploads"])


@router.get("")
async def list_uploads(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    result = await db.execute(select(UploadJob).order_by(UploadJob.id.desc()).limit(200))
    jobs = result.scalars().all()
    return [
        {
            "id": j.id,
            "file_id": j.file_id,
            "status": j.status.value,
            "retry_count": j.retry_count,
            "last_error": j.last_error,
            "created_at": j.created_at,
            "updated_at": j.updated_at,
        }
        for j in jobs
    ]


@router.post("/{job_id}/retry")
async def retry_upload(
    job_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    job = await db.get(UploadJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Not found")
    job.status = UploadStatus.pending
    job.last_error = None
    await db.commit()
    await process_upload_job(db, job)
    await db.refresh(job)
    return {
        "id": job.id,
        "status": job.status.value,
        "retry_count": job.retry_count,
        "last_error": job.last_error,
    }
