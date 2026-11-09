import logging
import re
import time
from pathlib import Path
from urllib.parse import urlparse

from app.adapters.base import RecorderAdapter, RecorderStatus
from app.config import get_settings
from app.models.entities import Platform, Streamer, StreamerStatus
from app.services.kuaishou_url import resolve_kuaishou_target

logger = logging.getLogger("live_admin.adapter")

# DouyinLiveRecorder README 格式：画质,URL,主播: 名称（逗号可为中/英文）
_NAME_RE = re.compile(r"主播[:：]\s*(.+?)\s*$")
_URL_IN_LINE = re.compile(r"https?://[^\s,，]+", re.I)

_QUALITY_ZH = {
    "origin": "原画",
    "od": "原画",
    "bd": "蓝光",
    "uhd": "超清",
    "hd": "高清",
    "sd": "标清",
    "ld": "流畅",
}


def _quality_zh(quality: str) -> str:
    q = (quality or "origin").strip()
    if q in ("原画", "蓝光", "超清", "高清", "标清", "流畅"):
        return q
    return _QUALITY_ZH.get(q.lower(), "原画")


def normalize_live_url(platform: Platform, raw: str) -> str:
    raw = raw.strip()
    lower = raw.lower()
    if (
        platform == Platform.kuaishou
        or "kuaishou" in lower
        or "chenzhongtech.com" in lower
        or re.fullmatch(r"\d{6,}", raw)
    ):
        return resolve_kuaishou_target(raw)
    m = _URL_IN_LINE.search(raw)
    url = m.group(0) if m else raw.split()[0]
    if not url.startswith("http"):
        url = "https://" + url.lstrip("/")
    return url.split("?")[0]


def _format_line(streamer: Streamer) -> str:
    url = normalize_live_url(streamer.platform, streamer.url)
    q = _quality_zh(streamer.quality)
    return f"{q},{url},主播: {streamer.name}"


def _name_from_line(line: str) -> str | None:
    line = line.strip().lstrip("#")
    m = _NAME_RE.search(line)
    return m.group(1).strip() if m else None


def _line_matches_streamer(line: str, name: str) -> bool:
    if not line.strip():
        return False
    body = line.strip().lstrip("#")
    parsed = _name_from_line(body)
    if parsed == name:
        return True
    return f"主播: {name}" in body or f"主播：{name}" in body


def platform_from_url(url: str) -> Platform:
    host = (urlparse(url).netloc or "").lower()
    if "kuaishou" in host:
        return Platform.kuaishou
    return Platform.douyin


def parse_url_config_entries(lines: list[str]) -> list[dict]:
    """Parse URL_config.ini lines into streamer-shaped dicts (incl. # commented)."""
    entries: list[dict] = []
    seen: set[str] = set()
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        enabled = not stripped.startswith("#")
        body = stripped.lstrip("#")
        name = _name_from_line(body)
        if not name or name in seen:
            continue
        um = _URL_IN_LINE.search(body)
        if not um:
            continue
        url = normalize_live_url(platform_from_url(um.group(0)), um.group(0))
        seen.add(name)
        entries.append(
            {
                "name": name,
                "url": url,
                "enabled": enabled,
                "platform": platform_from_url(url),
            }
        )
    return entries


def _parse_lines(text: str) -> dict[str, str]:
    """Map streamer name -> first https URL in line."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        name = _name_from_line(line)
        if not name:
            continue
        line = line.strip().lstrip("#")
        um = _URL_IN_LINE.search(line)
        if um:
            out[name] = um.group(0)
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

    def _replace_active_line(self, lines: list[str], streamer: Streamer) -> list[str]:
        marker = f"主播: {streamer.name}"
        new_line = _format_line(streamer)
        out: list[str] = []
        replaced = False
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            is_comment = stripped.startswith("#")
            body = stripped.lstrip("#")
            if marker in body and not replaced:
                if is_comment:
                    out.append(new_line)
                else:
                    out.append(new_line)
                replaced = True
            else:
                out.append(line.rstrip("\n"))
        if not replaced:
            out.append(new_line)
        return out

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
        else:
            self._write_config(self._replace_active_line(lines, streamer))
        self._id_by_name[streamer.id] = streamer.name

    def _comment_out_line(self, line: str) -> str:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            return line
        return "#" + stripped

    async def remove(self, streamer_id: int, name: str | None = None, *, purge: bool = False) -> None:
        """Remove from monitoring: comment-out line, or purge to delete line from URL_config.ini."""
        name = name or self._id_by_name.pop(streamer_id, None)
        if not name:
            return
        self._id_by_name.pop(streamer_id, None)
        new_lines: list[str] = []
        for line in self._read_config():
            if not _line_matches_streamer(line, name):
                new_lines.append(line)
                continue
            if purge:
                continue
            if line.strip().startswith("#"):
                new_lines.append(line)
            else:
                new_lines.append(self._comment_out_line(line))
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
