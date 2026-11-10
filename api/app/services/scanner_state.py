"""In-process scanner telemetry (api + worker)."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings

logger = logging.getLogger("live_admin.scanner")


@dataclass
class ScannerState:
    last_run: datetime | None = None
    last_error: str | None = None
    last_ingested: int = 0
    recordings_dir: str = ""


state = ScannerState()


def disk_media_counts() -> dict[str, int]:
    from app.services.scanner import inventory_media_files

    return inventory_media_files(get_settings().recordings_dir)


def count_media_files_on_disk() -> int:
    """Finished media that belongs in the file library, not live segments."""
    return disk_media_counts()["ready"]


async def run_full_scan(db: AsyncSession) -> int:
    from app.services.scanner import ingest_sealed_files
    from app.services.transcode import convert_sealed_ts_files, optimize_sealed_mp4_files

    settings = get_settings()
    state.recordings_dir = settings.recordings_dir
    try:
        await convert_sealed_ts_files(settings.recordings_dir)
        await optimize_sealed_mp4_files(settings.recordings_dir)
        n = await ingest_sealed_files(db)
        state.last_run = datetime.now(timezone.utc)
        state.last_error = None
        state.last_ingested = n
        logger.info("scan finished ingested=%d dir=%s", n, settings.recordings_dir)
        return n
    except Exception as exc:
        state.last_error = str(exc)[:500]
        state.last_run = datetime.now(timezone.utc)
        logger.exception("scan failed: %s", exc)
        raise
