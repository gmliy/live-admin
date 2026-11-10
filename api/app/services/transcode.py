"""Remux sealed .ts segments to .mp4 when recorder did not convert (e.g. ffmpeg non-zero exit)."""
import asyncio
import logging
import subprocess
from pathlib import Path

from app.config import get_settings
from app.services.scanner import is_sealed_for_ingest

logger = logging.getLogger("live_admin.transcode")

_FASTSTART_PROBE = 6 * 1024 * 1024


def mp4_is_web_streamable(path: Path) -> bool:
    """True when moov atom sits near file start (faststart / progressive playback)."""
    if path.suffix.lower() != ".mp4" or not path.is_file():
        return False
    size = path.stat().st_size
    if size < 1024:
        return False
    with path.open("rb") as f:
        head = f.read(min(size, _FASTSTART_PROBE))
    moov = head.find(b"moov")
    if moov == -1:
        return False
    mdat = head.find(b"mdat")
    if mdat == -1:
        return True
    return moov < mdat


def optimize_mp4_faststart(path: Path) -> bool:
    if not path.is_file() or path.suffix.lower() != ".mp4":
        return False
    if mp4_is_web_streamable(path):
        return False
    tmp = path.with_name(f"{path.stem}.faststart.tmp{path.suffix}")
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(path),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                "-f",
                "mp4",
                str(tmp),
            ],
            check=True,
            capture_output=True,
            timeout=7200,
        )
        if not tmp.is_file() or tmp.stat().st_size == 0:
            return False
        tmp.replace(path)
        logger.info("mp4 faststart optimized: %s", path.name)
        return True
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
        logger.warning("mp4 faststart failed %s: %s", path.name, exc)
        tmp.unlink(missing_ok=True)
        return False


def remux_ts_to_mp4(ts_path: Path, *, delete_ts: bool = True) -> Path | None:
    mp4 = ts_path.with_suffix(".mp4")
    if mp4.is_file() and mp4.stat().st_size > 0:
        return mp4
    if not ts_path.is_file() or ts_path.stat().st_size < 512:
        return None
    try:
        before = ts_path.stat()
    except OSError:
        return None
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(ts_path),
                "-c:v",
                "copy",
                "-c:a",
                "copy",
                "-bsf:a",
                "aac_adtstoasc",
                "-movflags",
                "+faststart",
                "-f",
                "mp4",
                str(mp4),
            ],
            check=True,
            capture_output=True,
            timeout=7200,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError) as exc:
        logger.warning("ts->mp4 remux failed %s: %s", ts_path.name, exc)
        return None
    if not mp4.is_file() or mp4.stat().st_size == 0:
        return None
    try:
        after = ts_path.stat()
    except OSError:
        after = None
    # Recorder was still appending. Drop the partial mp4 and keep the .ts.
    if after is None or after.st_size != before.st_size or after.st_mtime_ns != before.st_mtime_ns:
        logger.warning("ts still growing, skip remux %s", ts_path.name)
        mp4.unlink(missing_ok=True)
        return None
    if delete_ts:
        ts_path.unlink(missing_ok=True)
    return mp4


async def convert_sealed_ts_files(recordings_dir: str | Path) -> int:
    """Find idle-sealed .ts without .mp4 and remux. Returns count converted."""
    if not get_settings().worker_ts_to_mp4:
        return 0
    root = Path(recordings_dir).resolve()
    if not root.exists():
        return 0
    seal_idle = float(get_settings().seal_idle_seconds)
    converted = 0
    for ts in root.rglob("*.ts"):
        if not is_sealed_for_ingest(ts, seal_idle):
            continue
        mp4 = ts.with_suffix(".mp4")
        if mp4.is_file() and mp4.stat().st_size > 0:
            continue
        out = await asyncio.to_thread(remux_ts_to_mp4, ts, delete_ts=True)
        if out:
            await asyncio.to_thread(optimize_mp4_faststart, out)
            converted += 1
            logger.info("remuxed ts->mp4: %s", out.name)
    return converted


async def optimize_sealed_mp4_files(recordings_dir: str | Path, *, limit: int = 2) -> int:
    if not get_settings().worker_mp4_faststart:
        return 0
    root = Path(recordings_dir).resolve()
    if not root.exists():
        return 0
    seal_idle = float(get_settings().seal_idle_seconds)
    done = 0
    for mp4 in sorted(root.rglob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
        if done >= limit:
            break
        if not is_sealed_for_ingest(mp4, seal_idle):
            continue
        if mp4_is_web_streamable(mp4):
            continue
        ok = await asyncio.to_thread(optimize_mp4_faststart, mp4)
        if ok:
            done += 1
    return done
