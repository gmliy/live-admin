import boto3
import pytest
from moto import mock_aws

from app.models.entities import Platform, RecordingFile, StorageLocation, Streamer, UploadJob, UploadStatus


@pytest.mark.asyncio
async def test_upload_to_mock_r2_and_delete_local(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.services.r2 import get_s3_client
    from app.services.upload import process_upload_job

    bucket = "test-bucket"
    fpath = tmp_path / "clip.ts"
    fpath.write_bytes(b"sealed-segment")

    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket=bucket)

        monkeypatch.setenv("R2_ENDPOINT_URL", "https://s3.us-east-1.amazonaws.com")
        monkeypatch.setenv("R2_ACCESS_KEY_ID", "testing")
        monkeypatch.setenv("R2_SECRET_ACCESS_KEY", "testing")
        monkeypatch.setenv("R2_BUCKET_NAME", bucket)
        monkeypatch.setenv("R2_REGION", "us-east-1")
        monkeypatch.setenv("DEFAULT_STORAGE_POLICY", "r2")
        get_settings.cache_clear()

        async with async_session() as db:
            s = Streamer(name="T", platform=Platform.douyin, url="https://x", quality="origin")
            db.add(s)
            await db.flush()
            rec = RecordingFile(
                streamer_id=s.id,
                path=str(fpath),
                size_bytes=14,
                storage_location=StorageLocation.local,
                checksum_sha256="abc",
                sealed=True,
            )
            db.add(rec)
            await db.flush()
            job = UploadJob(file_id=rec.id, status=UploadStatus.pending)
            db.add(job)
            await db.commit()
            jid = job.id

        async with async_session() as db:
            job = await db.get(UploadJob, jid)
            await process_upload_job(db, job)
            await db.refresh(job)
            assert job.status == UploadStatus.done
            rec = await db.get(RecordingFile, job.file_id)
            assert rec.storage_location == StorageLocation.r2
            assert not fpath.exists()

        client, b = get_s3_client()
        listed = client.list_objects_v2(Bucket=b)
        assert listed.get("KeyCount", 0) >= 1


@pytest.mark.asyncio
async def test_upload_without_r2_marks_job_failed(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.services.upload import process_upload_job

    rec_root = tmp_path / "rec"
    rec_root.mkdir()
    fpath = rec_root / "a.mp4"
    fpath.write_bytes(b"x" * 32)
    monkeypatch.setenv("RECORDINGS_DIR", str(rec_root))
    monkeypatch.setenv("R2_BUCKET_NAME", "")
    get_settings.cache_clear()

    async with async_session() as db:
        rec = RecordingFile(
            streamer_id=None,
            path="a.mp4",
            size_bytes=32,
            storage_location=StorageLocation.local,
            sealed=True,
        )
        db.add(rec)
        await db.flush()
        job = UploadJob(file_id=rec.id, status=UploadStatus.pending, user_initiated=True)
        db.add(job)
        await db.commit()
        jid = job.id

    async with async_session() as db:
        job = await db.get(UploadJob, jid)
        await process_upload_job(db, job)
        await db.refresh(job)
        assert job.status == UploadStatus.failed
        assert "R2" in (job.last_error or "")


@pytest.mark.asyncio
async def test_delete_upload_job(client, auth_headers):
    from app.db import async_session
    from app.models.entities import Platform, RecordingFile, StorageLocation, Streamer, UploadJob, UploadStatus

    async with async_session() as db:
        s = Streamer(name="T", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(
            streamer_id=s.id,
            path="x.mp4",
            size_bytes=1,
            storage_location=StorageLocation.local,
            sealed=True,
        )
        db.add(rec)
        await db.flush()
        job = UploadJob(file_id=rec.id, status=UploadStatus.failed, user_initiated=True)
        db.add(job)
        await db.commit()
        jid = job.id

    resp = await client.delete(f"/uploads/{jid}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
