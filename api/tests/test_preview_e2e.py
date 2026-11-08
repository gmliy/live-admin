"""Signed MP4 preview must return streamable bytes through /api (regression)."""
import subprocess

import pytest


@pytest.mark.asyncio
async def test_download_link_playback_url_streams_mp4(client, auth_headers, tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.models.entities import Platform, RecordingFile, StorageLocation, Streamer
    from app.services.transcode import mp4_is_web_streamable

    rec_dir = tmp_path / "rec"
    rec_dir.mkdir()
    mp4 = rec_dir / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=green:s=320x240:d=0.5",
            "-c:v",
            "libx264",
            "-movflags",
            "+faststart",
            str(mp4),
        ],
        check=True,
        capture_output=True,
    )
    assert mp4_is_web_streamable(mp4)

    monkeypatch.setenv("RECORDINGS_DIR", str(rec_dir))
    get_settings.cache_clear()

    async with async_session() as db:
        s = Streamer(name="S", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(
            streamer_id=s.id,
            path="clip.mp4",
            size_bytes=mp4.stat().st_size,
            storage_location=StorageLocation.local,
            sealed=True,
        )
        db.add(rec)
        await db.commit()
        fid = rec.id

    link = await client.post(
        f"/files/{fid}/download-link",
        headers={**auth_headers, "X-Forwarded-Host": "s.gitxx.xyz", "X-Forwarded-Proto": "https"},
        json={"ttl_hours": 1, "inline": True},
    )
    assert link.status_code == 200
    body = link.json()
    assert body["playback_url"].startswith("/api/files/") and "inline=true" in body["playback_url"]

    play_path = body["playback_url"].split("?", 1)[0].removeprefix("/api")
    qs = body["playback_url"].split("?", 1)[1]
    get = await client.get(f"{play_path}?{qs}", headers={"Range": "bytes=0-65535"})
    assert get.status_code == 206
    assert get.headers["content-type"].startswith("video/mp4")
    assert len(get.content) > 1000
