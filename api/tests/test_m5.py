import pytest
from sqlalchemy import select

from app.models.entities import Platform, RecordingFile, StorageLocation, StoragePolicy, Streamer


@pytest.mark.asyncio
async def test_system_stats(client, auth_headers):
    resp = await client.get("/system/stats", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "disk_used_bytes" in data
    assert "streamers" in data


@pytest.mark.asyncio
async def test_settings_mask_secrets(client, auth_headers):
    put = await client.put("/settings", headers=auth_headers, json={"key": "douyin_cookie", "value": "secret-cookie"})
    assert put.status_code == 200
    assert put.json()["value"] == "***"
    get = await client.get("/settings", headers=auth_headers)
    assert get.json().get("douyin_cookie") == "***"
    assert "secret-cookie" not in get.text


@pytest.mark.asyncio
async def test_disk_cleanup_prunes_local_r2_files(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.services.cleanup import enforce_disk_watermark

    rec_dir = tmp_path / "recordings"
    rec_dir.mkdir()
    monkeypatch.setenv("RECORDINGS_DIR", str(rec_dir))
    monkeypatch.setenv("DISK_HIGH_WATERMARK_GB", "0.000001")
    monkeypatch.setenv("DISK_LOW_WATERMARK_GB", "0")
    get_settings.cache_clear()

    fpath = rec_dir / "old.ts"
    fpath.write_bytes(b"x" * 1024)

    async with async_session() as db:
        db.add(
            StoragePolicy(
                name="default",
                location=StorageLocation.r2,
                disk_high_watermark_gb=0.0000001,
                disk_low_watermark_gb=0.0000001,
                is_default=True,
            )
        )
        s = Streamer(name="S", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        db.add(
            RecordingFile(
                streamer_id=s.id,
                path=str(fpath),
                size_bytes=1024,
                storage_location=StorageLocation.r2,
                sealed=True,
            )
        )
        await db.commit()

    async with async_session() as db:
        n = await enforce_disk_watermark(db)
        assert n >= 1
        assert not fpath.exists()
