import asyncio
import os

import pytest
from sqlalchemy import BigInteger, select

from app.models.entities import Platform, RecordingFile, StorageLocation, Streamer, UploadJob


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


def test_file_size_columns_are_bigint():
    assert isinstance(RecordingFile.__table__.c.size_bytes.type, BigInteger)
    assert isinstance(UploadJob.__table__.c.bytes_total.type, BigInteger)
    assert isinstance(UploadJob.__table__.c.bytes_uploaded.type, BigInteger)


@pytest.mark.asyncio
async def test_recording_file_stores_size_over_2gib():
    from app.db import async_session

    huge = 3_000_000_000
    async with async_session() as db:
        s = Streamer(name="大文件", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        rec = RecordingFile(
            streamer_id=s.id,
            path="抖音直播/大文件/大文件_000.mp4",
            size_bytes=huge,
            storage_location=StorageLocation.local,
            sealed=True,
        )
        job = UploadJob(file=rec, bytes_total=huge, bytes_uploaded=huge)
        db.add(job)
        await db.commit()
        rec_id = rec.id

    async with async_session() as db:
        stored = (await db.execute(select(RecordingFile).where(RecordingFile.id == rec_id))).scalar_one()
        assert stored.size_bytes == huge
        upload = (await db.execute(select(UploadJob).where(UploadJob.file_id == rec_id))).scalar_one()
        assert upload.bytes_total == huge
        assert upload.bytes_uploaded == huge


@pytest.mark.asyncio
async def test_ingest_continues_after_one_file_fails(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.db import async_session
    from app.services import scanner

    root = tmp_path / "downloads" / "抖音直播" / "测试主播"
    root.mkdir(parents=True)
    (root / "a_000.mp4").write_bytes(b"a" * 20)
    (root / "b_000.mp4").write_bytes(b"b" * 20)
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path / "downloads"))
    monkeypatch.setenv("SEAL_IDLE_SECONDS", "0")
    get_settings.cache_clear()
    scanner.clear_watch_state()

    original = scanner._ingest_one
    calls = {"n": 0}

    async def flaky(db, path, streamers, known, recordings_root):
        calls["n"] += 1
        if path.name.startswith("a_"):
            raise RuntimeError("boom")
        return await original(db, path, streamers, known, recordings_root)

    monkeypatch.setattr(scanner, "_ingest_one", flaky)

    async with async_session() as db:
        assert await scanner.ingest_sealed_files(db) == 0
        n = await scanner.ingest_sealed_files(db)
        assert n == 1
        rows = list((await db.execute(select(RecordingFile))).scalars().all())
        assert len(rows) == 1
        assert rows[0].path.endswith("b_000.mp4")


def test_inventory_skips_live_segments_and_duplicate_ts(tmp_path):
    from app.services.scanner import inventory_media_files

    folder = tmp_path / "抖音直播" / "主播"
    folder.mkdir(parents=True)
    done = folder / "主播_done.mp4"
    done.write_bytes(b"x" * 32)
    os.utime(done, (1_700_000_000, 1_700_000_000))
    live = folder / "主播_live.ts"
    live.write_bytes(b"y" * 32)
    dup_mp4 = folder / "主播_seg_000.mp4"
    dup_ts = folder / "主播_seg_000.ts"
    dup_mp4.write_bytes(b"m" * 32)
    dup_ts.write_bytes(b"t" * 32)
    os.utime(dup_mp4, (1_700_000_000, 1_700_000_000))
    os.utime(dup_ts, (1_700_000_000, 1_700_000_000))

    counts = inventory_media_files(str(tmp_path), idle_seconds=60)
    assert counts == {"ready": 2, "recording": 1, "duplicate": 1}


@pytest.mark.asyncio
async def test_prune_and_list_hide_missing_local_file(tmp_path, monkeypatch, client, auth_headers):
    from app.config import get_settings
    from app.db import async_session
    from app.services.scanner import prune_missing_local_files

    root = tmp_path / "downloads" / "抖音直播" / "主播"
    root.mkdir(parents=True)
    kept = root / "kept.mp4"
    kept.write_bytes(b"keep-me")
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path / "downloads"))
    get_settings.cache_clear()

    async with async_session() as db:
        s = Streamer(name="主播", platform=Platform.douyin, url="https://x", quality="origin")
        db.add(s)
        await db.flush()
        db.add(
            RecordingFile(
                streamer_id=s.id,
                path="抖音直播/主播/kept.mp4",
                size_bytes=7,
                storage_location=StorageLocation.local,
                sealed=True,
            )
        )
        db.add(
            RecordingFile(
                streamer_id=s.id,
                path="抖音直播/主播/gone.ts",
                size_bytes=4,
                storage_location=StorageLocation.local,
                sealed=True,
            )
        )
        await db.commit()

    listed = await client.get("/files", headers=auth_headers)
    assert listed.status_code == 200
    names = [row["display_name"] for row in listed.json()]
    assert names == ["kept.mp4"]

    async with async_session() as db:
        assert await prune_missing_local_files(db) == 1
        left = list((await db.execute(select(RecordingFile))).scalars().all())
        assert [row.path for row in left] == ["抖音直播/主播/kept.mp4"]
