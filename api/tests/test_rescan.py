import pytest


@pytest.mark.asyncio
async def test_rescan_endpoint(client, auth_headers, tmp_path, monkeypatch):
    from app.config import get_settings
    from pathlib import Path

    root = tmp_path / "downloads"
    (root / "抖音直播" / "美女").mkdir(parents=True)
    (root / "抖音直播" / "美女" / "美女_a.mp4").write_bytes(b"x" * 50)
    monkeypatch.setenv("RECORDINGS_DIR", str(root))
    get_settings.cache_clear()

    resp = await client.post("/files/rescan", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["ingested"] >= 1
    assert data["recordings_dir_file_count"] >= 1
