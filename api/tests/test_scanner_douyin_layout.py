import pytest

from app.models.entities import Platform, Streamer


@pytest.mark.asyncio
async def test_scanner_matches_douyin_live_folder_layout(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.services.scanner import clear_watch_state, ingest_sealed_files

    root = tmp_path / "downloads" / "抖音直播" / "DNF白手温柔"
    root.mkdir(parents=True)
    seg = root / "DNF白手温柔_2026-11-07_18-46-19_000.ts"
    seg.write_bytes(b"x" * 100)

    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path / "downloads"))
    monkeypatch.setenv("SEAL_IDLE_SECONDS", "0")
    get_settings.cache_clear()
    clear_watch_state()

    async with async_session() as db:
        db.add(
            Streamer(
                name="DNF白手温柔",
                platform=Platform.douyin,
                url="https://v.douyin.com/test/",
                quality="origin",
            )
        )
        await db.commit()

    async with async_session() as db:
        await ingest_sealed_files(db)
        n = await ingest_sealed_files(db)
        assert n == 1
