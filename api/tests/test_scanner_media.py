import pytest

from app.models.entities import Platform, RecordingFile, Streamer


@pytest.mark.asyncio
async def test_scan_mp4_under_douyin_folder(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.services.scanner import clear_watch_state, ingest_sealed_files

    root = tmp_path / "downloads"
    folder = root / "抖音直播" / "美女"
    folder.mkdir(parents=True)
    mp4 = folder / "美女_2026-11-07_20-12-52_000.mp4"
    mp4.write_bytes(b"x" * 200)

    monkeypatch.setenv("RECORDINGS_DIR", str(root))
    monkeypatch.setenv("SEAL_IDLE_SECONDS", "0")
    get_settings.cache_clear()
    clear_watch_state()

    async with async_session() as db:
        db.add(Streamer(name="美女", platform=Platform.douyin, url="https://x", quality="origin"))
        await db.commit()

    async with async_session() as db:
        assert await ingest_sealed_files(db) == 0
        assert await ingest_sealed_files(db) == 1
        assert await ingest_sealed_files(db) == 0


@pytest.mark.asyncio
async def test_skip_ts_when_mp4_exists(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.services.scanner import clear_watch_state, ingest_sealed_files

    root = tmp_path / "downloads"
    folder = root / "抖音直播" / "美女"
    folder.mkdir(parents=True)
    stem = folder / "美女_2026-11-07_20-12-52_000"
    stem.with_suffix(".mp4").write_bytes(b"mp4")
    stem.with_suffix(".ts").write_bytes(b"ts")

    monkeypatch.setenv("RECORDINGS_DIR", str(root))
    monkeypatch.setenv("SEAL_IDLE_SECONDS", "0")
    get_settings.cache_clear()
    clear_watch_state()

    async with async_session() as db:
        assert await ingest_sealed_files(db) == 0
        n = await ingest_sealed_files(db)
        assert n == 1
        from sqlalchemy import select

        result = await db.execute(select(RecordingFile))
        rows = list(result.scalars().all())
        assert len(rows) == 1
        assert rows[0].path.endswith(".mp4")
