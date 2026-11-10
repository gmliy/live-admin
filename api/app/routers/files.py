import logging
import time
from pathlib import Path

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import async_session, get_db
from app.models import RecordingFile, Streamer, UploadJob, User
from app.security import get_current_user, optional_current_user
from app.services.download_sign import (
    build_public_download_url,
    build_relative_download_path,
    expires_at_iso,
    public_base_url,
    sign_download,
    verify_download,
)
from app.services.file_serve import file_download_response, resolve_recording_path
from app.models.entities import StorageLocation, UploadStatus
from app.services.r2 import client_for_config
from app.services.r2_config import load_r2_settings
from app.services.r2_playback import (
    recording_object_key,
    r2_download_response,
    r2_object_exists,
    try_presign_recording,
)
from app.services.scanner import local_media_present
from app.services.scanner_state import disk_media_counts, run_full_scan, state as scanner_state
from app.services.upload import enqueue_upload, process_pending_uploads

router = APIRouter(prefix="/files", tags=["files"])
logger = logging.getLogger("live_admin.files")


class DownloadLinkIn(BaseModel):
    ttl_hours: int = Field(default=24, ge=1, le=168)
    inline: bool = False
    source: Literal["auto", "local", "r2"] = "auto"


class DownloadLinkOut(BaseModel):
    url: str
    playback_url: str
    expires_at: str
    source: Literal["local", "r2"] = "local"
    playback_fallback_url: str | None = None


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
    recordings_in_progress_count: int = 0


def _scanner_payload() -> dict:
    s = scanner_state
    counts = disk_media_counts()
    return {
        "scanner_last_run": s.last_run.isoformat() if s.last_run else None,
        "scanner_last_error": s.last_error,
        "recordings_dir": s.recordings_dir or get_settings().recordings_dir,
        "recordings_dir_file_count": counts["ready"],
        "recordings_in_progress_count": counts["recording"],
    }


@router.get("/scanner-status")
async def scanner_status(_: User = Depends(get_current_user)):
    return _scanner_payload()


async def _process_upload_queue_once() -> None:
    async with async_session() as db:
        try:
            await process_pending_uploads(db)
        except Exception:
            logger.exception("background upload processing failed")


