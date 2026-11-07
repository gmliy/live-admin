"""Match ffmpeg processes writing under RECORDINGS_DIR for a given streamer (no shell)."""
from __future__ import annotations

import os
import re
from pathlib import Path

STREAMER_NAME_RE = re.compile(r"^[\w\u4e00-\u9fff .\-]{1,128}$")


def validate_streamer_name(name: str) -> bool:
    return bool(name and STREAMER_NAME_RE.fullmatch(name.strip()))


def _recordings_root(recordings_dir: str) -> Path:
    return Path(recordings_dir).resolve()


def cmdline_matches_streamer(cmdline: str, recordings_dir: str, streamer_name: str) -> bool:
    """True if cmdline is ffmpeg outputting under recordings dir for this streamer."""
    if not validate_streamer_name(streamer_name):
        return False
    low = cmdline.lower()
    if "ffmpeg" not in low:
        return False
    root = str(_recordings_root(recordings_dir))
    if root not in cmdline:
        return False
    # Path segment or filename must reference streamer (Douyin: .../抖音直播/主播名/...)
    if streamer_name not in cmdline:
        return False
    marker = f"{os.sep}{streamer_name}{os.sep}"
    if marker in cmdline:
        return True
    if f"{os.sep}{streamer_name}." in cmdline:
        return True
    return f"/{streamer_name}/" in cmdline.replace("\\", "/")


def read_proc_cmdline(pid: int) -> str | None:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return None
    if not raw:
        return None
    return raw.replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()


def find_ffmpeg_pids(
    recordings_dir: str,
    streamer_name: str,
    *,
    proc_cmdlines: dict[int, str] | None = None,
) -> list[int]:
    """List PIDs to signal; proc_cmdlines overrides /proc for tests."""
    if proc_cmdlines is not None:
        return sorted(
            pid
            for pid, cmd in proc_cmdlines.items()
            if cmdline_matches_streamer(cmd, recordings_dir, streamer_name)
        )
    pids: list[int] = []
    proc = Path("/proc")
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        cmd = read_proc_cmdline(pid)
        if cmd and cmdline_matches_streamer(cmd, recordings_dir, streamer_name):
            pids.append(pid)
    return sorted(pids)
