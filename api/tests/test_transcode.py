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
            "color=c=black:s=64x64:d=0.1",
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


@pytest.mark.asyncio
async def test_convert_skipped_when_disabled(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.services.transcode import convert_sealed_ts_files

    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path))
    monkeypatch.setenv("WORKER_TS_TO_MP4", "false")
    get_settings.cache_clear()
    n = await convert_sealed_ts_files(tmp_path)
    assert n == 0