@router.post("/enqueue-upload", response_model=EnqueueUploadOut)
async def enqueue_files_upload(
    body: EnqueueUploadIn,
    background_tasks: BackgroundTasks,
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
    if job_ids:
        background_tasks.add_task(_process_upload_queue_once)
    return EnqueueUploadOut(queued=len(job_ids), job_ids=job_ids, skipped=skipped)


@router.post("/rescan", response_model=RescanOut)
async def rescan_files(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    n = await run_full_scan(db)
    payload = _scanner_payload()
    return RescanOut(
        ingested=n,
        scanner_last_run=payload["scanner_last_run"],
        scanner_last_error=payload["scanner_last_error"],
        recordings_dir=payload["recordings_dir"],
        recordings_dir_file_count=payload["recordings_dir_file_count"],
        recordings_in_progress_count=payload["recordings_in_progress_count"],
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
    paths = {f.path for f in files}
    root = Path(get_settings().recordings_dir).resolve()

    def hide_ts_duplicate(rec: RecordingFile) -> bool:
        if not rec.path.lower().endswith(".ts"):
            return True
        mp4_rel = rec.path[:-3] + ".mp4"
        if mp4_rel in paths:
            return False
        mp4_disk = (root / mp4_rel).resolve()
        try:
            mp4_disk.relative_to(root)
        except ValueError:
            return True
        return not (mp4_disk.is_file() and mp4_disk.stat().st_size > 0)

    def row_visible(rec: RecordingFile) -> bool:
        if not hide_ts_duplicate(rec):
            return False
        if rec.storage_location == StorageLocation.local and not local_media_present(rec.path, root):
            return False
        return True

    return [
        {
            "id": f.id,
            "streamer_id": f.streamer_id,
            "display_name": Path(f.path).name,
            "path": f.path,
            "is_mp4": f.path.lower().endswith(".mp4"),
            "size_bytes": f.size_bytes,
            "storage_location": f.storage_location.value,
            "checksum_sha256": f.checksum_sha256,
            "sealed": f.sealed,
            "sealed_at": f.sealed_at,
            "created_at": f.created_at,
        }
        for f in files
        if row_visible(f)
    ]


def _local_recording_available(rec: RecordingFile) -> bool:
    try:
        resolve_recording_path(rec.path)
        return True
    except HTTPException:
        return False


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

    expires_in = body.ttl_hours * 3600
    exp = int(time.time()) + expires_in
    local_ok = _local_recording_available(rec)
    on_cloud = rec.storage_location in (StorageLocation.r2, StorageLocation.both)

    want_r2 = body.source == "r2" or (
        body.source == "auto" and on_cloud and (body.inline or not local_ok or rec.storage_location == StorageLocation.r2)
    )
    if body.source == "local":
        want_r2 = False

    if want_r2:
        if not on_cloud and body.source == "r2":
            raise HTTPException(status_code=404, detail="文件未上传到 R2")
        direct = await try_presign_recording(db, rec, expires_in=expires_in, inline=True)
        if direct:
            sig = sign_download(file_id, exp, variant="r2")
            proto = request.headers.get("x-forwarded-proto")
            host = request.headers.get("x-forwarded-host") or request.headers.get("host")
            proxy_rel = build_relative_download_path(
                file_id, exp, sig, inline=body.inline, variant="r2"
            )
            if body.inline:
                # Primary: client ↔ R2 directly (does not use VPS egress). Fallback: API proxy.
                url = f"{public_base_url(proto, host)}{proxy_rel}"
                return DownloadLinkOut(
                    url=url,
                    playback_url=direct,
                    playback_fallback_url=proxy_rel,
                    expires_at=expires_at_iso(exp),
                    source="r2",
                )
            attach = await try_presign_recording(db, rec, expires_in=expires_in, inline=False) or direct
            return DownloadLinkOut(
                url=attach,
                playback_url=attach,
                playback_fallback_url=f"{public_base_url(proto, host)}{proxy_rel}",
                expires_at=expires_at_iso(exp),
                source="r2",
            )
        if body.source == "r2" or rec.storage_location == StorageLocation.r2:
            raise HTTPException(status_code=404, detail="R2 上未找到该文件，请重新上传")
        if not local_ok:
            raise HTTPException(status_code=404, detail="File not available")

    if not local_ok:
        raise HTTPException(status_code=404, detail="本地文件不存在，若已上传 R2 请将 source 设为 auto 或 r2")

    sig = sign_download(file_id, exp)
    proto = request.headers.get("x-forwarded-proto")
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    inline = body.inline
    playback_url = build_relative_download_path(file_id, exp, sig, inline=inline)
    url = build_public_download_url(file_id, exp, forwarded_proto=proto, forwarded_host=host, inline=inline)
    return DownloadLinkOut(
        url=url,
        playback_url=playback_url,
        expires_at=expires_at_iso(exp),
        source="local",
    )


@router.get("/{file_id}/download")
async def download_file(
    file_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    exp: int | None = Query(None),
    sig: str | None = Query(None),
    inline: bool = Query(False),
    variant: str = Query("local", pattern="^(local|r2)$"),
    user: User | None = Depends(optional_current_user),
):
    if user is None:
        if exp is None or not sig:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
        if not verify_download(file_id, exp, sig, variant=variant):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired link")

    rec = await db.get(RecordingFile, file_id)
    if not rec or not rec.sealed:
        raise HTTPException(status_code=404, detail="File not available")

    if variant == "r2":
        if rec.storage_location not in (StorageLocation.r2, StorageLocation.both):
            raise HTTPException(status_code=404, detail="File not on R2")
        cfg = await load_r2_settings(db)
        client, bucket = client_for_config(cfg)
        if not client or not bucket:
            raise HTTPException(status_code=503, detail="R2 not configured")
        key = await recording_object_key(db, rec)
        if not r2_object_exists(client, bucket, key):
            raise HTTPException(status_code=404, detail="R2 object missing")
        return r2_download_response(
            client,
            bucket,
            key,
            request,
            filename=Path(rec.path).name,
            inline=inline,
        )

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
    inline: bool = Query(False),
):
    rec = await db.get(RecordingFile, file_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Not found")
    url = await try_presign_recording(db, rec, expires_in=expires_in, inline=inline)
    if not url:
        raise HTTPException(status_code=404, detail="R2 上未找到该文件或 R2 未配置")
    return {"url": url, "expires_in": expires_in}
