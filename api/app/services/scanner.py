import hashlib
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import RecordingFile, Streamer
from app.models.entities import StorageLocation
from app.services.events import publish
logger = logging.getLogger("live_admin.scanner")

MEDIA_EXTENSIONS = frozenset({".ts", ".mp4", ".mkv", ".flv", ".m4a"})
FINALIZED_EXTENSIONS = frozenset({".mp4", ".mkv", ".flv", ".m4a"})

_watching: dict[str, tuple[int, float]] = {}


def clear_watch_state() -> None:
    _watching.clear()


def iter_media_paths(recordings_dir: str):
    root = Path(recordings_dir)
    if not root.exists():
        return
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in MEDIA_EXTENSIONS:
            yield path


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _match_streamer(streamers: list[Streamer], path: Path) -> Streamer | None:
    parent = path.parent.name
    for s in streamers:
        if s.name == parent or s.name in path.parts or s.name in path.name:
            return s
    return None


def _skip_ts_if_mp4_sibling(path: Path) -> bool:
    if path.suffix.lower() != ".ts":
        return False
    mp4 = path.with_suffix(".mp4")
    return mp4.is_file()


def scan_growth(path: Path, seal_idle: float) -> bool:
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
    if now - prev[1] >= seal_idle:
        return True
    return False


def is_sealed_for_ingest(path: Path, seal_idle: float) -> bool:
    ext = path.suffix.lower()
    if _skip_ts_if_mp4_sibling(path):
        return False
    if ext in FINALIZED_EXTENSIONS:
        try:
            st = path.stat()
        except OSError:
            return False
        return st.st_size > 0
    return scan_growth(path, seal_idle)


def _db_path_key(path: Path, root: Path) -> str:
    resolved = path.resolve()
    try:
        rel = resolved.relative_to(root)
    except ValueError:
        rel = resolved
    return str(rel).replace("\\", "/")


def _normalize_known_path(path_str: str, root: Path) -> str:
    p = Path(path_str)
    if p.is_absolute():
        try:
            return str(p.resolve().relative_to(root))
        except ValueError:
            return path_str
    return path_str


def _load_known_paths(rows: list[str], root: Path) -> set[str]:
    known: set[str] = set()
    for raw in rows:
        known.add(raw)
        known.add(_normalize_known_path(raw, root))
    return known


async def _ingest_one(
    db: AsyncSession,
    path: Path,
    streamers: list[Streamer],
    known: set[str],
    root: Path,
) -> bool:
    rel = _db_path_key(path, root)
    if rel in known:
        return False
    exists = (
        await db.execute(select(RecordingFile.id).where(RecordingFile.path == rel).limit(1))
    ).scalar_one_or_none()
    if exists is not None:
        known.add(rel)
        return False
    streamer = _match_streamer(streamers, path)
    checksum = _sha256(path)
    rec = RecordingFile(
        streamer_id=streamer.id if streamer else None,
        path=rel,
        size_bytes=path.stat().st_size,
        storage_location=StorageLocation.local,
        checksum_sha256=checksum,
        sealed=True,
        sealed_at=datetime.now(timezone.utc),
    )
    try:
        async with db.begin_nested():
            db.add(rec)
            await db.flush()
    except IntegrityError:
        known.add(rel)
        return False
    known.add(rel)
    await publish(
        "file.sealed",
        {
            "file_id": rec.id,
            "streamer_id": streamer.id if streamer else None,
            "path": rel,
            "size_bytes": rec.size_bytes,
        },
    )
    return True


async def ingest_paths(db: AsyncSession, paths: list[str]) -> int:
    settings = get_settings()
    root = Path(settings.recordings_dir).resolve()
    result = await db.execute(select(Streamer))
    streamers = list(result.scalars().all())
    existing = await db.execute(select(RecordingFile.path))
    known = _load_known_paths([row[0] for row in existing.all()], root)
    ingested = 0
    for raw in paths:
        p = Path(raw)
        if not p.is_absolute():
            p = (root / p).resolve()
        else:
            p = p.resolve()
        try:
            p.relative_to(root)
        except ValueError:
            continue
        if not p.is_file() or _db_path_key(p, root) in known:
            continue
        if await _ingest_one(db, p, streamers, known, root):
            ingested += 1
    if ingested:
        await db.commit()
    return ingested


async def ingest_sealed_files(db: AsyncSession) -> int:
    from app.services.dedupe_files import dedupe_recording_files

    settings = get_settings()
    root = Path(settings.recordings_dir).resolve()
    if not root.exists():
        logger.warning("recordings dir missing: %s", root)
        return 0
    try:
        await dedupe_recording_files(db)
    except Exception:
        logger.exception("dedupe recording_files failed")
    seal_idle = float(settings.seal_idle_seconds)
    result = await db.execute(select(Streamer))
    streamers = list(result.scalars().all())
    existing = await db.execute(select(RecordingFile.path))
    known = _load_known_paths([row[0] for row in existing.all()], root)
    ingested = 0
    for path in iter_media_paths(str(root)):
        if not is_sealed_for_ingest(path, seal_idle):
            continue
        try:
            if await _ingest_one(db, path, streamers, known, root):
                ingested += 1
        except Exception:
            logger.exception("ingest failed for %s", path.name)
            raise
    if ingested:
        await db.commit()
    return ingested
