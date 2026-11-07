from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import RecordingTask, User
from app.security import get_current_user

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("")
async def list_tasks(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    result = await db.execute(select(RecordingTask).order_by(RecordingTask.id.desc()).limit(200))
    tasks = result.scalars().all()
    return [
        {
            "id": t.id,
            "streamer_id": t.streamer_id,
            "status": t.status.value,
            "log": t.log,
            "started_at": t.started_at,
            "ended_at": t.ended_at,
            "created_at": t.created_at,
        }
        for t in tasks
    ]
