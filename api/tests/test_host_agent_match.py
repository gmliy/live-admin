import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deploy/host-agent/lib"))

from ffmpeg_match import (  # noqa: E402
    cmdline_matches_streamer,
    find_ffmpeg_pids,
    validate_streamer_name,
)


def test_validate_streamer_name_rejects_shell():
    assert validate_streamer_name("正常主播")
    assert not validate_streamer_name("a;rm -rf /")
    assert not validate_streamer_name("")


def test_cmdline_matches_ffmpeg_under_recordings():
    rec = "/root/live-admin/DouyinLiveRecorder/downloads"
    cmd = f"ffmpeg -i http://x -c copy {rec}/抖音直播/主播A/主播A_001.ts"
    assert cmdline_matches_streamer(cmd, rec, "主播A")
    assert not cmdline_matches_streamer(cmd, rec, "主播B")
    assert not cmdline_matches_streamer("python main.py", rec, "主播A")


def test_find_ffmpeg_pids_from_injected_proc_table():
    rec = "/data/recordings"
    procs = {
        100: f"ffmpeg -y -i url {rec}/抖音直播/测试/测试.ts",
        101: f"/usr/bin/ffmpeg -re -i hls {rec}/快手直播/测试/foo.ts",
        102: "node server.js",
    }
    assert find_ffmpeg_pids(rec, "测试", proc_cmdlines=procs) == [100, 101]
    assert find_ffmpeg_pids(rec, "其他", proc_cmdlines=procs) == []
