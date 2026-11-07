import asyncio
import time

import pytest

from app.models.entities import Platform, Streamer


@pytest.mark.asyncio
async def test_scanner_ignores_growing_file_then_ingests(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.services.scanner import ingest_sealed_files

    recordings = tmp_path / "downloads"
    (recordings / "抖音直播" / "测试主播").mkdir(parents=True)
    monkeypatch.setenv("RECORDINGS_DIR", str(recordings))
    monkeypatch.setenv("SEAL_IDLE_SECONDS", "1")
    get_settings.cache_clear()

    path = recordings / "抖音直播" / "测试主播" / "测试主播_2026-01-01_00-00-00_000.ts"
    path.write_bytes(b"growing")
    async with async_session() as db:
        db.add(
            Streamer(
                name="测试主播",
                platform=Platform.douyin,
                url="https://example.com",
                quality="origin",
            )
        )
        await db.commit()

    async with async_session() as db:
        assert await ingest_sealed_files(db) == 0

    with path.open("ab") as f:
        f.write(b"more-data")

    async with async_session() as db:
        assert await ingest_sealed_files(db) == 0

    await asyncio.sleep(1.1)

    async with async_session() as db:
        n = await ingest_sealed_files(db)
        assert n == 1
