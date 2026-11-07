import asyncio
import sys
from pathlib import Path

# Worker container copies api to /app; ensure import path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from app.config import get_settings
from app.db import async_session
from app.services.scanner import ingest_sealed_files
from app.services.cleanup import enforce_disk_watermark
from app.services.upload import process_pending_uploads


async def run_loop() -> None:
    settings = get_settings()
    while True:
        async with async_session() as db:
            try:
                await ingest_sealed_files(db)
                await process_pending_uploads(db)
                await enforce_disk_watermark(db)
            except Exception:
                await db.rollback()
                raise
        await asyncio.sleep(settings.scan_interval_seconds)


def main():
    asyncio.run(run_loop())


if __name__ == "__main__":
    main()
