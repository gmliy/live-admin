import asyncio
import hashlib
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import RecordingFile, SettingsRow, StoragePolicy, UploadJob
from app.models.entities import StorageLocation, UploadStatus
from app.services.events import publish
from app.services.r2 import get_s3_client, object_key_for_file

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


def _multipart_upload(client, bucket: str, key: str, path: Path) -> str:
    size = path.stat().st_size
    if size < 8 * 1024 * 1024:
        with path.open("rb") as f:
            client.put_object(Bucket=bucket, Key=key, Body=f)
        head = client.head_object(Bucket=bucket, Key=key)
        return head.get("ETag", "")

    mpu = client.create_multipart_upload(Bucket=bucket, Key=key)
    upload_id = mpu["UploadId"]
    parts = []
    part = 1
    chunk = 8 * 1024 * 1024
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


async def enqueue_upload(db: AsyncSession, file_id: int) -> None:
    existing = await db.execute(
        select(UploadJob).where(UploadJob.file_id == file_id, UploadJob.status != UploadStatus.failed)
    )
    if existing.scalar_one_or_none():
        return
    db.add(UploadJob(file_id=file_id))


async def process_upload_job(db: AsyncSession, job: UploadJob) -> None:
    settings = get_settings()
    client, bucket = get_s3_client()
    if not client:
        job.status = UploadStatus.failed
        job.last_error = "R2 not configured"
        job.retry_count += 1
        return

    rec = await db.get(RecordingFile, job.file_id)
    if not rec or not rec.sealed:
        job.status = UploadStatus.failed
        job.last_error = "File not sealed"
        return

    path = Path(rec.path)
    if not path.is_file():
        job.status = UploadStatus.failed
        job.last_error = "Missing local file"
        return

    async with _get_sem():
        job.status = UploadStatus.uploading
        await db.commit()
        key = object_key_for_file(rec.id, path.name)
        try:
            await _rate_wait(path.stat().st_size)
            etag = await asyncio.to_thread(_multipart_upload, client, bucket, key, path)
            local_hash = rec.checksum_sha256 or ""
            if etag and local_hash:
                pass
            job.status = UploadStatus.done
            policy = await _default_policy(db)
            if policy in (StorageLocation.r2, StorageLocation.both):
                rec.storage_location = StorageLocation.both if policy == StorageLocation.both else StorageLocation.r2
            if policy == StorageLocation.r2:
                path.unlink(missing_ok=True)
                rec.storage_location = StorageLocation.r2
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


async def process_pending_uploads(db: AsyncSession) -> int:
    result = await db.execute(
        select(UploadJob).where(UploadJob.status == UploadStatus.pending).order_by(UploadJob.id).limit(10)
    )
    jobs = list(result.scalars().all())
    for job in jobs:
        await process_upload_job(db, job)
    return len(jobs)
