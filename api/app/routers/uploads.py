from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_db
from app.models import UploadJob, User
from app.models.entities import UploadStatus
from app.security import get_current_user
from app.services.upload import process_upload_job
from app.services.upload_labels import progress_percent, upload_status_zh

router = APIRouter(prefix="/uploads", tags=["uploads"])


@router.get("")
async def list_uploads(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    filter: str = Query("all", pattern="^(all|active|done|failed)$"),
):
    q = select(UploadJob).options(selectinload(UploadJob.file)).order_by(UploadJob.id.desc()).limit(200)
    if filter == "active":
        q = q.where(UploadJob.status.in_([UploadStatus.pending, UploadStatus.uploading]))
    elif filter == "done":
        q = q.where(UploadJob.status == UploadStatus.done)
    elif filter == "failed":
        q = q.where(UploadJob.status == UploadStatus.failed)
    result = await db.execute(q)
    jobs = result.scalars().all()
    return [
        {
            "id": j.id,
            "file_id": j.file_id,
            "file_name": (j.file.path.rsplit("/", 1)[-1] if j.file else str(j.file_id)),
            "size_bytes": j.bytes_total or (j.file.size_bytes if j.file else 0),
            "bytes_uploaded": j.bytes_uploaded or 0,
            "bytes_total": j.bytes_total or (j.file.size_bytes if j.file else 0),
            "progress_percent": progress_percent(j.bytes_uploaded, j.bytes_total, j.status),
            "status": j.status.value,
            "status_label": upload_status_zh(j.status),
            "success": j.status == UploadStatus.done,
            "retry_count": j.retry_count,
            "last_error": j.last_error,
            "created_at": j.created_at,
            "updated_at": j.updated_at,
        }
        for j in jobs
    ]


@router.delete("/{job_id}")
async def delete_upload_job(
    job_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    job = await db.get(UploadJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在")
    if job.status == UploadStatus.uploading:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="上传进行中，请稍后再删除")
    await db.delete(job)
    await db.commit()
    return {"ok": True}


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
    job.user_initiated = True
    job.last_error = None
    job.bytes_uploaded = None
    job.bytes_total = None
    await db.commit()
    await process_upload_job(db, job)
    await db.refresh(job)
    return {
        "id": job.id,
        "status": job.status.value,
        "status_label": upload_status_zh(job.status),
        "progress_percent": progress_percent(job.bytes_uploaded, job.bytes_total, job.status),
        "retry_count": job.retry_count,
        "last_error": job.last_error,
    }
