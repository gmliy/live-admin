"""Remove duplicate recording_files rows (same path); keep lowest id."""
import logging

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RecordingFile, UploadJob

logger = logging.getLogger("live_admin.dedupe")


async def dedupe_recording_files(db: AsyncSession) -> int:
    result = await db.execute(
        text(
            """
            SELECT rf.id
            FROM recording_files rf
            INNER JOIN (
                SELECT path, MIN(id) AS keep_id
                FROM recording_files
                GROUP BY path
                HAVING COUNT(*) > 1
            ) d ON rf.path = d.path AND rf.id <> d.keep_id
            """
        )
    )
    doomed = [row[0] for row in result.all()]
    if not doomed:
        return 0
    await db.execute(delete(UploadJob).where(UploadJob.file_id.in_(doomed)))
    for fid in doomed:
        rec = await db.get(RecordingFile, fid)
        if rec:
            await db.delete(rec)
    await db.commit()
    logger.info("deduped recording_files removed=%d", len(doomed))
    return len(doomed)
