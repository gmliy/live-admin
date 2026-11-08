import logging
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_db
from app.models import RecordingFile, Streamer, UploadJob, User
from app.security import get_current_user, optional_current_user
from app.services.download_sign import build_public_download_url, expires_at_iso, verify_download
from app.services.file_serve import file_download_response, resolve_recording_path
from app.services.r2 import client_for_config, object_key_for_file
from app.services.r2_config import load_r2_settings
from app.models.entities import UploadStatus
from app.services.scanner_state import count_media_files_on_disk, run_full_scan, state as scanner_state
from app.services.upload import enqueue_upload

router = APIRouter(prefix="/files", tags=["files"])
logger = logging.getLogger("live_admin.files")


class DownloadLinkIn(BaseModel):
    ttl_hours: int = Field(default=24, ge=1, le=168)
    inline: bool = False


class DownloadLinkOut(BaseModel):
    url: str
    expires_at: str


class EnqueueUploadIn(BaseModel):
    file_ids: list[int] = Field(min_length=1, max_length=100)


class EnqueueUploadOut(BaseModel):
    queued: int
    job_ids: list[int]
    skipped: list[int]


class RescanOut(BaseModel):
    ingested: int
    scanner_last_run: str | None
    scanner_last_error: str | None
    recordings_dir: str
    recordings_dir_file_count: int


@router.get("/scanner-status")
async def scanner_status(_: User = Depends(get_current_user)):
    s = scanner_state
    return {
        "scanner_last_run": s.last_run.isoformat() if s.last_run else None,
        "scanner_last_error": s.last_error,
        "recordings_dir": s.recordings_dir or get_settings().recordings_dir,
        "recordings_dir_file_count": count_media_files_on_disk(),
    }


@router.post("/enqueue-upload", response_model=EnqueueUploadOut)
async def enqueue_files_upload(
    body: EnqueueUploadIn,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    job_ids: list[int] = []
    skipped: list[int] = []
    for fid in body.file_ids:
        rec = await db.get(RecordingFile, fid)
        if not rec or not rec.sealed:
            skipped.append(fid)
            continue
        job = await enqueue_upload(db, fid)
        if job is None:
            skipped.append(fid)
            continue
        await db.flush()
        job_ids.append(job.id)
    await db.commit()
    return EnqueueUploadOut(queued=len(job_ids), job_ids=job_ids, skipped=skipped)


@router.post("/rescan", response_model=RescanOut)
async def rescan_files(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    n = await run_full_scan(db)
    return RescanOut(
        ingested=n,
        scanner_last_run=scanner_state.last_run.isoformat() if scanner_state.last_run else None,
        scanner_last_error=scanner_state.last_error,
        recordings_dir=scanner_state.recordings_dir or get_settings().recordings_dir,
        recordings_dir_file_count=count_media_files_on_disk(),
    )


@router.delete("/{file_id}")
async def delete_file_record(
    file_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    rec = await db.get(RecordingFile, file_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Not found")
    disk_deleted = False
    disk_error: str | None = None
    try:
        path = resolve_recording_path(rec.path)
        path.unlink(missing_ok=True)
        disk_deleted = True
    except HTTPException:
        logger.warning("delete file_id=%s: recording not on disk path=%s", file_id, rec.path)
        disk_error = "文件在磁盘上不存在或路径无效"
    except OSError as e:
        logger.exception("delete file_id=%s failed to unlink path=%s", file_id, rec.path)
        raise HTTPException(status_code=500, detail="Failed to delete local file") from None

    await db.execute(delete(UploadJob).where(UploadJob.file_id == file_id))
    await db.delete(rec)
    await db.commit()
    out: dict = {"ok": True, "disk_deleted": disk_deleted}
    if disk_error:
        out["warning"] = disk_error
    return out


@router.get("")
async def list_files(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    streamer_id: int | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    q = select(RecordingFile).order_by(RecordingFile.id.desc())
    if streamer_id is not None:
        q = q.where(RecordingFile.streamer_id == streamer_id)
    q = q.offset(offset).limit(limit)
    result = await db.execute(q)
    files = result.scalars().all()
    return [
        {
            "id": f.id,
            "streamer_id": f.streamer_id,
            "display_name": Path(f.path).name,
            "path": Path(f.path).name,
            "size_bytes": f.size_bytes,
            "storage_location": f.storage_location.value,
            "checksum_sha256": f.checksum_sha256,
            "sealed": f.sealed,
            "sealed_at": f.sealed_at,
            "created_at": f.created_at,
        }
        for f in files
    ]


@router.post("/{file_id}/download-link", response_model=DownloadLinkOut)
async def create_download_link(
    file_id: int,
    body: DownloadLinkIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    rec = await db.get(RecordingFile, file_id)
    if not rec or not rec.sealed:
        raise HTTPException(status_code=404, detail="File not available")
    resolve_recording_path(rec.path)
    exp = int(time.time()) + body.ttl_hours * 3600
    url = build_public_download_url(
        file_id,
        exp,
        forwarded_proto=request.headers.get("x-forwarded-proto"),
        forwarded_host=request.headers.get("x-forwarded-host") or request.headers.get("host"),
    )
    if body.inline:
        url = f"{url}&inline=1"
    return DownloadLinkOut(url=url, expires_at=expires_at_iso(exp))


@router.get("/{file_id}/download")
async def download_file(
    file_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    exp: int | None = Query(None),
    sig: str | None = Query(None),
    inline: bool = Query(False),
    user: User | None = Depends(optional_current_user),
):
    if user is None:
        if exp is None or not sig:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
        if not verify_download(file_id, exp, sig):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired link")

    rec = await db.get(RecordingFile, file_id)
    if not rec or not rec.sealed:
        raise HTTPException(status_code=404, detail="File not available")
    path = resolve_recording_path(rec.path)
    return file_download_response(path, request, inline=inline)


@router.get("/{file_id}/stream")
async def stream_file(
    file_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    rec = await db.get(RecordingFile, file_id)
    if not rec or not rec.sealed:
        raise HTTPException(status_code=404, detail="File not available")
    path = resolve_recording_path(rec.path)
    return file_download_response(path, request, inline=True)


@router.get("/{file_id}/presign")
async def presign_r2(
    file_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    expires_in: int = Query(3600, ge=60, le=86400),
):
    rec = await db.get(RecordingFile, file_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Not found")
    cfg = await load_r2_settings(db)
    client, bucket = client_for_config(cfg)
    if not client or not bucket:
        raise HTTPException(status_code=503, detail="R2 not configured")
    streamer_name: str | None = None
    if rec.streamer_id:
        streamer = await db.get(Streamer, rec.streamer_id)
        streamer_name = streamer.name if streamer else None
    key = object_key_for_file(
        Path(rec.path).name,
        streamer_name=streamer_name,
        db_path=rec.path,
    )
    url = client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=expires_in,
    )
    return {"url": url, "expires_in": expires_in}
