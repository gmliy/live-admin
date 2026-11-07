import pytest

from app.models.entities import Platform, RecordingFile, StorageLocation, Streamer


@pytest.mark.asyncio
async def test_file_download(client, auth_headers, tmp_path):
    from app.db import async_session

    fpath = tmp_path / "seg.ts"
    fpath.write_bytes(b"video-bytes")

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
