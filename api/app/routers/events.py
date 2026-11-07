import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from app.db import get_db
from app.models import User
from app.security import decode_token, optional_current_user
from app.services.events import subscribe, unsubscribe

router = APIRouter(tags=["events"])


async def _resolve_user(
    token: str | None,
    db: AsyncSession,
    user: User | None,
) -> User:
    if user:
        return user
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    username = decode_token(token)
    result = await db.execute(select(User).where(User.username == username))
    found = result.scalar_one_or_none()
    if not found:
        raise HTTPException(status_code=401, detail="User not found")
    return found


@router.get("/events")
async def sse_events(
    request: Request,
    token: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(optional_current_user),
):
    await _resolve_user(token, db, user)
    q = await subscribe()

    async def event_generator():
        try:
            yield "event: connected\ndata: {}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"data: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            await unsubscribe(q)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
