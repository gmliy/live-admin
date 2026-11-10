import pytest


@pytest.mark.asyncio
async def test_rescan_endpoint(client, auth_headers, tmp_path, monkeypatch):
    from app.config import get_settings
    from pathlib import Path

    root = tmp_path / "downloads"
    (root / "抖音直播" / "美女").mkdir(parents=True)
    (root / "抖音直播" / "美女" / "美女_a.mp4").write_bytes(b"x" * 50)
    monkeypatch.setenv("RECORDINGS_DIR", str(root))
    monkeypatch.setenv("SEAL_IDLE_SECONDS", "0")
    get_settings.cache_clear()

    first = await client.post("/files/rescan", headers=auth_headers)
    assert first.status_code == 200
    resp = await client.post("/files/rescan", headers=auth_headers)
    assert resp.status_code == 200
    ingested = max(first.json()["ingested"], resp.json()["ingested"])
    data = resp.json()
    assert ingested >= 1
    assert data["recordings_dir_file_count"] >= 1
