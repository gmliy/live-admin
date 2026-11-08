import time

import pytest

from app.models.entities import Platform, RecordingFile, StorageLocation, Streamer
from app.services.download_sign import sign_download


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
async def test_signed_download_ok(client, auth_headers, sealed_file_in_recordings):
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
            storage_location=StorageLocation.local,
            sealed=True,
        )
        db.add(rec)
        await db.commit()
        fid = rec.id

    exp = int(time.time()) + 3600
    sig = sign_download(fid, exp)
    resp = await client.get(f"/files/{fid}/download", params={"exp": exp, "sig": sig})
    assert resp.status_code == 200
    assert resp.content == b"0123456789abcdef"
    assert "Accept-Ranges" in resp.headers


@pytest.mark.asyncio
async def test_signed_download_tampered_sig_403(client, auth_headers, sealed_file_in_recordings):
    from app.db import async_session

    fpath = sealed_file_in_recordings
    async with async_session() as db:
        s = Streamer(name="主播", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(streamer_id=s.id, path=str(fpath), size_bytes=1, storage_location=StorageLocation.local, sealed=True)
        db.add(rec)
        await db.commit()
        fid = rec.id

    exp = int(time.time()) + 3600
    resp = await client.get(f"/files/{fid}/download", params={"exp": exp, "sig": "deadbeef"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_signed_download_expired_403(client, sealed_file_in_recordings):
    from app.db import async_session

    fpath = sealed_file_in_recordings
    async with async_session() as db:
        s = Streamer(name="主播", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(streamer_id=s.id, path=str(fpath), size_bytes=1, storage_location=StorageLocation.local, sealed=True)
        db.add(rec)
        await db.commit()
        fid = rec.id

    exp = int(time.time()) - 10
    sig = sign_download(fid, exp)
    resp = await client.get(f"/files/{fid}/download", params={"exp": exp, "sig": sig})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_range_206(client, auth_headers, sealed_file_in_recordings):
    from app.db import async_session

    fpath = sealed_file_in_recordings
    async with async_session() as db:
        s = Streamer(name="主播", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(streamer_id=s.id, path=str(fpath), size_bytes=16, storage_location=StorageLocation.local, sealed=True)
        db.add(rec)
        await db.commit()
        fid = rec.id

    resp = await client.get(
        f"/files/{fid}/download",
        headers={**auth_headers, "Range": "bytes=0-4"},
    )
    assert resp.status_code == 206
    assert resp.content == b"01234"
    assert resp.headers.get("content-range", "").startswith("bytes 0-4/16")


@pytest.mark.asyncio
async def test_path_traversal_404(client, auth_headers, sealed_file_in_recordings, tmp_path):
    from app.db import async_session

    outside = tmp_path / "outside.ts"
    outside.write_bytes(b"x")
    async with async_session() as db:
        s = Streamer(name="主播", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(
            streamer_id=s.id,
            path=str(outside),
            size_bytes=1,
            storage_location=StorageLocation.local,
            sealed=True,
        )
        db.add(rec)
        await db.commit()
        fid = rec.id

    resp = await client.get(f"/files/{fid}/download", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_no_auth_no_sig_401(client, sealed_file_in_recordings):
    from app.db import async_session

    fpath = sealed_file_in_recordings
    async with async_session() as db:
        s = Streamer(name="主播", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(streamer_id=s.id, path=str(fpath), size_bytes=1, storage_location=StorageLocation.local, sealed=True)
        db.add(rec)
        await db.commit()
        fid = rec.id

    resp = await client.get(f"/files/{fid}/download")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_download_link_post(client, auth_headers, sealed_file_in_recordings):
    from app.db import async_session

    fpath = sealed_file_in_recordings
    async with async_session() as db:
        s = Streamer(name="主播", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(streamer_id=s.id, path=str(fpath), size_bytes=1, storage_location=StorageLocation.local, sealed=True)
        db.add(rec)
        await db.commit()
        fid = rec.id

    resp = await client.post(
        f"/files/{fid}/download-link",
        headers={**auth_headers, "X-Forwarded-Host": "s.gitxx.xyz", "X-Forwarded-Proto": "https"},
        json={"ttl_hours": 24},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["url"].startswith("https://s.gitxx.xyz/api/files/")
    assert data["playback_url"].startswith("/api/files/")
    resp_inline = await client.post(
        f"/files/{fid}/download-link",
        headers={**auth_headers, "X-Forwarded-Host": "s.gitxx.xyz", "X-Forwarded-Proto": "https"},
        json={"ttl_hours": 1, "inline": True},
    )
    assert resp_inline.status_code == 200
    assert "inline=true" in resp_inline.json()["playback_url"]
    assert "exp=" in data["url"] and "sig=" in data["url"]
    assert data["expires_at"]
