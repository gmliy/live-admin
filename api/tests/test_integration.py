import asyncio

import boto3
import pytest
from moto import mock_aws

from app.models.entities import Platform, Streamer


@pytest.mark.asyncio
async def test_fake_recorder_pipeline(client, auth_headers, tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.services.scanner import ingest_sealed_files
    from app.services.upload import process_pending_uploads

    rec = tmp_path / "downloads"
    (rec / "抖音直播" / "测试主播").mkdir(parents=True)
    monkeypatch.setenv("RECORDINGS_DIR", str(rec))
    monkeypatch.setenv("SEAL_IDLE_SECONDS", "0")
    monkeypatch.setenv("DEFAULT_STORAGE_POLICY", "r2")
    get_settings.cache_clear()

    bucket = "pipe-bucket"
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket=bucket)
        monkeypatch.setenv("R2_ENDPOINT_URL", "https://s3.us-east-1.amazonaws.com")
        monkeypatch.setenv("R2_ACCESS_KEY_ID", "testing")
        monkeypatch.setenv("R2_SECRET_ACCESS_KEY", "testing")
        monkeypatch.setenv("R2_BUCKET_NAME", bucket)
        monkeypatch.setenv("R2_REGION", "us-east-1")
        get_settings.cache_clear()
        from app.services.r2 import get_s3_client


        async with async_session() as db:
            db.add(Streamer(name="测试主播", platform=Platform.douyin, url="https://x", quality="origin"))
            await db.commit()

        f = rec / "抖音直播" / "测试主播" / "测试主播_2026-01-01_00-00-00_000.ts"
        f.write_bytes(b"segment-data")
        await asyncio.sleep(0.05)

        async with async_session() as db:
            await ingest_sealed_files(db)
            assert await ingest_sealed_files(db) >= 1

        files_list = await client.get("/files", headers=auth_headers)
        file_id = files_list.json()[0]["id"]
        enq = await client.post(
            "/files/enqueue-upload",
            headers=auth_headers,
            json={"file_ids": [file_id]},
        )
        assert enq.status_code == 200

        async with async_session() as db:
            await process_pending_uploads(db)

        files = await client.get("/files", headers=auth_headers)
        assert files.status_code == 200
        assert len(files.json()) >= 1
        assert not f.exists()
