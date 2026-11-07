import pytest

from app.models.entities import Platform, RecordingFile, StorageLocation, Streamer


@pytest.mark.asyncio
async def test_file_download(client, auth_headers, tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session

    rec_root = tmp_path / "recordings"
    rec_root.mkdir()
    fpath = rec_root / "seg.ts"
    fpath.write_bytes(b"video-bytes")
    monkeypatch.setenv("RECORDINGS_DIR", str(rec_root))
    get_settings.cache_clear()

    async with async_session() as db:
        s = Streamer(name="A", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(
            streamer_id=s.id,
            path=str(fpath),
            size_bytes=11,
            storage_location=StorageLocation.local,
            sealed=True,
        )
        db.add(rec)
        await db.commit()
        fid = rec.id

    resp = await client.get(f"/files/{fid}/download", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.content == b"video-bytes"
