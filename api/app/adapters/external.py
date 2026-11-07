import re
import time
from pathlib import Path

from app.adapters.base import RecorderAdapter, RecorderStatus
from app.config import get_settings
from app.models.entities import Platform, Streamer, StreamerStatus


# URL_config.ini line format (DouyinLiveRecorder):
# https://v.douyin.com/xxx 0@3.com :8pm,主播: NAME
_LINE_RE = re.compile(r"^(\S+)\s+.+,主播:\s*(.+)$")


def _quality_suffix(quality: str) -> str:
    return f" :{quality}" if quality else " :origin"


def _format_line(streamer: Streamer) -> str:
    email = "3.com" if streamer.platform == Platform.douyin else "4.com"
    return f"{streamer.url} 0@{email}{_quality_suffix(streamer.quality)},主播: {streamer.name}"


def _parse_lines(text: str) -> dict[str, str]:
    """Map streamer name -> url."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = _LINE_RE.match(line)
        if m:
            out[m.group(2).strip()] = m.group(1)
    return out


class ExternalProcessAdapter(RecorderAdapter):
    def __init__(self, config_path: str | None = None, downloads_dir: str | None = None):
        settings = get_settings()
        self.config_path = Path(config_path or settings.recorder_config_path)
        self.downloads_dir = Path(downloads_dir or settings.recordings_dir)
        self._id_by_name: dict[int, str] = {}

    def _read_config(self) -> list[str]:
        if not self.config_path.exists():
            return []
        return self.config_path.read_text(encoding="utf-8").splitlines()

    def _write_config(self, lines: list[str]) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    def _rebuild_lines(self, streamers: dict[int, Streamer]) -> list[str]:
        return [_format_line(s) for s in streamers.values()]

    async def sync_enabled_streamers(self, streamers: list[Streamer]) -> None:
        enabled = {s.id: s for s in streamers if s.enabled}
        self._id_by_name = {s.id: s.name for s in enabled.values()}
        self._write_config(self._rebuild_lines(enabled))

    async def add(self, streamer: Streamer) -> None:
        lines = self._read_config()
        names = _parse_lines("\n".join(lines))
        marker = f",主播: {streamer.name}"
        if streamer.name not in names:
            replaced = False
            for i, line in enumerate(lines):
                if marker in line and line.strip().startswith("#"):
                    lines[i] = _format_line(streamer)
                    replaced = True
                    break
            if not replaced:
                lines.append(_format_line(streamer))
            self._write_config(lines)
        self._id_by_name[streamer.id] = streamer.name

    def _comment_out_line(self, line: str) -> str:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            return line
        return "#" + stripped

    async def remove(self, streamer_id: int, name: str | None = None) -> None:
        name = name or self._id_by_name.pop(streamer_id, None)
        if not name:
            return
        self._id_by_name.pop(streamer_id, None)
        marker = f",主播: {name}"
        new_lines: list[str] = []
        for line in self._read_config():
            if line.strip() and marker in line and not line.strip().startswith("#"):
                new_lines.append(self._comment_out_line(line))
            else:
                new_lines.append(line)
        self._write_config([ln for ln in new_lines if ln.strip()])

    async def start(self, streamer: Streamer) -> None:
        await self.add(streamer)

    async def stop(self, streamer_id: int, name: str | None = None) -> None:
        await self.remove(streamer_id, name)

    async def status(self) -> RecorderStatus:
        names = set(_parse_lines("\n".join(self._read_config())).keys())
        streamer_status: dict[int, str] = {}
        now = time.time()
        for sid, name in self._id_by_name.items():
            if name not in names:
                streamer_status[sid] = StreamerStatus.idle.value
                continue
            # Infer recording if recent .ts under downloads/**/name/
            found_live = False
            if self.downloads_dir.exists():
                for p in self.downloads_dir.rglob(f"*{name}*"):
                    if p.suffix.lower() == ".ts" and now - p.stat().st_mtime < 120:
                        found_live = True
                        break
            streamer_status[sid] = (
                StreamerStatus.recording.value if found_live else StreamerStatus.idle.value
            )
        return RecorderStatus(running=True, streamer_status=streamer_status, detail="external")
