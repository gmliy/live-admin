import hashlib
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import RecordingFile, Streamer
from app.models.entities import StorageLocation
from app.services.events import publish
from app.services.upload import enqueue_upload

# path -> (last_size, last_change_monotonic)
_watching: dict[str, tuple[int, float]] = {}


def clear_watch_state() -> None:
    _watching.clear()


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _match_streamer(streamers: list[Streamer], path: Path) -> Streamer | None:
    """Match host DouyinLiveRecorder layout, e.g. downloads/抖音直播/主播名/xxx.ts"""
    parts = path.parts
    parent = path.parent.name
    for s in streamers:
        if s.name == parent or s.name in parts or s.name in path.name:
            return s
    return None


def scan_growth(path: Path, seal_idle: float) -> bool:
    """Return True if file is sealed (idle long enough). Updates watch state."""
    key = str(path.resolve())
    try:
        st = path.stat()
    except FileNotFoundError:
        _watching.pop(key, None)
        return False
    size = st.st_size
    now = time.monotonic()
    prev = _watching.get(key)
    if prev is None or prev[0] != size:
        _watching[key] = (size, now)
        return False
    last_change = prev[1]
    if now - last_change >= seal_idle:
        return True
    return False


async def ingest_sealed_files(db: AsyncSession) -> int:
    settings = get_settings()
    root = Path(settings.recordings_dir)
    if not root.exists():
        return 0
    seal_idle = float(settings.seal_idle_seconds)
    result = await db.execute(select(Streamer))
    streamers = list(result.scalars().all())
    existing = await db.execute(select(RecordingFile.path))
    known = {row[0] for row in existing.all()}
    ingested = 0
    for path in root.rglob("*.ts"):
        if not path.is_file():
            continue
        rel = str(path.resolve())
        if rel in known:
            continue
        if not scan_growth(path, seal_idle):
            continue
        streamer = _match_streamer(streamers, path)
        if not streamer:
            continue
        checksum = _sha256(path)
        rec = RecordingFile(
            streamer_id=streamer.id,
            path=rel,
            size_bytes=path.stat().st_size,
            storage_location=StorageLocation.local,
            checksum_sha256=checksum,
            sealed=True,
            sealed_at=datetime.now(timezone.utc),
        )
        db.add(rec)
        await db.flush()
        known.add(rel)
        ingested += 1
        await enqueue_upload(db, rec.id)
        await publish(
            "file.sealed",
            {"file_id": rec.id, "streamer_id": streamer.id, "path": rel, "size_bytes": rec.size_bytes},
        )
    if ingested:
        await db.commit()
    return ingested
