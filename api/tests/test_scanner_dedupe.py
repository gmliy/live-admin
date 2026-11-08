import pytest

from app.models.entities import Platform, RecordingFile, StorageLocation, Streamer


@pytest.mark.asyncio
async def test_dedupe_removes_duplicate_paths(client, auth_headers, tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.services.dedupe_files import dedupe_recording_files

    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path))
    get_settings.cache_clear()
    path = "抖音直播/主播/片段_000.mp4"

    async with async_session() as db:
        s = Streamer(name="主播", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        for _ in range(2):
            db.add(
                RecordingFile(
                    streamer_id=s.id,
                    path=path,
                    size_bytes=100,
                    storage_location=StorageLocation.local,
                    sealed=True,
                )
            )
        await db.commit()

    async with async_session() as db:
        n = await dedupe_recording_files(db)
        assert n == 1

    async with async_session() as db:
        from sqlalchemy import func, select

        cnt = (
            await db.execute(select(func.count()).select_from(RecordingFile).where(RecordingFile.path == path))
        ).scalar_one()
        assert cnt == 1


@pytest.mark.asyncio
async def test_ingest_skips_already_known_path(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.models.entities import Platform, RecordingFile, StorageLocation, Streamer
    from sqlalchemy import select

    from app.services.scanner import _ingest_one

    root = tmp_path / "rec"
    inner = root / "抖音直播" / "主播"
    inner.mkdir(parents=True)
    f = inner / "a.mp4"
    f.write_bytes(b"x" * 64)
    monkeypatch.setenv("RECORDINGS_DIR", str(root))
    get_settings.cache_clear()

    async with async_session() as db:
        s = Streamer(name="主播", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        db.add(
            RecordingFile(
                streamer_id=s.id,
                path="抖音直播/主播/a.mp4",
                size_bytes=64,
                storage_location=StorageLocation.local,
                sealed=True,
            )
        )
        await db.commit()
        result = await db.execute(select(Streamer))
        streamers = list(result.scalars().all())
        known = {"抖音直播/主播/a.mp4"}
        ok = await _ingest_one(db, f, streamers, known, root.resolve())
        assert ok is False
