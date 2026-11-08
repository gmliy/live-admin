from unittest.mock import AsyncMock, patch

import pytest

from app.models.entities import Platform, RecordingFile, StorageLocation, Streamer


@pytest.fixture
def sealed_file_in_recordings(tmp_path, monkeypatch):
    from app.config import get_settings

    rec_root = tmp_path / "recordings"
    rec_root.mkdir()
    inner = rec_root / "抖音直播" / "主播"
    inner.mkdir(parents=True)
    fpath = inner / "测试_000.ts"
    fpath.write_bytes(b"0123456789abcdef")

    monkeypatch.setenv("RECORDINGS_DIR", str(rec_root))
    monkeypatch.setenv("DOWNLOAD_SIGNING_KEY", "test-download-key")
    monkeypatch.setenv("PUBLIC_DOWNLOAD_BASE_URL", "https://s.gitxx.xyz")
    get_settings.cache_clear()
    return fpath


@pytest.mark.asyncio
async def test_download_link_uses_r2_for_preview_when_on_cloud(client, auth_headers, sealed_file_in_recordings):
    from app.db import async_session

    fpath = sealed_file_in_recordings
    async with async_session() as db:
        s = Streamer(name="主播", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(
            streamer_id=s.id,
            path=str(fpath),
            size_bytes=16,
            storage_location=StorageLocation.both,
            sealed=True,
        )
        db.add(rec)
        await db.commit()
        fid = rec.id

    fake_url = "https://bucket.r2.cloudflarestorage.com/recordings/x.mp4?X-Amz-Signature=abc"

    with patch("app.routers.files.try_presign_recording", new_callable=AsyncMock, return_value=fake_url):
        resp = await client.post(
            f"/files/{fid}/download-link",
            headers=auth_headers,
            json={"ttl_hours": 1, "inline": True, "source": "auto"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "r2"
    assert data["playback_url"].startswith("https://")
    assert data["playback_fallback_url"] and data["playback_fallback_url"].startswith("/api/files/")
    assert "variant=r2" in data["playback_fallback_url"]


@pytest.mark.asyncio
async def test_download_link_local_when_only_local(client, auth_headers, sealed_file_in_recordings):
    from app.db import async_session

    fpath = sealed_file_in_recordings
    async with async_session() as db:
        s = Streamer(name="主播", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(
            streamer_id=s.id,
            path="抖音直播/主播/测试_000.ts",
            size_bytes=16,
            storage_location=StorageLocation.local,
            sealed=True,
        )
        db.add(rec)
        await db.commit()
        fid = rec.id

    resp = await client.post(
        f"/files/{fid}/download-link",
        headers=auth_headers,
        json={"ttl_hours": 1, "inline": True, "source": "auto"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "local"
    assert data["playback_url"].startswith("/api/files/")
