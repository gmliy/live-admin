import asyncio

import pytest


def test_remux_ts_to_mp4(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.services.transcode import remux_ts_to_mp4

    ffmpeg = __import__("shutil").which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg not installed")

    ts = tmp_path / "clip.ts"
    ts.write_bytes(b"\x00" * 1024)
    pytest.importorskip("subprocess")
    # minimal invalid ts won't remux; use real tiny ts from ffmpeg synth
    subprocess = __import__("subprocess")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=64x64:d=0.2",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=mono",
            "-shortest",
            "-c:v",
            "mpeg2video",
            "-c:a",
            "aac",
            "-f",
            "mpegts",
            str(ts),
        ],
        check=True,
        capture_output=True,
    )
    monkeypatch.setenv("WORKER_TS_TO_MP4", "true")
    get_settings.cache_clear()
    out = remux_ts_to_mp4(ts, delete_ts=True)
    assert out is not None
    assert out.suffix == ".mp4"
    assert out.is_file()
    assert not ts.exists()


def test_remux_keeps_ts_if_it_grows_during_convert(tmp_path, monkeypatch):
    from app.services import transcode

    ts = tmp_path / "live.ts"
    ts.write_bytes(b"\x00" * 1024)
    mp4 = ts.with_suffix(".mp4")

    class _Result:
        returncode = 0

    def grow_then_ok(cmd, **kwargs):
        with ts.open("ab") as f:
            f.write(b"more-bytes")
        mp4.write_bytes(b"partial-mp4")
        return _Result()

    monkeypatch.setattr(transcode.subprocess, "run", grow_then_ok)
    assert transcode.remux_ts_to_mp4(ts, delete_ts=True) is None
    assert ts.is_file()
    assert ts.stat().st_size > 1024
    assert not mp4.exists()


@pytest.mark.asyncio
async def test_convert_skipped_when_disabled(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.services.transcode import convert_sealed_ts_files

    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path))
    monkeypatch.setenv("WORKER_TS_TO_MP4", "false")
    get_settings.cache_clear()
    n = await convert_sealed_ts_files(tmp_path)
    assert n == 0
