import asyncio
import json
from datetime import datetime, timezone
from typing import Any

_subscribers: set[asyncio.Queue[str]] = set()
_lock = asyncio.Lock()


async def subscribe() -> asyncio.Queue[str]:
    q: asyncio.Queue[str] = asyncio.Queue(maxsize=256)
    async with _lock:
        _subscribers.add(q)
    return q


async def unsubscribe(q: asyncio.Queue[str]) -> None:
    async with _lock:
        _subscribers.discard(q)


async def publish(event_type: str, data: dict[str, Any]) -> None:
    payload = json.dumps(
        {"type": event_type, "data": data, "ts": datetime.now(timezone.utc).isoformat()},
        ensure_ascii=False,
    )
    async with _lock:
        dead: list[asyncio.Queue[str]] = []
        for q in _subscribers:
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                dead.append(q)
        for q in dead:
            _subscribers.discard(q)
