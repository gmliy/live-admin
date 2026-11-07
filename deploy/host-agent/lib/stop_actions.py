"""Stop ffmpeg, wait, remux ts->mp4 if needed."""
from __future__ import annotations

import os
import signal
import subprocess
import time
from pathlib import Path

from ffmpeg_match import _recordings_root, find_ffmpeg_pids, validate_streamer_name


def _streamer_dirs(recordings_dir: str, streamer_name: str) -> list[Path]:
    root = _recordings_root(recordings_dir)
    found: list[Path] = []
    if not root.exists():
        return found
    for path in root.rglob("*"):
        if path.is_dir() and path.name == streamer_name:
            found.append(path)
    return found


def wait_pids_exit(pids: list[int], timeout: float = 60.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        alive = []
        for pid in pids:
            try:
                os.kill(pid, 0)
                alive.append(pid)
            except OSError:
                pass
        if not alive:
            return True
        time.sleep(0.3)
    return False


def remux_ts_without_mp4(recordings_dir: str, streamer_name: str) -> list[str]:
    """ffmpeg -c copy for .ts without sibling .mp4; returns output paths."""
    if not validate_streamer_name(streamer_name):
        return []
    out_paths: list[str] = []
    for folder in _streamer_dirs(recordings_dir, streamer_name):
        for ts in folder.glob("*.ts"):
            mp4 = ts.with_suffix(".mp4")
            if mp4.exists():
                continue
            try:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-y",
                        "-i",
                        str(ts),
                        "-c",
                        "copy",
                        str(mp4),
                    ],
                    check=True,
                    timeout=600,
                )
                out_paths.append(str(mp4.resolve()))
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
                continue
    return out_paths


def stop_streamer_recording(recordings_dir: str, streamer_name: str) -> dict:
    if not validate_streamer_name(streamer_name):
        return {"ok": False, "error": "invalid streamer_name", "pids": [], "remuxed": []}
    pids = find_ffmpeg_pids(recordings_dir, streamer_name)
    signaled: list[int] = []
    for pid in pids:
        try:
            os.kill(pid, signal.SIGINT)
            signaled.append(pid)
        except OSError:
            pass
    if signaled:
        wait_pids_exit(signaled, timeout=90.0)
    remuxed = remux_ts_without_mp4(recordings_dir, streamer_name)
    finalized = [str(p) for p in _latest_media_paths(recordings_dir, streamer_name)]
    return {"ok": True, "pids": signaled, "remuxed": remuxed, "finalized_paths": finalized}


def _latest_media_paths(recordings_dir: str, streamer_name: str) -> list[Path]:
    paths: list[Path] = []
    for folder in _streamer_dirs(recordings_dir, streamer_name):
        for ext in ("*.ts", "*.mp4"):
            paths.extend(folder.glob(ext))
    return paths
