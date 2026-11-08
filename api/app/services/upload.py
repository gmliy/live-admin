import asyncio
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import RecordingFile, SettingsRow, StoragePolicy, Streamer, UploadJob
from app.models.entities import StorageLocation, UploadStatus
from app.services.events import publish
from app.db import async_session
from app.services.file_serve import resolve_recording_path
from app.services.r2 import client_for_config, object_key_for_file
from app.services.r2_config import load_r2_settings

_upload_sem: asyncio.Semaphore | None = None
_last_upload_end = 0.0


def _get_sem() -> asyncio.Semaphore:
    global _upload_sem
    if _upload_sem is None:
        _upload_sem = asyncio.Semaphore(get_settings().upload_concurrency)
    return _upload_sem


async def _rate_wait(bytes_count: int) -> None:
    global _last_upload_end
    settings = get_settings()
    mbps = settings.upload_rate_limit_mbps
    if mbps <= 0:
        return
    bytes_per_sec = mbps * 1024 * 1024
    need = bytes_count / bytes_per_sec
    elapsed = time.monotonic() - _last_upload_end
    if need > elapsed:
        await asyncio.sleep(need - elapsed)
    _last_upload_end = time.monotonic()


async def _default_policy(db: AsyncSession) -> StorageLocation:
    result = await db.execute(select(StoragePolicy).where(StoragePolicy.is_default.is_(True)))
    pol = result.scalar_one_or_none()
    if pol:
        return pol.location
    raw = get_settings().default_storage_policy
    try:
        return StorageLocation(raw)
    except ValueError:
        return StorageLocation.both


def _multipart_upload(
    client,
    bucket: str,
    key: str,
    path: Path,
    on_progress: Callable[[int, int], None] | None = None,
) -> str:
    size = path.stat().st_size
    if on_progress:
        on_progress(0, size)
    if size < 8 * 1024 * 1024:
        with path.open("rb") as f:
            client.put_object(Bucket=bucket, Key=key, Body=f)
        if on_progress:
            on_progress(size, size)
        head = client.head_object(Bucket=bucket, Key=key)
        return head.get("ETag", "")

    mpu = client.create_multipart_upload(Bucket=bucket, Key=key)
    upload_id = mpu["UploadId"]
    parts = []
    part = 1
    chunk = 8 * 1024 * 1024
    uploaded = 0
    try:
        with path.open("rb") as f:
            while True:
                data = f.read(chunk)
                if not data:
                    break
                resp = client.upload_part(
                    Bucket=bucket,
                    Key=key,
                    PartNumber=part,
                    UploadId=upload_id,
                    Body=data,
                )
                uploaded += len(data)
                if on_progress:
                    on_progress(uploaded, size)
                parts.append({"ETag": resp["ETag"], "PartNumber": part})
                part += 1
        result = client.complete_multipart_upload(
            Bucket=bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={"Parts": parts},
        )
        return result.get("ETag", "")
    except Exception:
        client.abort_multipart_upload(Bucket=bucket, Key=key, UploadId=upload_id)
        raise


async def _set_upload_progress(job_id: int, uploaded: int, total: int) -> None:
    async with async_session() as db:
        job = await db.get(UploadJob, job_id)
        if not job:
            return
        job.bytes_total = total
        job.bytes_uploaded = uploaded
        job.updated_at = datetime.now(timezone.utc)
        await db.commit()


async def enqueue_upload(db: AsyncSession, file_id: int, *, user_initiated: bool = True) -> UploadJob | None:
    if not user_initiated and not get_settings().auto_upload_on_seal:
        return None
    result = await db.execute(
        select(UploadJob).where(UploadJob.file_id == file_id).order_by(UploadJob.id.desc()).limit(1)
    )
    existing = result.scalar_one_or_none()
    if existing:
        if existing.status in (UploadStatus.pending, UploadStatus.uploading):
            if user_initiated:
                existing.user_initiated = True
                return existing
            return None
        if existing.status == UploadStatus.done:
            return None
        if existing.status == UploadStatus.failed:
            existing.status = UploadStatus.pending
            existing.last_error = None
            existing.bytes_uploaded = None
            existing.bytes_total = None
            existing.user_initiated = user_initiated
            return existing
    job = UploadJob(file_id=file_id, user_initiated=user_initiated)
    db.add(job)
    return job


