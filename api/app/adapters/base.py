from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from app.models.entities import Streamer


@dataclass
class RecorderStatus:
    running: bool
    streamer_status: dict[int, str]
    detail: str = ""


class RecorderAdapter(ABC):
    @abstractmethod
    async def add(self, streamer: Streamer) -> None: ...

    @abstractmethod
    async def remove(self, streamer_id: int, name: str | None = None) -> None: ...

    @abstractmethod
    async def start(self, streamer: Streamer) -> None: ...

    @abstractmethod
    async def stop(self, streamer_id: int, name: str | None = None) -> None: ...

    @abstractmethod
    async def status(self) -> RecorderStatus: ...

    @abstractmethod
    async def sync_enabled_streamers(self, streamers: list[Streamer]) -> None: ...
