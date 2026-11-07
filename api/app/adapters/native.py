from app.adapters.base import RecorderAdapter, RecorderStatus
from app.models.entities import Streamer


class NativeAdapter(RecorderAdapter):
    """Placeholder for future in-process recorder."""

    async def add(self, streamer: Streamer) -> None:
        raise NotImplementedError("NativeAdapter is not implemented")

    async def remove(self, streamer_id: int, name: str | None = None) -> None:
        raise NotImplementedError("NativeAdapter is not implemented")

    async def start(self, streamer: Streamer) -> None:
        raise NotImplementedError("NativeAdapter is not implemented")

    async def stop(self, streamer_id: int, name: str | None = None) -> None:
        raise NotImplementedError("NativeAdapter is not implemented")

    async def status(self) -> RecorderStatus:
        return RecorderStatus(running=False, streamer_status={}, detail="native-unimplemented")

    async def sync_enabled_streamers(self, streamers: list[Streamer]) -> None:
        pass