async def _fail_upload_job(db: AsyncSession, job: UploadJob, message: str, *, bump_retry: bool = False) -> None:
    job.status = UploadStatus.failed
    job.last_error = message
    if bump_retry:
        job.retry_count += 1
    job.updated_at = datetime.now(timezone.utc)
    await db.commit()


async def process_upload_job(db: AsyncSession, job: UploadJob) -> None:
    settings = get_settings()
    if not job.user_initiated and not settings.auto_upload_on_seal:
        await _fail_upload_job(db, job, "非手动上传任务已停用，请在文件库勾选后上传")
        return
    cfg = await load_r2_settings(db)
    client, bucket = client_for_config(cfg)
    if not client:
        await _fail_upload_job(
            db,
            job,
            "R2 未配置：请在设置页填写 Cloudflare R2",
            bump_retry=True,
        )
        return

    rec = await db.get(RecordingFile, job.file_id)
    if not rec or not rec.sealed:
        await _fail_upload_job(db, job, "文件未封口或不存在")
        return

    try:
        path = resolve_recording_path(rec.path)
    except HTTPException:
        await _fail_upload_job(db, job, "本地录制文件不存在或路径无效")
        return

    async with _get_sem():
        try:
            job.status = UploadStatus.uploading
            total = path.stat().st_size
            job.bytes_total = total
            job.bytes_uploaded = 0
            job.last_error = None
            await db.commit()
            streamer_name: str | None = None
            if rec.streamer_id:
                streamer = await db.get(Streamer, rec.streamer_id)
                streamer_name = streamer.name if streamer else None
            key = object_key_for_file(
                path.name,
                streamer_name=streamer_name,
                db_path=rec.path,
            )
            loop = asyncio.get_running_loop()
            job_id = job.id

            def on_progress(uploaded: int, total_bytes: int) -> None:
                asyncio.run_coroutine_threadsafe(_set_upload_progress(job_id, uploaded, total_bytes), loop)

            await _rate_wait(total)
            etag = await asyncio.to_thread(_multipart_upload, client, bucket, key, path, on_progress)
            if etag and rec.checksum_sha256:
                pass
            job.status = UploadStatus.done
            job.bytes_uploaded = job.bytes_total
            policy = await _default_policy(db)
            if policy == StorageLocation.r2:
                path.unlink(missing_ok=True)
                rec.storage_location = StorageLocation.r2
            elif policy == StorageLocation.both:
                rec.storage_location = StorageLocation.both
            else:
                rec.storage_location = StorageLocation.both
            await publish("upload.done", {"job_id": job.id, "file_id": rec.id, "key": key})
        except Exception as exc:
            job.retry_count += 1
            job.last_error = str(exc)[:500]
            if job.retry_count >= settings.upload_max_retries:
                job.status = UploadStatus.failed
            else:
                job.status = UploadStatus.pending
                backoff = min(300, 2**job.retry_count)
                await asyncio.sleep(backoff)
        job.updated_at = datetime.now(timezone.utc)
        await db.commit()


async def recover_stale_uploading_jobs(db: AsyncSession, *, stale_seconds: int = 120) -> int:
    """Upload jobs can stick on uploading if the process died mid-transfer."""
    from datetime import timedelta

    cutoff = datetime.now(timezone.utc) - timedelta(seconds=stale_seconds)
    result = await db.execute(
        select(UploadJob).where(
            UploadJob.status == UploadStatus.uploading,
            UploadJob.updated_at < cutoff,
        )
    )
    n = 0
    for job in result.scalars().all():
        job.status = UploadStatus.pending
        job.last_error = (job.last_error or "")[:400] or "上传中断，已自动重试"
        job.updated_at = datetime.now(timezone.utc)
        n += 1
    if n:
        await db.commit()
    return n


async def process_pending_uploads(db: AsyncSession) -> int:
    await recover_stale_uploading_jobs(db)
    result = await db.execute(
        select(UploadJob)
        .where(
            UploadJob.status == UploadStatus.pending,
            UploadJob.user_initiated.is_(True),
        )
        .order_by(UploadJob.id)
        .limit(10)
    )
    jobs = list(result.scalars().all())
    for job in jobs:
        await process_upload_job(db, job)
    return len(jobs)
