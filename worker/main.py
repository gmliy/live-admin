import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from app.config import get_settings
from app.db import async_session
from app.services.cleanup import enforce_disk_watermark
from app.services.scanner_state import run_full_scan
from app.lifespan import cancel_legacy_auto_upload_jobs
from app.services.upload import process_pending_uploads

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("live_admin.worker")


async def run_loop() -> None:
    settings = get_settings()
    logger.info("worker started scan_interval=%ss recordings=%s", settings.scan_interval_seconds, settings.recordings_dir)
    await cancel_legacy_auto_upload_jobs()
    while True:
        async with async_session() as db:
            try:
                n = await run_full_scan(db)
                logger.info("worker scan ingested=%d", n)
                await process_pending_uploads(db)
                await enforce_disk_watermark(db)
            except Exception:
                await db.rollback()
                logger.exception("worker iteration failed")
        await asyncio.sleep(settings.scan_interval_seconds)


def main():
    asyncio.run(run_loop())


if __name__ == "__main__":
    main()
