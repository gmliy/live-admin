#!/usr/bin/env python3
"""Fake recorder: writes .ts segments under RECORDINGS_DIR for integration tests."""
import os
import time
from datetime import datetime
from pathlib import Path

RECORDINGS_DIR = Path(os.environ.get("RECORDINGS_DIR", "/data/recordings"))
PLATFORM = os.environ.get("FAKE_PLATFORM", "抖音直播")
STREAMER = os.environ.get("FAKE_STREAMER", "测试主播")
INTERVAL = int(os.environ.get("FAKE_SEGMENT_SECONDS", "5"))
SIZE = int(os.environ.get("FAKE_SEGMENT_BYTES", "4096"))


def main():
    base = RECORDINGS_DIR / PLATFORM / STREAMER
    base.mkdir(parents=True, exist_ok=True)
    idx = 0
    while True:
        ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        name = f"{STREAMER}_{ts}_{idx:03d}.ts"
        path = base / name
        with open(path, "wb") as f:
            f.write(os.urandom(SIZE))
        idx += 1
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
