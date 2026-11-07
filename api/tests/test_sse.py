import pytest

from app.services.events import publish, subscribe, unsubscribe


@pytest.mark.asyncio
async def test_publish_subscribe():
    q = await subscribe()
    await publish("test", {"ok": True})
    msg = await q.get()
    assert "test" in msg
    assert "ok" in msg
    await unsubscribe(q)
