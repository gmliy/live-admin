import asyncio

from fastapi import APIRouter, Depends, Request
from starlette.responses import StreamingResponse

from app.security import get_current_user
from app.models import User
from app.services.events import subscribe, unsubscribe

router = APIRouter(tags=["events"])


@router.get("/events")
async def sse_events(
    request: Request,
    _: User = Depends(get_current_user),
):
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
