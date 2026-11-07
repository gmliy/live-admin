import pytest

from app.adapters.external import ExternalProcessAdapter
from app.models.entities import Platform, Streamer


@pytest.mark.asyncio
async def test_stop_comments_line_with_hash(tmp_recorder_paths):
    config, _ = tmp_recorder_paths
    adapter = ExternalProcessAdapter(config_path=str(config))
    s = Streamer(
        id=1,
        name="主播A",
        platform=Platform.douyin,
        url="https://v.douyin.com/abc/",
        quality="origin",
        enabled=True,
    )
    await adapter.add(s)
    raw = config.read_text(encoding="utf-8")
    assert not raw.strip().startswith("#")
    await adapter.stop(1, s.name)
    text = config.read_text(encoding="utf-8")
    assert text.strip().startswith("#")
    assert "主播A" in text
