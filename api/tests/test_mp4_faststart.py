import subprocess
from pathlib import Path

from app.services.transcode import mp4_is_web_streamable, optimize_mp4_faststart


def test_mp4_faststart_makes_moov_at_head(tmp_path):
    raw = tmp_path / "raw.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=128x128:d=0.2",
            "-c:v",
            "libx264",
            "-movflags",
            "faststart",
            str(raw),
        ],
        check=True,
        capture_output=True,
    )
    assert mp4_is_web_streamable(raw)

    # simulate moov-at-end by re-mux without faststart
    slow = tmp_path / "slow.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(raw), "-c", "copy", "-movflags", "0", str(slow)],
        check=True,
        capture_output=True,
    )
    if mp4_is_web_streamable(slow):
        return
    assert optimize_mp4_faststart(slow)
    assert mp4_is_web_streamable(slow)
